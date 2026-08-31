# -*- coding: utf-8 -*-
"""End-of-round goals: what a bird is worth in the second scoring channel.

Four goal tiles are in play, one per round, and they are worth up to about 8 VP over a
game -- a chunk the model has been ignoring entirely. This module prices them.

**Which goals.** `cache/goals.json` carries all 16 `Set == "core"` goal faces: 8 tiles,
each printed with a different goal on each side (the `Reverse` field pairs them). Setup
draws 4 of the 8 tiles and shows one random side of each, so for a given face

    P(this face is the goal for round r) = (4 tiles of 8) x (1 side of 2) x (1 slot of 4)
                                         = 1/16

and a face has a 1/4 chance of appearing at all. Nothing is assumed about which goals a
table likes; every face is weighted the same.

**How they score.** From the rulebook (r23 p.11), confirmed against the printed board
rather than recalled. The GREEN side -- the rulebook's default -- ranks players:

    round 1   1st 4   2nd 1   3rd 0
    round 2   1st 5   2nd 2   3rd 1
    round 3   1st 6   2nd 3   3rd 2
    round 4   1st 7   2nd 4   3rd 3

You must hold at least one of the item to score at all, and ties add the tied places
together and divide. The BLUE side scores 1 VP per item, capped at 5.

Green is a RANKING, so an item's worth is not a fixed number of points -- it is however
much it moves you up the order, which depends on what everyone else has. So the value of
one more item is computed, not assumed:

    marginal(face, r) = E[ VP(X + 1) - VP(X) ],  X ~ Poisson(mu), opponents iid Poisson(mu)

`mu` is what a player typically holds of that item at the end of that round, and it is
derived from the board-state series the rest of the model already uses (`N_BIRDS`,
`U["grassland"]`, `EGGS_PER_ACTION_BASE`, `EGG_FEE_PER_ROUND`, `NEST_SHARE`) rather than
guessed, so goals cannot drift away from the board the model believes you have.

That derivation is what makes the term interesting rather than a flat bonus: a marginal
egg is worth far more on a goal nobody can reach than on one everyone maxes.

**This does not double-count the bonus cards.** A forest bird helps the Forester bonus
card AND the "birds in forest" goal, and at the table it scores in both -- they are two
separate scoring channels, not two names for one. The same is true of eggs, which are
worth 1 VP each on their own account and also feed the egg goals.

What it does NOT model: that an egg you did not put on this bird would have gone on some
other bird instead. The model has no replacement baseline anywhere -- it credits face VP
in full too -- so crediting the whole contribution is the consistent choice. The part that
actually discriminates between birds is nest type, habitat and egg limit, and those are
differences, not levels.
"""
import json
import math
import os

import params

HERE = os.path.dirname(os.path.abspath(__file__))

# Rulebook r23 p.11, read off the printed board. Index [round-1] -> (1st, 2nd, 3rd).
GREEN_PLACES = [(4, 1, 0), (5, 2, 1), (6, 3, 2), (7, 4, 3)]
BLUE_CAP = 5          # blue side: 1 VP per item, at most 5
N_PLAYERS = 3

# 4 tiles drawn of 8, one side of 2, into one of 4 round slots.
P_FACE_IN_ROUND = (4.0 / 8.0) * (1.0 / 2.0) * (1.0 / 4.0)

HABITATS = ("forest", "grassland", "wetland")
NESTS = ("bowl", "cavity", "ground", "platform")


# ---------------------------------------------------------------- board state
def board_state():
    """What a player typically has at the END of each round, from the model's own series.

    Eggs are the interesting one: cumulative grassland actions times their base yield,
    less the column fees those eggs were spent on. Fee eggs leave the board, so counting
    them toward a goal would credit eggs that are not there at scoring time.
    """
    birds, eggs = [], []
    laid = 0.0
    spent = 0.0
    for r in range(4):
        laid += params.U["grassland"][r] * params.EGGS_PER_ACTION_BASE[r]
        spent += params.EGG_FEE_PER_ROUND[r]
        birds.append(params.N_BIRDS[r])
        eggs.append(max(0.0, laid - spent))
    return birds, eggs


def nest_share(nest):
    """Star nests count as every type -- the same convention evNestShare uses in JS."""
    return params.NEST_SHARE.get(nest, 0.0) + params.NEST_SHARE.get("star", 0.0)


# ---------------------------------------------------------------- goal faces
def _pois(mu, k):
    return math.exp(-mu) * mu ** k / math.factorial(k)


def _green_vp(x, others, places):
    """VP for holding `x` when the other players hold `others`, ties split per rulebook."""
    if x <= 0:
        return 0.0                      # you must hold at least one to score
    counts = sorted([x] + list(others), reverse=True)
    # Where does x sit, and how many are tied with it?
    better = sum(1 for c in counts if c > x)
    tied = sum(1 for c in counts if c == x)
    pot = sum(places[p] for p in range(better, min(better + tied, len(places))))
    return pot / tied


def marginal_vp(mu, rnd, board="green", kmax=None):
    """Expected VP gained by holding one MORE of the item than you otherwise would.

    Green is a ranking, so this integrates over both your own count and the opponents'.
    Blue is flat 1 VP per item up to the cap, so it is just P(you are still under it).
    """
    if kmax is None:
        kmax = max(12, int(mu * 4) + 8)
    if board == "blue":
        return sum(_pois(mu, x) for x in range(kmax) if x < BLUE_CAP)

    places = GREEN_PLACES[rnd]
    opp = [(y, _pois(mu, y)) for y in range(kmax)]
    total = 0.0
    for x in range(kmax):
        px = _pois(mu, x)
        if px < 1e-9:
            continue
        gain = 0.0
        for y1, p1 in opp:
            if p1 < 1e-7:
                continue
            for y2, p2 in opp:
                if p2 < 1e-7:
                    continue
                gain += p1 * p2 * (_green_vp(x + 1, (y1, y2), places)
                                   - _green_vp(x, (y1, y2), places))
        total += px * gain
    return total


def faces():
    """The 16 core goal faces, each with a benchmark count per round and a contribution
    rule. `contrib(bird, hab, r, eggs_on_bird)` returns items this bird adds."""
    birds, eggs = board_state()

    def per_hab_birds(r):
        return birds[r] / 3.0                       # your board spreads over three rows

    def per_hab_eggs(r):
        return eggs[r] / 3.0

    out = {}

    for h in HABITATS:
        out["[bird] in [%s]" % h] = (
            [per_hab_birds(r) for r in range(4)],
            lambda b, hab, r, e, h=h: 1.0 if hab == h else 0.0)
        out["[egg] in [%s]" % h] = (
            [per_hab_eggs(r) for r in range(4)],
            lambda b, hab, r, e, h=h: e if hab == h else 0.0)

    for n in NESTS:
        s = nest_share(n)
        out["[egg] in [%s]" % n] = (
            [eggs[r] * s for r in range(4)],
            lambda b, hab, r, e, n=n: e * (1.0 if _has_nest(b, n) else 0.0))
        # "birds of that nest WITH at least one egg" -- capacity does not help here, only
        # having the nest and getting one egg onto it.
        out["[%s] [bird] with [egg]" % n] = (
            [birds[r] * s * (1.0 - math.exp(-(eggs[r] / max(birds[r], 1e-9))))
             for r in range(4)],
            lambda b, hab, r, e, n=n: (1.0 - math.exp(-e)) if _has_nest(b, n) else 0.0)

    out["total [bird]"] = ([birds[r] for r in range(4)],
                           lambda b, hab, r, e: 1.0)

    # A set needs one egg in each of the three habitats, so with a balanced board an egg
    # completes a third of a set.
    out["sets of [egg][egg][egg] in [wetland][grassland][forest]"] = (
        [eggs[r] / 3.0 for r in range(4)],
        lambda b, hab, r, e: e / 3.0)

    return out


def _has_nest(bird, nest):
    """A star nest counts as every type -- which is most of why star birds are good.

    The wingsearch extract spells the star nest "wild" on the bird while params.NEST_SHARE
    keys it "star", so both spellings are accepted here. Getting this wrong is silent: the
    star birds simply score as if they had no nest at all."""
    return bird["nest"] == nest or bird["nest"] in ("star", "wild")


# ---------------------------------------------------------------- per-bird EV
def eggs_on_bird(bird, r, board):
    """Eggs sitting on THIS bird at the end of round r.

    Your eggs go where there is room, so they land in proportion to egg limits -- which is
    how a 5-capacity bird earns its keep on egg goals while a 2-capacity bird cannot.
    Capped at the bird's own limit."""
    birds, eggs = board
    share = bird["eggLimit"] / _MEAN_LIMIT if _MEAN_LIMIT else 0.0
    per = (eggs[r] / max(birds[r], 1e-9)) * share
    return min(float(bird["eggLimit"]), per)


_MEAN_LIMIT = 0.0


def build(birds_all):
    """{bird id: {habitat: [VP for a bird played at the start of R1..R4]}}.

    A bird played at the start of round R only helps the goals of rounds R and later, so
    the four entries are not the same number decayed -- they are different sums.
    """
    global _MEAN_LIMIT
    _MEAN_LIMIT = sum(b["eggLimit"] for b in birds_all) / len(birds_all)

    board = board_state()
    F = faces()
    green = params.GOAL_GREEN_SHARE

    # Marginal VP of one item, per face per round, blended across the two board sides.
    marg = {}
    for name, (mus, _) in F.items():
        marg[name] = [green * marginal_vp(mus[r], r, "green")
                      + (1 - green) * marginal_vp(mus[r], r, "blue")
                      for r in range(4)]

    def one_round(b, hab, r):
        e = eggs_on_bird(b, r, board)
        v = 0.0
        for name, (_, contrib) in F.items():
            c = contrib(b, hab, r, e)
            if c:
                v += P_FACE_IN_ROUND * c * marg[name][r]
        return v

    def one_round_mobile(b, r):
        """Same, for a bird that can move between habitats.

        The best habitat is chosen PER GOAL FACE, not once for the round, and that is the
        whole difference. Taking the best habitat for the round as a whole gains a
        migrating bird almost nothing, because the three habitat goals are symmetric --
        whichever row it picks, it scores the same expected amount. But only one goal is
        live in a given round and you can see which at setup, so the bird is not choosing
        blind: it goes where the live goal is. That turns 1-in-3 coverage of the habitat
        faces into full coverage, which is what "slight value to every following action"
        actually cashes out as."""
        e = eggs_on_bird(b, r, board)
        v = 0.0
        for name, (_, contrib) in F.items():
            c = max(contrib(b, h, r, e) for h in HABITATS)
            if c:
                v += P_FACE_IN_ROUND * c * marg[name][r]
        return v

    def items_round(b, hab, r, mobile=False):
        """Raw goal-items this bird adds in round r, summed over all 16 faces.

        Emitted alongside the VP so the page can show the arithmetic instead of a bare
        number: `items x P(the face is this round's goal) x VP-per-item = the VP`. Without
        it the goal line is unreadable, which was the whole complaint."""
        e = eggs_on_bird(b, r, board)
        tot = 0.0
        for name, (_, contrib) in F.items():
            tot += (max(contrib(b, h, r, e) for h in HABITATS) if mobile
                    else contrib(b, hab, r, e))
        return tot

    out = {}
    items = {}
    for b in birds_all:
        per_hab = {}
        per_hab_items = {}
        for hab in HABITATS:
            per_hab[hab] = [round(sum(one_round(b, hab, r) for r in range(played, 4)), 4)
                            for played in range(4)]
            per_hab_items[hab] = [round(sum(items_round(b, hab, r)
                                            for r in range(played, 4)), 3)
                                  for played in range(4)]
        # The eight "if this bird is rightmost, move it to another habitat" birds are not
        # stuck in one row. Played well they end each round in whichever habitat is being
        # chased, so their goal row is the per-round BEST rather than one column -- which
        # is the only concrete thing migration buys, since the move itself produces
        # nothing.
        per_hab["move"] = [
            round(sum(one_round_mobile(b, r) for r in range(played, 4)), 4)
            for played in range(4)]
        per_hab_items["move"] = [
            round(sum(items_round(b, None, r, True) for r in range(played, 4)), 3)
            for played in range(4)]
        out[b["id"]] = per_hab
        items[b["id"]] = per_hab_items
    return out, items


if __name__ == "__main__":
    import fetch_data
    bs = fetch_data.load_birds()
    birds, eggs = board_state()
    print("board state at the end of each round:")
    print("   birds " + "  ".join("%.2f" % x for x in birds))
    print("   eggs  " + "  ".join("%.2f" % x for x in eggs))

    F = faces()
    print("\nmarginal VP of one more item (green side, 3 players):")
    print("   %-52s %-24s %s" % ("goal face", "benchmark by round", "VP per item"))
    for name in sorted(F):
        mus = F[name][0]
        m = [marginal_vp(mus[r], r, "green") for r in range(4)]
        print("   %-52s %-24s %s" % (name,
              " ".join("%4.1f" % x for x in mus),
              " ".join("%5.2f" % x for x in m)))

    g, _items = build(bs)
    tot = [(b, max(g[b["id"]][h][0] for h in HABITATS)) for b in bs]
    tot.sort(key=lambda t: -t[1])
    print("\ngoal EV for a bird played at the start of round 1 (best habitat):")
    for b, v in tot[:10]:
        print("   %-26s %+.2f   %s nest, limit %d" % (b["name"], v, b["nest"], b["eggLimit"]))
    print("   ...")
    for b, v in tot[-5:]:
        print("   %-26s %+.2f   %s nest, limit %d" % (b["name"], v, b["nest"], b["eggLimit"]))
    print("\nmean %.2f   min %.2f   max %.2f"
          % (sum(v for _, v in tot) / len(tot), tot[-1][1], tot[0][1]))
