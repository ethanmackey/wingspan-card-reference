# EV model: the three-block frame

Date: 2026-08-25
Status: implemented

## Problem

The model's terms were organized around implementation (engine / off-row / caps), not
around the decision a player makes. Restated in the frame that matches the decision --

    VP = PLAY REWARD + ACTIVATE REWARD - COST TO PLAY

-- six things were missing or hand-set where they could be derived. The largest was
end-of-round goals: worth up to ~8 VP a game and not modelled at all.

## Result

Spearman against the Tuck and Cache list, round 1: **0.588 -> 0.686**. Round 2
0.436 -> 0.557, round 3 0.014 -> 0.153. Round 4 stays inverted at -0.333, which is
correct and is the point: that list ranks opening strength.

Round-1 mean by imported tier, still strictly monotonic and with a much wider top:

| tier | S | A | B | C | D | F |
|---|---|---|---|---|---|---|
| before | +11.5 | +6.5 | +5.8 | +5.2 | +2.6 | +1.9 |
| after  | **+15.9** | +9.2 | +7.4 | +6.5 | +3.8 | +2.9 |

Round-1 top eight now contains all four of the imported S tier plus Wood Duck:
Wood Duck +19.81, Franklin's Gull +18.12, Killdeer +16.85, Brant +15.47, Common Raven
+14.75, Common Yellowthroat +14.57, Red-Breasted Merganser +14.36, Chihuahuan Raven +14.01.

## What was done

### 1. The restructure (numerically inert, and proved so)

A bird has exactly one power colour, so routing power value is a partition, not a split: a
white power resolves on the play turn and belongs to **Play Reward**; a brown or pink
power is only worth what its firings are worth and belongs to **Activate Reward**. The
off-row tempo a power earns follows the power into the same block.

`evScore` returns `parts.blocks.{playReward, activate, costToPlay}`. `verify.js` asserts
over all 180 x 4 cells that each block equals the sum of its own named lines, that the
three reconstruct the total, and that power value is never split across blocks. The
restructure was gated on reproducing the pre-change totals to 1e-9; it did, at 3.6e-15
(pure float reassociation). `compare.js --baseline` is the harness for that.

The trace popover and the modal summary were both regrouped to read in the same shape.

### 2. Food cost restrictiveness (`food_cost.py`)

The pay side was type-blind: `(foodCost - wild) + wild x 0.90`, `x 0.96` for an "or" cost.
A 3-rodent bird paid what a seed/fish/fruit bird paid.

Two effects, from two different facts about the birdfeeder:

- **Type difficulty**, exact and closed-form. Seed and invertebrate are served by two of
  the six die faces, fish/fruit/rodent by one, and since you pick which die to take the
  only thing that can stop you is the type being absent from all five:
  `1 / (1 - P(absent))`. Wild 1.000, "or" menu 1.032, seed/invert 1.152,
  fish/fruit/rodent 1.672. The hand-set 0.90 and 0.96 factors are subsumed by this.
- **Concentration**, which that formula cannot see. It assumes a fresh feeder every look,
  under which three rodents cost exactly three times one. The real tray is persistent --
  refilled only when empty -- so a tray showing no rodent this turn very likely shows none
  next turn. Measured against a persistent-feeder simulation at +10% per repeated pip. The
  simulation's absolute levels are not usable (they would bill this bird for dice that
  went on to pay for other birds); only the ratio is, and it is stable across opponent
  churn rates of 1 and 2.

Normalized so the 180 birds pay the same total as their printed costs, which makes this a
pure redistribution: it re-ranks without moving the food-price anchor. Golden Eagle and
Great Horned Owl (3 rodent) and Atlantic Puffin (3 fish) pay 4.25 for a printed 3;
Whooping Crane (3 wild) pays 2.54. Round-1 Spearman 0.588 -> 0.633.

Agreement keeps rising past the derived point (1.25 and 1.50 score 0.642 and 0.647), so
the term may be under-weighted. Shipped at the derived 1.00 rather than the fitted
optimum, on a `FOOD_RESTRICT` slider.

### 3. End-of-round goals (`goals.py`)

`cache/goals.json` carries all 16 core goal faces (8 tiles, two different goals each).
Setup draws 4 tiles and shows one random side, so `P(a face is round r's goal) = 1/16`.

Scoring read off the printed board in the rulebook rather than recalled -- green side
ranks 4/1/0, 5/2/1, 6/3/2, 7/4/3 by round; blue is 1 VP per item capped at 5.

Green is a **ranking**, so an item's worth is not a fixed number of points; it is how far
it moves you up the order. So the per-item value is computed:

    marginal(face, r) = E[VP(X+1) - VP(X)],  X and both opponents ~ Poisson(mu)

with `mu` the typical count at the end of round r, derived from the board-state series the
model already uses. That is what makes it discriminating rather than a flat bonus -- a
marginal egg is worth 2.13 VP on "platform birds with eggs" in round 1 and 0.40 on "total
birds" in round 4.

A bird played at the start of round R helps rounds R..4 only, so the term is a per-round,
per-habitat table and it participates in the habitat choice. Star-nest birds top it
(Bushtit +4.32) because a star nest counts as every nest type -- which is the case Ethan
named. Mean +1.48 VP, range 0.44 to 4.32.

This does not double-count the bonus cards: a forest bird scores in both channels at the
table.

### 4. Derived card price, rejected food price (`derive_prices.py`)

Both prices were hand-set and both were made endogenous by damped fixed point (0.5
damping, converged in 11 iterations). The two outcomes were opposite.

**Card: shipped.** A card is not worth an average bird -- turns are the binding
constraint, so an extra card does not buy an extra bird, it buys a better one. Its price
is a selection premium, `E[best m of n+1] - E[best m of n]`, over the model's own
distribution of bird values with `m` plays left and `n` cards through the hand. That comes
out **well above** the hand-set value:

    card   1.55 1.15 0.75 0.30   ->   2.63 2.38 1.32 0.42

and it is the single largest improvement in this pass: round-1 Spearman 0.639 -> 0.686,
round 2 0.479 -> 0.555, round 3 0.078 -> 0.152.

**Food: rejected, and the failure is the interesting part.** Regressing gross bird value
on effective food units converges cleanly to 1.22 / 0.94 / 0.73 / 0.45 -- and shipping it
costs round-1 Spearman 0.639 -> 0.536 and drives round 3 negative. Two reasons, both
saying the regression answers a different question: it measures what the *designers*
charge for a food when pricing a card, not what a food is worth to a player mid-game; and
its round shape comes out **rising** (1.22, 1.39, 1.57, 1.68), because face VP does not
decay. What kills late food is having no turn left to spend it, which is a fact about the
horizon, not the exchange rate. `RESOURCES.food` stays hand-set, deliberately.

**Selection premiums, unified.** The same integral replaces two unrelated guesses.
`DRAW_TRAY_PREMIUM` 1.20 -> a derived per-round `[2.138, 1.868, 2.011, 2.537]` (close to
inert -- every value from 1.0 to 2.14 moves round-1 agreement by under 0.001).
`CHOICE_USABILITY` 1.02 -> 1.039, which **confirms** the guess. The obvious version of
that second one reads 1.49, but that credits a menu for being easier to find, which
`evAvail` already computes -- it is a double count, not a correction.

### 5. Exact hunting EV (`predator.py`)

`P_PRED` was a hand-typed 2x5 grid claiming the forest was nearly twice as good for a 1/6
target (0.47 vs 0.25), on the reasoning that your own food action had just pushed ~2 dice
out of the tray.

Derived, that edge disappears. The tray refills the moment it empties (rulebook p.7), and
a refill puts every die back **inside**, leaving the predator nothing to roll. That
cancels the drain almost exactly: forest 0.279 against other 0.282 for a 1/6 target, and
the forest column now *falls* across rounds because your own action takes more dice as
your columns deepen.

This costs a little agreement (0.640 -> 0.637) and the cost is concentrated in two birds
the reference list rates B, Mississippi Kite and Eastern Screech-Owl, both of which drop
~30 places. Recorded as a real disagreement rather than reverted: the old grid's forest
bonus was doing real work in matching the list, and the derivation says it should not
exist.

### 6. Migration

`MOVE_BIRD_VALUE = 0.15` flat, on the eight "if this bird is rightmost, move it to another
habitat" birds. The move produces nothing itself, so the only concrete thing it buys is
that the bird is not stuck in one row.

The first attempt -- take the best habitat per round -- gained them almost nothing, and
that near-zero is informative: the three habitat goals are symmetric, so a bird choosing
blind scores the same wherever it goes. What matters is that only one goal is live per
round and you can **see which at setup**. Choosing the best habitat *per goal face* turns
1-in-3 coverage into full coverage, worth about +1.2 VP. They move from ranks 166-180 to
145-176 -- still filler, which is correct, but no longer pinned to the floor.

### 7. Tier thresholds rescaled

Goals and the card price lifted the round-1 distribution by ~5 VP, and at the old cuts 79
of 180 birds came out S. New cuts reproduce the imported list's tier *sizes* at round 1
(sizes only, not membership, so this rescales the axis without fitting the ranking):
15.0 / 9.5 / 6.5 / 4.5 / 2.0, giving 4 / 32 / 35 / 38 / 56 / 15 at round 1 and emptying to
0 / 0 / 0 / 3 / 48 / 129 by round 4.

### 8. Quarter points, everywhere

Every VP figure the model produces is a multiple of 0.25 -- not only what the page prints
but the intermediate values: each per-firing value, each round's contribution, each ceiling
deduction, each block line, and the prices themselves. The blocks are therefore plain sums
of quarters and the total is a plain sum of the blocks, so a breakdown is the arithmetic
the model actually did. There is no display layer reconciling anything, and
`evDisplay()` is now a pass-through kept only so the UI has one shape to read and a future
regression fails loudly there rather than quietly on screen.

The rule, stated once: **sums are exact, products round to the nearest quarter.** A quarter
times an activation count is not a quarter, so `2.40 firings x 3.00 VP` prints `+7.25`
rather than 7.20. That is the one place a printed multiplication does not reproduce its
row, and it is unavoidable at this resolution.

Prices snapped too, since they are the numbers on the panel:

    food       1.75 1.35 1.05 0.65  ->  1.75 1.25 1.00 0.75
    card       2.63 2.38 1.32 0.42  ->  2.75 2.50 1.25 0.50
    a turn     2.10 2.50 2.90 3.30  ->  2.00 2.50 3.00 3.25
    bonusDraw  2.10 2.30 2.50 2.70  ->  2.00 2.25 2.50 2.75

The derived values are kept in `params.py` at full precision beside the snapped ones, so
the gap stays visible rather than being silently rewritten. Gain-side prices are re-derived
from the *snapped* pay prices rather than snapped from the unsnapped ones -- doing it the
other way compounded two roundings and put `cardGain` R4 at 0.25 against a pay price of
0.50, an implied split of 0.5 rather than the 0.8 the model uses.

Not quantized: probabilities, activation counts, food units, egg counts. Those are not
points, and rounding them to a quarter would be meaningless rather than simple.

**One structural change fell out of it.** The global throughput cap used to *multiply* the
engine, which broke the arithmetic -- the rows added to one figure and the power line
showed another. It is now an explicit, quarter-rounded deduction listed with the other
ceilings, so the column adds up and `capScale` is gone.

**What it cost.** Less than expected, and the direction is not uniform. Round-1 Spearman
went **up**, 0.686 -> 0.698; round 4 improved too, -0.333 -> -0.304; rounds 2 and 3 slipped
slightly (0.557 -> 0.548, 0.153 -> 0.135). Tier means stayed strictly monotonic. The
largest single score move was 1.56 VP and the rank churn sat in the crowded middle of the
list, where the ordering was least meaningful to begin with.

Exactly **one** bird lost its power outright: Green Heron, whose wild trade is worth 0.12 a
firing in every round and now rounds to nothing. The eight migration birds survived by an
accident of the resolution that is worth understanding -- their power is worth 0.0675 a
firing in round 1 (rounds to 0) but 0.132 in round 4, which rounds *up* to 0.25. Rounding
is noise in both directions, not a uniform tax.

**Ties.** Ranks and tiers come from the score, which is now inherently a quarter, so ties
are structural rather than a display artefact: 54 distinct scores across 180 birds in round
1 (largest tie 10), falling to 30 in round 3 (largest tie 16). Birds the model cannot tell
apart share a rank -- competition ranking, alphabetical inside a tie for stability. Rounds
3 and 4 are much coarser because the value spread collapses as the horizon closes. If that
ever needs fixing, the lever is a finer step for the late rounds, not a change to the model.

### 9. Habitat flexibility removed

`omega x (habitats - 1)`, at 0.20 / 0.15 / 0.10 by power colour, paid multi-habitat birds
an option premium. It was double-counting: the real benefit of extra habitats is that the
bird sits in whichever row scores best, and the model already gets that by scoring every
habitat and keeping the winner. Paying again for an option that has already been exercised
is not an option premium, it is a bonus for having a symbol on the card.

Removed outright. `playability` -- P(some column is open) -- survives as a readout in the
modal; it was never a term.

### 10. Readability pass

Six changes, aimed at the same thing: a line in the breakdown should say what it is made
of, not just what it came to.

**Sliders removed.** Every number on the panel is now either derived (the card price, food
difficulty, goal marginals, predator odds, egg fill) or pinned by rule (an egg is a point).
A control you can drag implies the value is a matter of opinion, and these are not any
more. The panel is a read-only reference table with the in-use round highlighted, and the
`state.res / caps / kHold / consol / foodRestrict / goalWeight` override plumbing is gone.

**Egg capacity restated.** Was `(eggLimit - 2) x GAMMA_CAP`, a "spare slots" rate that ROSE
across rounds and was unreadable off the card. Now `empty slots x EGG_FILL[r]`, where
`EGG_FILL` is the chance a slot holds an egg at scoring -- and since an egg is exactly 1 VP,
the line reads `4 eggs x 0.50 per egg = 2.00`.

`EGG_FILL` is derived: ~8.98 eggs sit on ~7.9 birds of mean limit 2.86 at game end, so
0.397 eggs per slot, scaled by the grassland actions still ahead of a bird joining later
(1.00 / 0.82 / 0.60 / 0.34) -> 0.397 / 0.327 / 0.237 / 0.135. Snapped to quarters that is
**0.50 / 0.25 / 0.25 / 0.25**, which lands round 1 exactly on the intended 0.50 and flattens
rounds 2-4. That flattening is the largest single distortion the quarter resolution
imposes: round 4 nearly doubles.

Slots the bird's own power fills are excluded, which is the one real double-count this
reformulation could have introduced -- those eggs are already paid for inside the power.

The direction of the term REVERSED (rising rate -> falling rate), which is correct: a bird
joining in round 4 is present for far less of the laying. Two verify assertions had been
testing the total where the claim was about the power, and were retargeted rather than
relaxed -- "every lay-each-nest bird rises R1->R4" is a statement about the power scaling
with your bird count, and it still holds.

**Bonus cards and goals now show their arithmetic.** Both were single unexplained numbers.

    Bonus cards   qualifies for 6 bonus cards, worth 4.77 VP if you held them all
                  x 2.0 held of the 26 in the deck                          +0.25

    End-of-round  24.0 goal-items (birds and eggs this bird adds, over 4 scorings)
    goals         x 1-in-16 that the face is live x 1.17 VP each when it is  +1.75

The goal line needed a new figure from `goals.py` (`goalItems`, the raw item count behind
the VP) so the three factors could be shown separately rather than pre-multiplied.

**Activations are whole numbers.** `U[hab][r]` is rounded before use, in the model and not
just the display: "2.4 forest actions" is an average over games, not something that happens
at a table, and a power that fires 2.4 times cannot be checked against anything. Grassland
1.1/1.4/1.6/2.1 becomes 1/1/2/2.

**Power rows name the resource.** Each per-round row now reads `resource gained x what it
is worth x activations`, with the resource units captured per firing from the accumulator:

    round 1   (1 card x 2.25 +0.75 other) x 2 activations                   +6.00
    round 4   (1 card x 0.50 +0.25 other) x 1 activation                    +0.75

The resource is priced at the round the firing HAPPENS in, which is what makes the decay
visible. Where a power does more than hand over a resource -- a filter on discards, a gate,
a tuck -- the remainder is named as "other" rather than folded into an invented unit price,
because the row must equal what the model added.

**"Off-row production" is now "Tempo"**, and its rows read `actions saved x the value of the
lay-eggs action each becomes` instead of naming the row being retired.

**Cost:** round-1 Spearman 0.698 -> 0.684, round 2 0.548 -> 0.530, round 3 0.135 -> 0.101,
round 4 -0.304 -> -0.272. Tier means stayed strictly monotonic with S at +16.0 against A at
+10.2. Almost all of that is the whole-activation rounding and the egg-capacity reversal;
both are defensible on their own terms and both were asked for.

## The GAIN_SPLIT question, answered -- negatively

The previous spec called the gap between `GAIN_SPLIT`'s designed 0.50 and shipped 0.80
"the model's most interesting open question" and "the size of the double count the action
frame claims to remove but the data says is partly real". The prediction going into this
pass was that goals and derived prices would supply the missing value and pull the optimum
back toward 0.50.

They did the opposite. Re-swept under the new model, agreement is **monotone increasing
all the way to 1.00**:

| GAIN_SPLIT | 0.40 | 0.50 | 0.60 | 0.70 | 0.80 | 0.90 | 1.00 |
|---|---|---|---|---|---|---|---|
| R1 Spearman | 0.552 | 0.611 | 0.648 | 0.666 | **0.686** | 0.700 | 0.709 |
| S-tier R1 ranks | 103/117/4/8 | 39/60/2/4 | 28/41/2/3 | 17/31/2/3 | 5/8/2/3 | 5/8/2/3 | 5/7/2/3 |

1.00 means the reprice is entirely undone -- gained resources credited at full acquisition
cost while off-row still bills the tempo, which is exactly the double count the action
frame was built to remove.

**Shipped at 0.80 anyway.** The curve no longer has an interior optimum, which means the
parameter is not identified by this evidence: you cannot pick it by maximising the proxy
without simply pushing it to the edge of its range. When the data cannot choose, theory
should, and the action-frame argument for a split below 1.0 still stands. 0.80 sits in the
flat top of the range (0.686 against 0.709) and is the incumbent.

That is a cleaner answer than the old one, and it is a negative result: the reference list
does not support the split at all. It is also worth remembering what the proxy is -- a
list ranking opening strength, which structurally loves resource engines.

## Files

| file | change |
|---|---|
| `food_cost.py` | **new** -- effective food pips: exact type difficulty + simulated concentration |
| `goals.py` | **new** -- 16 core goal faces, benchmark counts, computed per-item marginal VP |
| `predator.py` | **new** -- dice-predator success by habitat and round, from tray occupancy |
| `derive_prices.py` | **new** -- damped fixed point for food/card, plus the two selection premiums |
| `ev_score.js` | three blocks; goal term in the habitat choice; derived food units; per-round predator and tray tables; migration routing |
| `params.py` | derived card price; `FOOD_RESTRICT`, `GOAL_WEIGHT`, `GOAL_GREEN_SHARE`; rescaled tiers; `P_PRED` retired at zero |
| `compile_specs.py` | emits `foodEff`, `goalRaw`; wires the three new modules |
| `ev_ui.js` | three-block popover and summary; `FOOD_RESTRICT` and `GOAL_WEIGHT` sliders |
| `verify.js` | block-partition assertion; slope tests read derived food units and the goal term |
| `compare.js` | `--baseline` / `--baseline --write` rank-delta harness |
| `browser_check.js` | reconciliation replaced by the block identity |

## Verification

`node verify.js` -- ALL HARD CHECKS PASSED. `node browser_check.js Miami` -- PASSED,
including the block identity over all 180 x 4 cells and the popover total matching the
card bubble.

## Known limits, unchanged or new

- **Cross-bird combos** are still unmodelled; a per-bird model cannot price "A feeds B".
- **Goal EV has no replacement baseline** -- an egg on this bird would have gone on some
  other bird. Consistent with the rest of the model (face VP is credited in full too), and
  what discriminates between birds is nest type, habitat and egg limit, which are
  differences rather than levels.
- **The tray-occupancy model** behind `predator.py` is an assumption (uniform on 1..5),
  stated rather than buried. Everything given it is exact.
- **`GAIN_SPLIT` is now unidentified** by the reference list, as above.
