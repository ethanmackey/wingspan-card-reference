# -*- coding: utf-8 -*-
"""P(a dice-rolling predator succeeds), computed rather than tabulated.

Thirteen core birds read "Roll all dice **not in birdfeeder**. If any are [x], cache 1
[x]." What that power is worth turns entirely on how many dice are outside the tray when
it fires, and the answer is not one number:

* The tray refills only when it is empty (rulebook r23 p.9: "If the birdfeeder tray is
  ever empty, throw all 5 dice back in", plus the all-same-face reroll). Players take
  roughly one die at a time, so the tray walks 5, 4, 3, 2, 1 and then resets -- occupancy
  just before a take is close to uniform on 1..5, and dice OUTSIDE it uniform on 0..4.
  About one time in five you roll nothing at all and the power simply fails.

* A brown power in the FOREST resolves right after you gained food, so it reads a tray you
  personally just drained. That is worth an extra `FOOD_PER_ACTION` dice on the table --
  and because that figure rises 1.1 -> 2.3 across the game, forest predators get better
  late for a reason nothing else in the model captures.

So the success probability is a function of habitat AND round, not the flat 2x5 grid it
replaces. Given `k` dice outside the tray and a target served by `p` of the six faces,

    P(success | k) = 1 - (1 - p)^k

and the answer is that averaged over the occupancy distribution. Everything here is exact
given the occupancy model; only the occupancy model itself is an assumption, and it is
stated rather than folded into a hand-typed constant.
"""
import params

# Faces serving each food type. The sixth face is seed-or-invertebrate, which is why those
# two are twice as likely to show as fish, fruit or rodent.
FACE_P = {"seed": 2.0 / 6.0, "invertebrate": 2.0 / 6.0,
          "fish": 1.0 / 6.0, "rodent": 1.0 / 6.0, "fruit": 1.0 / 6.0}
DICE = 5


def _occupancy():
    """P(tray holds n dice) just before you look. Uniform on 1..5 -- the tray is drained
    one die at a time and reset from empty, so every level is visited equally often."""
    return [(n, 1.0 / DICE) for n in range(1, DICE + 1)]


def _split(y):
    """A fractional number of dice taken, as a probability over the two whole numbers
    either side of it."""
    lo = int(y)
    return [(lo, 1.0 - (y - lo)), (lo + 1, y - lo)] if y > lo else [(lo, 1.0)]


def success(food, hab, rnd):
    """P(at least one rolled die shows `food`) for a power firing in `hab` in round
    `rnd` (0-based)."""
    p = FACE_P.get(food, 1.0 / 6.0)
    # A forest power fires after your own food gain, so those dice are out too.
    taken = params.FOOD_PER_ACTION[rnd] if hab == "forest" else 0.0
    total = 0.0
    for occ, p_occ in _occupancy():
        for y, p_y in _split(taken):
            left = occ - y
            # Emptying the tray refills it, which puts every die back inside and leaves
            # nothing to roll.
            out = 0 if left <= 0 else DICE - left
            total += p_occ * p_y * (1.0 - (1.0 - p) ** out)
    return total


def table():
    """{habitat key: {food: [P by round]}} in the shape ev_score.js reads."""
    return {key: {f: [round(success(f, key, r), 4) for r in range(4)] for f in FACE_P}
            for key in ("forest", "other")}


if __name__ == "__main__":
    t = table()
    print("P(predator dice roll succeeds), by habitat and round:")
    print("   %-8s %-14s %s" % ("row", "target", "R1     R2     R3     R4"))
    for key in ("forest", "other"):
        for f in ("seed", "invertebrate", "fish", "fruit", "rodent"):
            print("   %-8s %-14s %s" % (key, f,
                  "  ".join("%.3f" % x for x in t[key][f])))
    print("\nreplacing the hand-tabulated grid:")
    for key in ("forest", "other"):
        print("   %-8s %s" % (key, params.P_PRED[key]))
