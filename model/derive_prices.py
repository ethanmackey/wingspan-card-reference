# -*- coding: utf-8 -*-
"""Derive the food and card prices from the bird pool instead of setting them by hand.

`RESOURCES.food` and `RESOURCES.card` are the two prices everything else is measured
against, and both were hand-set. Ethan's rule makes them endogenous:

    "Card value should be approximated from average bird value."
    "Food value should be approximated from expected value of birds for each food cost
     (1 vs 2 vs 3) and how many points they generate."

Both read off the 180 scored birds -- whose scores depend on those same two prices. So
this is a fixed point, and it is solved by damped iteration rather than asserted.

Run:  python derive_prices.py [--apply]

---------------------------------------------------------------------------- the card

A card is not worth an average bird. Turns are the binding constraint in this game, not
cards -- you routinely hold more birds than you have turns left to play -- so an extra
card does not buy you an extra bird. It buys you a better one. Its worth is a SELECTION
premium:

    card[r] = E[ sum of the best m of (n+1) draws ] - E[ sum of the best m of n draws ]

with `m` the plays you have left and `n` the cards that will pass through your hand, both
from the model's own turn structure, and the draws taken from the empirical distribution
of what the model says the 180 birds are worth in round r. When m >= n every card converts
and the premium collapses to the mean bird value; when n runs well ahead of m -- which is
the normal state of a Wingspan hand -- it collapses toward the gap between your best
unplayed bird and your next one.

The same machinery answers "getting selection on a resource is worth slightly more than the
raw resource": drawing 2 and keeping 1 is this integral with one more draw, which is why
`selection_premium()` below replaces both `DRAW_TRAY_PREMIUM` and `CHOICE_USABILITY`
instead of leaving them as two unrelated guesses.

Floored at the tuck option value, which must never be zero -- that floor is what lets a
tuck engine turn a dead card into a 1.00 VP tuck.

---------------------------------------------------------------------------- the food

Regress each bird's GROSS value (everything except its own food line) on its effective
food units, over all 180 birds, at each round. The slope is what the designers charge for
a food, read off the cards rather than assumed.

This gives a LEVEL and, deliberately, not a shape. The regression cannot see the decay
that makes food worthless by round 4: face VP does not decay, so an expensive bird is
still worth its points in round 4 and the slope barely moves across rounds. What kills
late food is that there is no turn left to spend it on, which is a fact about the horizon
and not about the exchange rate. So the derived level is applied to the existing
supply-side shape rather than replacing it. That split is the finding, not a fudge --
`--apply` prints both so the flatness is visible.
"""
import json
import os
import subprocess
import sys

import params

HERE = os.path.dirname(os.path.abspath(__file__))

DAMP = 0.5          # x <- (1-DAMP)*x + DAMP*x'; halves the step to keep the loop stable
TOL = 1e-3
MAX_ITER = 20


# ---------------------------------------------------------------- scoring through node
_RUNNER = r"""
const fs=require("fs"),path=require("path"),vm=require("vm");
const HERE=%s;
const over=JSON.parse(process.argv[2]||"{}");
const ctx={module:{exports:{}},Math:Math,console:console,Error:Error,JSON:JSON};
ctx.exports=ctx.module.exports;vm.createContext(ctx);
vm.runInContext(
  fs.readFileSync(path.join(HERE,"ev_bundle.js"),"utf8")+"\n"+
  fs.readFileSync(path.join(HERE,"ev_score.js"),"utf8")+"\n"+
  "this.__o={EV_PARAMS,EV_BIRDS,evScore,evFoodUnits};",ctx);
const {EV_PARAMS,EV_BIRDS,evScore,evFoodUnits}=ctx.__o;
const P=JSON.parse(JSON.stringify(EV_PARAMS));
if(over.food) P.resources.food=over.food;
if(over.card) P.resources.card=over.card;
// The gain-side prices are a fixed fraction of the pay side and must follow it.
P.resources.foodGain=P.resources.food.map(v=>v*%f);
P.resources.cardGain=P.resources.card.map(v=>v*%f);
const out=EV_BIRDS.map(b=>({
  name:b.name,
  units:evFoodUnits(b,P),
  v:[1,2,3,4].map(r=>evScore(b,r,P).total)
}));
process.stdout.write(JSON.stringify(out));
"""


def score_all(food=None, card=None):
    """Score the 180 birds under a candidate price vector, via the same JS the page uses.

    Scoring lives in JavaScript so the sliders can be live; re-implementing it in Python
    to run this loop would create a second scorer that could silently disagree with the
    one that ships.
    """
    # Gain == pay (1.0) by rule now -- see the "gain == pay" note in params.py. The
    # two slots stay in the template so the runner still mirrors RESOURCES exactly.
    runner = _RUNNER % (json.dumps(HERE), 1.0, 1.0)
    over = {}
    if food is not None:
        over["food"] = food
    if card is not None:
        over["card"] = card
    p = subprocess.run(["node", "-e", runner, "--", json.dumps(over)],
                       capture_output=True, cwd=HERE)
    if p.returncode != 0:
        sys.exit("node failed:\n" + p.stderr.decode("utf-8", "replace"))
    return json.loads(p.stdout.decode("utf-8"))


# ---------------------------------------------------------------- the card price
def _hand_flow():
    """(plays left, cards through your hand) from each round onward.

    Setup keeps ~3 of the 5 dealt birds; after that every wetland action brings more.
    """
    plays, cards = [], []
    for r in range(4):
        m = sum(params.N_PLAY[k] for k in range(r, 4))
        n = sum(params.U["wetland"][k] * params.CARD_PER_ACTION[k] for k in range(r, 4))
        if r == 0:
            n += 3.0                      # the birds you keep at setup
        plays.append(m)
        cards.append(n)
    return plays, cards


def selection_premium(values, m, n, trials=4000, seed=11):
    """E[best m of n+1] - E[best m of n], over draws from `values`.

    This is what one more option is worth when you can only act m times. With m >= n it is
    just the mean -- every card gets played. With n well past m it decays toward the gap
    between the m-th and (m+1)-th best, which is the real value of a card in a hand you
    cannot empty.
    """
    import random
    if n <= 0:
        return 0.0
    rng = random.Random(seed)
    mi, ni = max(1, int(round(m))), max(1, int(round(n)))
    tot = 0.0
    for _ in range(trials):
        draw = [values[rng.randrange(len(values))] for _ in range(ni)]
        extra = draw + [values[rng.randrange(len(values))]]
        draw.sort(reverse=True)
        extra.sort(reverse=True)
        tot += sum(extra[:mi]) - sum(draw[:mi])
    return tot / trials


def card_prices(scored):
    plays, cards = _hand_flow()
    floor = params.RESOURCES["card"][3]        # the tuck outlet; never zero
    out = []
    for r in range(4):
        vals = [max(0.0, s["v"][r]) for s in scored]
        prem = selection_premium(vals, plays[r], cards[r])
        out.append(round(max(floor, prem), 4))
    return out


# ---------------------------------------------------------------- the food price
def food_slope(scored, r):
    """Slope of gross value (value + its own food line) on effective food units."""
    price = params.RESOURCES["food"][r]
    xs = [s["units"] for s in scored]
    ys = [s["v"][r] + s["units"] * price for s in scored]
    n = len(xs)
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = sum((x - mx) ** 2 for x in xs)
    return num / den if den else 0.0


def food_prices(scored):
    """Derived LEVEL on the existing supply-side SHAPE. See the module docstring: the
    regression is nearly flat across rounds because face VP does not decay, so it can
    anchor how much a food is worth but not how fast that worth evaporates."""
    slopes = [food_slope(scored, r) for r in range(4)]
    shape = params.RESOURCES["food"]
    level = slopes[0] / shape[0]
    return [round(v * level, 4) for v in shape], slopes


# ---------------------------------------------------------------- the fixed point
def solve(verbose=True):
    food = list(params.RESOURCES["food"])
    card = list(params.RESOURCES["card"])
    slopes = None
    for it in range(MAX_ITER):
        scored = score_all(food, card)
        f_new, slopes = food_prices(scored)
        c_new = card_prices(scored)
        f_mix = [round((1 - DAMP) * a + DAMP * b, 4) for a, b in zip(food, f_new)]
        c_mix = [round((1 - DAMP) * a + DAMP * b, 4) for a, b in zip(card, c_new)]
        delta = max(max(abs(a - b) for a, b in zip(food, f_mix)),
                    max(abs(a - b) for a, b in zip(card, c_mix)))
        food, card = f_mix, c_mix
        if verbose:
            print("   %2d  food %s   card %s   delta %.4f"
                  % (it + 1,
                     " ".join("%5.2f" % v for v in food),
                     " ".join("%5.2f" % v for v in card), delta))
        if delta < TOL:
            return food, card, slopes, it + 1
    return food, card, slopes, None


# ---------------------------------------------------------------- selection premiums
def tray_premium(scored, r, trials=4000, seed=13):
    """"Draw from the face-up tray" over "draw blind", as a multiplier.

    The bird tray shows 3 cards and the deck offers a blind 4th, so a tray draw is the
    best of ~4 rather than 1 -- but what that is WORTH is still a selection premium
    against a hand you cannot empty, so it runs through the same integral as the card
    price rather than being scored as a bird outright. Replaces DRAW_TRAY_PREMIUM = 1.20.
    """
    import random
    plays, cards = _hand_flow()
    vals = [max(0.0, x["v"][r]) for x in scored]
    rng = random.Random(seed)
    m, n = max(1, int(round(plays[r]))), max(1, int(round(cards[r])))
    blind = best = 0.0
    for _ in range(trials):
        hand = [vals[rng.randrange(len(vals))] for _ in range(n)]
        base = sorted(hand, reverse=True)[:m]
        base_s = sum(base)
        one = vals[rng.randrange(len(vals))]
        pick = max(vals[rng.randrange(len(vals))] for _ in range(4))
        blind += sum(sorted(hand + [one], reverse=True)[:m]) - base_s
        best += sum(sorted(hand + [pick], reverse=True)[:m]) - base_s
    return (best / blind) if blind > 1e-9 else 1.0


# The retired params.FOOD_USABILITY, kept here so choice_premium() below still has
# something to integrate over. See the RETIRED note in params.py.
RETIRED_FOOD_USABILITY = {
    "wild": 1.05, "seed": 0.98, "invertebrate": 0.98,
    "fish": 0.92, "fruit": 0.88, "rodent": 0.85,
}


def choice_premium():
    """"Gain [x] or [y]" over a named food, as a multiplier on the food value.

    USABILITY ONLY. The obvious version of this also credits a menu for being easier to
    FIND -- you miss only if neither food is showing -- and that comes out at 1.49, which
    looks like a large correction and is not one: `evAvail` already computes exactly that
    for an "x|y" food, so folding it in here would charge the same effect twice. What is
    left is the part evAvail cannot see, which is that you take whichever of the two is
    worth more to you.

    INFORMATIONAL ONLY since food-type flexibility came out of the model. Nothing consumes
    this figure any more; it is still computed and printed because it is the derivation
    that says how big the effect it replaced actually was, and the usability table it needs
    is inlined here rather than read from params.py, which no longer carries one.
    """
    use = RETIRED_FOOD_USABILITY
    kinds = [k for k in params.AVAIL_FEEDER["other"] if k in use]
    single = best = 0.0
    for i, a in enumerate(kinds):
        for b in kinds[i + 1:]:
            single += 0.5 * (use[a] + use[b])
            best += max(use[a], use[b])
    return (best / single) if single > 1e-9 else 1.0


if __name__ == "__main__":
    print("starting from the shipped prices:")
    print("   food %s" % " ".join("%5.2f" % v for v in params.RESOURCES["food"]))
    print("   card %s" % " ".join("%5.2f" % v for v in params.RESOURCES["card"]))
    print("\nfixed point (damped %.2f, tol %g):" % (DAMP, TOL))
    food, card, slopes, iters = solve()
    if iters:
        print("\nconverged in %d iterations." % iters)
    else:
        print("\nDID NOT CONVERGE in %d iterations -- do not ship these." % MAX_ITER)

    print("\nfood: regression slope of gross value on effective food units, by round:")
    print("   %s" % " ".join("%5.2f" % v for v in slopes))
    print("   Nearly flat, as expected: face VP does not decay, so the cards keep charging")
    print("   the same exchange rate in round 4 as in round 1. The regression sets the")
    print("   LEVEL; the round shape stays supply-side. See the module docstring.")
    print("\nderived:")
    print("   food %s   (was %s)"
          % (" ".join("%5.2f" % v for v in food),
             " ".join("%5.2f" % v for v in params.RESOURCES["food"])))
    print("   card %s   (was %s)"
          % (" ".join("%5.2f" % v for v in card),
             " ".join("%5.2f" % v for v in params.RESOURCES["card"])))

    scored = score_all(food, card)
    print("")
    print("selection premiums, derived by the same integral:")
    tp = [tray_premium(scored, r) for r in range(4)]
    # DRAW_TRAY_PREMIUM became per-round when it was first derived; the "was a flat"
    # format string did not follow it and had been crashing this print ever since.
    print("   tray draw over blind draw   %s   (shipped %s)"
          % (" ".join("%5.3f" % v for v in tp),
             " ".join("%5.3f" % v for v in params.DRAW_TRAY_PREMIUM)))
    print("   \"[x] or [y]\" over one food  %.3f                       (retired; the model"
          " now pays one price for every food type)" % choice_premium())
