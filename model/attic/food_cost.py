# -*- coding: utf-8 -*-
"""How hard a bird's food cost is to actually pay.

The model prices food at one flat rate per pip, so a bird costing three rodents pays
exactly what a bird costing a seed, a fish and a fruit pays. At the table those are not
the same bird. This module turns a cost into *effective pips*: what the cost would be if
every pip were as easy to obtain as an average one.

Two separate effects, derived from two different facts about the birdfeeder.

**Type difficulty** is exact and closed-form. The feeder holds five dice whose faces are
invertebrate, seed, fish, rodent, fruit and one seed-or-invertebrate face. Since you pick
which die to take, the only thing that can stop you is the type being absent from all
five:

    difficulty(slot) = 1 / (1 - P(no die in the feeder serves this slot))

Seed and invertebrate are served by two faces each, so they are almost always there
(1.15). Fish, fruit and rodent are served by one face (1.67). A wild pip is served by
every face (1.00), and a "[x] or [y]" menu nearly always (1.03). That 1.67 / 1.00 spread
is the whole of the wild premium, derived rather than the flat 0.90 factor it replaces.

**Concentration** is not visible to that formula, and it is the effect worth having. The
closed form assumes a freshly rolled feeder every time you look, and under that assumption
three rodents cost exactly three times one rodent -- three independent draws. The real
feeder is *persistent*: it is refilled only when it drops to one die, so if it shows no
rodent this turn it very likely shows no rodent next turn either. Needing three of one
type means waiting on a pool that does not resample, which is exactly why a 3-rodent cost
feels worse than three separate rare pips.

That correlation has no clean closed form, so `derive_conc_pen()` measures it by
simulation: a persistent five-die feeder, one die taken per food action, refilled at one
die remaining, with opponents also drawing between your turns. Run it with

    python food_cost.py --derive

The absolute levels it prints are NOT usable -- charging "2.35 food actions per rodent"
would bill this bird for dice that went on to pay for other birds. Only the *ratio*
between a concentrated cost and a spread one is used, and that ratio is stable:

    opponent draws between my food actions:   0        1        2
    1 rodent, per pip                       3.695    2.353    2.294
    3 rodent, per pip                       4.454    2.576    2.420   (+9.5% at churn 1)
    1 seed,   per pip                       1.614    1.304    1.311
    3 seed,   per pip                       2.162    1.456    1.471   (+11.7% at churn 1)

Churn 0 is a fantasy (nobody else ever takes a die) and reads far too high; churn 1 and 2
agree closely, which is the reassuring part -- once anyone else is drawing at all, the
answer stops depending on how much. CONC_PEN is set from that band.
"""
import itertools

TYPES = ("invertebrate", "seed", "fish", "fruit", "rodent")
BIT = {t: 1 << i for i, t in enumerate(TYPES)}
ANY = (1 << len(TYPES)) - 1

# The six birdfeeder die faces. The last one is the seed-or-invertebrate face, which is
# why seed and invertebrate are each served by two faces and everything else by one.
FACES = (BIT["invertebrate"], BIT["seed"], BIT["fish"], BIT["rodent"], BIT["fruit"],
         BIT["seed"] | BIT["invertebrate"])
DICE = 5

# Per extra pip of the SAME type beyond the first. See the module docstring for the
# simulation this comes from; 0.10 sits in the middle of the churn-1 / churn-2 band.
CONC_PEN = 0.10


def _p_absent(mask):
    """P(none of the five feeder dice serves a slot accepting `mask`)."""
    miss = sum(1 for f in FACES if not (f & mask))
    return (miss / len(FACES)) ** DICE


def difficulty(mask):
    """Expected food actions to fill one slot accepting `mask`, freshly rolled feeder."""
    return 1.0 / (1.0 - _p_absent(mask))


def slots_for(bird):
    """A cost as a list of slots, each a bitmask of the types that can fill it.

    An "or" cost is a MENU: the wingsearch extract lists every acceptable type but sets
    `Total food cost` to the number of pips actually owed, which for every such bird in
    the core set is 1. A normal cost is one slot per pip, plus one wide-open slot per
    wild.
    """
    if bird["either"]:
        menu = 0
        for t, n in bird["food"].items():
            if n and t in BIT:
                menu |= BIT[t]
        return [menu] * bird["foodCost"]
    slots = [BIT[t] for t, n in bird["food"].items() if n and t in BIT for _ in range(n)]
    return slots + [ANY] * bird["wild"]


def raw_units(bird):
    """Effective pips before normalization: type difficulty, plus the concentration
    penalty for repeats of one type."""
    slots = slots_for(bird)
    seen = {}
    total = 0.0
    for m in slots:
        seen[m] = seen.get(m, 0) + 1
        total += difficulty(m) * (1.0 + CONC_PEN * (seen[m] - 1))
    return total


def effective_units(birds):
    """{bird id: effective pips}, scaled so the set's TOTAL is its printed total.

    The normalization matters: without it this term would not merely re-rank birds, it
    would move the whole food-cost level and silently retune every price anchored to it.
    Scaled this way the food line is a pure redistribution -- the set pays exactly what it
    paid before, just not evenly.
    """
    raw = {b["id"]: raw_units(b) for b in birds}
    printed = sum(b["foodCost"] for b in birds)
    got = sum(raw.values())
    k = (printed / got) if got else 1.0
    return {i: v * k for i, v in raw.items()}, k


# ---------------------------------------------------------------- deriving CONC_PEN
def derive_conc_pen(trials=60000, seed=7):
    """Measure the concentration effect against a PERSISTENT feeder. Not run at compile
    time: it is a Monte Carlo, and the number it produces is already recorded above."""
    import random

    def roll(rng, n=DICE):
        return [FACES[rng.randrange(len(FACES))] for _ in range(n)]

    def sim(slots, churn):
        rng = random.Random(seed)
        tot = 0
        for _ in range(trials):
            feeder, need, acts = roll(rng), list(slots), 0
            while need and acts < 120:
                acts += 1
                cand = [(i, j) for j, d in enumerate(feeder)
                        for i, s in enumerate(need) if s & d]
                if cand:
                    # fill the most constrained slot this feeder can serve
                    i, j = min(cand, key=lambda c: bin(need[c[0]]).count("1"))
                    need.pop(i)
                    feeder.pop(j)
                elif feeder:
                    feeder.pop(rng.randrange(len(feeder)))   # take one anyway; it churns
                if len(feeder) <= 1:
                    feeder = roll(rng)
                for _ in range(churn):                       # opponents draw too
                    if feeder:
                        feeder.pop(rng.randrange(len(feeder)))
                    if len(feeder) <= 1:
                        feeder = roll(rng)
            tot += acts
        return tot / trials

    R, S = BIT["rodent"], BIT["seed"]
    out = {}
    for churn in (0, 1, 2):
        row = {}
        for label, sl in (("1 rodent", (R,)), ("3 rodent", (R, R, R)),
                          ("1 seed", (S,)), ("3 seed", (S, S, S)),
                          ("3 wild", (ANY, ANY, ANY))):
            row[label] = sim(sl, churn) / len(sl)
        out[churn] = row
    return out


if __name__ == "__main__":
    import sys, fetch_data
    birds = fetch_data.load_birds()

    print("slot difficulty (expected food actions to fill one, fresh feeder):")
    for label, m in (("wild", ANY),
                     ("menu [x]/[y]", BIT["invertebrate"] | BIT["fruit"]),
                     ("seed / invertebrate", BIT["seed"]),
                     ("fish / fruit / rodent", BIT["rodent"])):
        print("   %-22s %.4f" % (label, difficulty(m)))

    eff, k = effective_units(birds)
    print("\nnormalizing factor %.4f (set total pips is preserved exactly)" % k)
    by = sorted(birds, key=lambda b: -(eff[b["id"]] - b["foodCost"]))
    print("\npaying MORE than the printed cost:")
    for b in by[:8]:
        print("   %-26s %d -> %.2f   %s" % (b["name"], b["foodCost"], eff[b["id"]],
              {t: n for t, n in b["food"].items() if n}))
    print("\npaying LESS:")
    for b in by[-8:]:
        tag = "wild" if b["wild"] else ("[or]" if b["either"] else "")
        print("   %-26s %d -> %.2f   %s %s" % (b["name"], b["foodCost"], eff[b["id"]],
              {t: n for t, n in b["food"].items() if n}, tag))

    if "--derive" in sys.argv:
        print("\nCONC_PEN derivation (persistent feeder, %d trials):" % 60000)
        for churn, row in derive_conc_pen().items():
            print("   opponent draws between my food actions: %d" % churn)
            for label, v in row.items():
                print("      %-10s %.3f per pip" % (label, v))
            print("      3-rodent penalty %+.1f%% - 3-seed penalty %+.1f%%"
                  % (100 * (row["3 rodent"] / row["1 rodent"] - 1),
                     100 * (row["3 seed"] / row["1 seed"] - 1)))
