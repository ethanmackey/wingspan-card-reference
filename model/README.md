# Ethan Rankings — expected VP by round

Computes, for each of the 180 core Wingspan birds, the **expected victory points if that
bird is played at the start of round 1, 2, 3, or 4** — raw VP, net of what the bird costs
to play. No replacement baseline.

Surfaced in `wingspan-guide.html` as a second ranking (`Tuck and Cache | Ethan Rankings`)
with a round selector and a live resource-value panel.

## Pipeline

Python **compiles**, JavaScript **scores**. Python's job is not to produce numbers — it
turns 180 free-text powers into structured effect specs. The arithmetic lives in JS so the
resource sliders re-score all 180 birds in the browser.

```
cache/master.json              source data (navarog/wingsearch, GPLv3)
        │
fetch_data.py                  load, filter to Set=="core", coerce nulls
templates.py                   65 power templates -> effect-atom specs (hand-authored)
predator.py                    dice-predator odds from tray occupancy
params.py                      every tunable number; nothing numeric lives elsewhere
derive_prices.py               (offline) the food/card fixed point + selection premiums
        │
compile_specs.py  ──────────>  ev_bundle.js   EV_PARAMS + EV_BIRDS (180 specs, keyed by id)
ev_score.js                    evScore(spec, round, params) -> {total, parts}
ev_ui.js                       ranking toggle, round selector, sliders, modal breakdown
ev_style.css
        │
inject.py         ──────────>  wingspan-guide.html
```

## Commands

```bash
python compile_specs.py     # regenerate ev_bundle.js  (asserts 180/180 template coverage)
node   verify.js            # model assertions; --full for the whole 180x4 table
node   compare.js           # cross-check against the imported Tuck and Cache tier list
node   compare.js --baseline        # rank deltas vs model/baseline.json
node   compare.js --baseline --write  # re-freeze that baseline, after a deliberate change
python inject.py            # wire everything into wingspan-guide.html
node   browser_check.js <password>   # headless Chrome end-to-end check + screenshots
```

The derivations, each runnable on its own to show its working:

```bash
python predator.py               # dice-predator odds by habitat and round
python derive_prices.py          # the food/card fixed point and the selection premiums
```

`compare.js --baseline` is what gates a change that is supposed to be numerically inert:
it freezes the 180×4 table and reports every cell that moves. The three-block restructure
was held to 1e-9 on it and came in at 3.6e-15.

`inject.py` always injects from `../wingspan-guide.orig.html`, a pristine pre-injection
snapshot it creates on first run, so it is freely re-runnable while iterating. Every edit
asserts it matched, so a future change to the guide fails loudly rather than silently
producing a half-wired page.

## Resolution

**Components are quarter points; everything derived from them is exact.** An egg is 1.00, a
turn 2.00 rising to 3.50, a card 2.00 falling to 0.50 — the numbers you reason with at the
table, and the ones `params.py` holds on the 0.25 grid. A price times a probability times an
activation count is *not* a quarter, and it is no longer pretended to be: per-firing values,
round contributions, ceiling deductions, block lines and totals are all exact. Wood Duck
scores `+16.81`, not `+16.75`.

The model used to snap every one of those, so that a breakdown could be checked by eye. It
cost more than it bought. Any effect worth under an eighth of a point was zeroed (the wild
trade at 0.12, the migration power at ~0.07), and every row it touched carried a residual
that no component in that row explained — the reader saw `1.25 cards × 1.50 +0.13 other` and
had nothing to attach the 0.13 to.

The breakdown still reconciles, now because nothing rounds rather than because everything
rounds the same way: rows sum to the power line, lines sum to their block, blocks reconstruct
the total, all to floating-point tolerance. The one thing a reader still cannot always
reproduce by eye is a product of two figures rounded *for print* — `1.9 cards × 2.00` shows
two decimals apiece, while the model multiplied the unrounded pair.

Never quantized, then or now: probabilities, activation counts, food units, egg counts. Those
are not points. The derived prices are kept in `params.py` at full precision next to the
snapped ones, so the gap is visible rather than silently rewritten.

Ranks and tiers come from the score as printed, to two decimals, so ties are now rare — the
quarter grid used to make a lot of them, and those were real at that resolution.

`verify.js` and `browser_check.js` both assert the whole tree over all 180 birds × 4
rounds — every price a quarter, every group summing exactly, nothing rounded between the
model and the page.

## Auditing a score

Every score bubble on a card is a **button**. Click it and a popover shows the exact
arithmetic that produced the number — and because nothing rounds between the model and the
page, that arithmetic is the model's own, not a rounded retelling of it:

```
Wood Duck  +16.67
ROUND 1 · SITS IN THE FOREST (BEST OF FOREST, WETLAND)

PLAY REWARD          what the turn buys outright                       +6.00
  Face value         4 points on the card                              +4.00
  Egg capacity       4 eggs × 0.50 per egg · the chance a slot holds
                     an egg at scoring                                 +2.00
ACTIVATE REWARD      every forest action activates it                 +18.67
  Power              per activation                                   +10.63
    round 1          1.25 cards × 2.00 × 2 activations                   +5.00
    round 2          1.25 cards × 1.50 × 2 activations                   +3.75
    round 3          1.25 cards × 1.00 × 1 activation                    +1.25
    round 4          1.25 cards × 0.50 × 1 activation                    +0.63
    cross-row card surplus   6.00 of 10.0 usable                           —
  Tempo              covers wetland 60%, so that row can be dropped
                     and its turns spent elsewhere                      +8.04
    round 1          1.1 turns saved × 2.00 VP a turn is worth          +2.28
    round 2          0.8 turns saved × 2.50 VP a turn is worth          +2.10
    round 3          0.7 turns saved × 3.00 VP a turn is worth          +1.98
    round 4          0.5 turns saved × 3.50 VP a turn is worth          +1.68
COST TO PLAY         one turn, benchmarked against laying eggs          −8.00
  The turn           1 × 2.00 · a lay-eggs action instead               −2.00
  Food               3 food × 2.00                                      −6.00
────────────────────────────────────────────────────────────────────────────
Total                                                                  +16.67
```

Every count in that column is a number printed on the card. Feasibility gates are all
**1.00** since 2026-08-26 (see *Best-case feasibility* below), so a power that needs a
resource spent shows its full value and the gate line no longer appears — Common Raven's
"discard 1 \[egg] to gain 2 \[wild]" reads

```
    round 1          2 food × 2.00 − 1 egg × 1.00                       +3.00
```

Under the old gates the same line carried a `× 0.95 · the chance you have a spare egg to
spend` factor and came to +2.85. The gate was named rather than folded into the count, so
that every figure stayed a number printed on the card; that property is now free.

rather than the `1.9 food × 2.00 − 0.95 eggs × 1.00 + 0.19` it used to, where not one of
the three figures was on the card and the 0.19 was the food-usability multiplier with
nowhere else to go.

The `1.25 cards` is the whole of "draw 2 \[card\], then discard 1": one card kept plus
one filtered, and a filtered card is worth `DRAW_FILTER_VALUE` (0.25) of a real one. Both
halves are priced in cards, so both are named in cards — there is no unexplained
remainder.

Every column adds up exactly. Note what each line has to tell you: the resource a power
gains and what that resource is worth **in the round the firing happens** (a card is 2.25
in round 1 and 0.50 in round 4 — that decay is the whole reason a draw engine fades);
activations as whole actions, because you either take an action or you do not; and the
tempo term in actions saved rather than rows retired.

The panel above the gallery is a read-only reference: what the model thinks each thing is
worth, per round, with the round in use picked out. It used to be sliders. Everything on it
is now either derived or pinned by rule, and a control you can drag implies the value is a
matter of opinion.

`browser_check.js` asserts the bubble's figure equals the popover's total and header, that
every figure on the page prints as a two-decimal number, and that the traced rows reconcile
exactly for all 180 birds × 4 rounds.

## The model

Three blocks, in the shape the decision has: what the turn buys you outright, what the
bird pays out every time it fires, and what the turn costs.

```
VP(bird, R) = PLAY REWARD + ACTIVATE REWARD − COST TO PLAY

PLAY REWARD     faceVP + eggCapacity
                + (white powers, which resolve once, on the play turn)
ACTIVATE REWARD Σ_r activations[r] × EVperActivation[r]      (brown and pink)
                + tempo: actionsSaved × what a lay-eggs action yields
COST TO PLAY    actionVP(R) + effectiveFoodUnits·foodVP(R) + eggCost(R)
```

A bird has exactly one power colour, so routing its power value is a partition rather than
a split -- white to the play block, brown and pink to the activate block, with the off-row
tempo a power earns following it into the same block. `verify.js` and `browser_check.js`
both assert over all 180 birds × 4 rounds that each block equals the sum of its own named
lines and that the three reconstruct the total; every line of the score popover sits in
exactly one of them.

Currency is valued at the round the activation **occurs**, not the round the bird was
played. That is what makes a food-gaining brown power decay toward round 4 while a tucking
or egg-laying power holds full value: eggs, cached food and tucked cards are worth exactly
1 VP right up to scoring, but loose food and loose cards are worth almost nothing on the
final turn.

Assumes a 3-player game.

### The two end-game scoring channels — removed

The model used to credit every bird with a share of both scoring tracks that sit outside
the card: **bonus-card qualification** (`bonusRaw × kHold/26`, the marginal VP of each of
the 26 bonus cards the bird's flag columns qualify it for) and **end-of-round goals** (a
per-habitat, per-round-played table over the 16 core goal faces, each with a 1/16 chance
of being live in a given round). Both are gone. `evScore` now scores only what the card
itself buys: face value, egg capacity, its power, and the tempo the power earns.

The case for removing them is what the numbers did rather than what they modelled:

- Together they were worth **2.12 VP of an average round-1 bird** — a near-flat pedestal.
  It moved the level of the whole distribution far more than it separated any two birds.
- Agreement with the imported tier list barely notices: Spearman in round 1 goes
  **0.674 → 0.671**, round 4 **−0.290 → −0.295**. Two and a half thousand lines of
  derivation, and its net contribution to the ranking was inside the noise.
- Both depend on things a per-bird model cannot see. A bonus card's marginal VP depends on
  how many other qualifying birds are on *your* final board; a green goal tile pays by
  where you *rank* against two opponents. Pricing them per card meant assuming a board
  and a table, and the assumption did more work than the card did.
- The goal term was also the front-loaded half of the round decay — a bird played in round
  1 was on the board for four scorings, one played in round 4 for exactly one — so it was
  steepening `mean R1 − mean R4` on top of every other reason that mean already falls.

The derivations are kept in `attic/` (`goals.py`, and `build_bonus_marginals` /
`parse_bonus_vp` from the old `params.py`) rather than deleted, along with the pre-removal
`ev_bundle.js`, so the removal is reversible and the working is still readable. Dropping
the per-habitat goal tables and the bonus flags also took `ev_bundle.js` from **109 KB to
45 KB**.

`bonusDraw` is a separate thing and stays: it prices the *power* "draw 2 bonus cards, keep
1" as a card-shaped draw, which is a real gain for the handful of birds that have it,
independent of whether the model credits every bird for the cards it happens to qualify
for.

### Food-type flexibility — removed

One food is one food, on both sides of the ledger. A bird's food cost is the pip count
printed on the card times the round's food price, and a power that gains food is paid the
round's food price per unit, whatever type it names.

Two models used to sit here and both are gone:

- **Cost side** (`foodEff`, `FOOD_RESTRICT`). Two pips of the same printed cost were not
  the same cost: the feeder serves seed and invertebrate off two of the six die faces and
  fish, fruit and rodent off one, so `difficulty = 1 / (1 − P(absent from all five dice))`
  gave wild 1.000, an "or" menu 1.032, seed/invert 1.152, fish/fruit/rodent 1.672 — plus a
  **concentration** surcharge of +10% per repeated pip, because the real tray is persistent
  and a tray showing no rodent this turn very likely shows none next turn. Normalized over
  the 180 birds, so Golden Eagle (3 rodent) paid 4.25 for a printed 3 while Whooping Crane
  (3 wild) paid 2.54.
- **Gain side** (`FOOD_USABILITY`, `CHOICE_USABILITY`). A specific food is worth less than a
  wild one because it may not fit what you want to play next: wild ×1.05, seed/invertebrate
  ×0.98, fish ×0.92, fruit ×0.88, rodent ×0.85, and an "X or Y" menu ×1.039.

The reason both went is the **score popover**. It exists so that every figure on it can be
checked against the card, and these two were the only terms that broke that: the cost line
had to read "3 food, but 2.90 to pay", and a power reading "gain 2 \[wild]" priced its two
food at 2.10, leaving a stray 0.10 that could only surface as an unexplained constant at
the end of the line. A number you cannot reconcile against the card costs more trust than
a ±15% correction buys.

**It was not free, and this is the honest cost.** Unlike the two scoring channels, food
flexibility was doing real work: Spearman against the imported list fell **0.671 → 0.627**
in round 1 and **0.539 → 0.467** in round 2. The mean-by-tier grouping stays monotonic
(S +13.8, A +8.8, B +6.7, C +6.3, D +3.0, F +2.0), so the signal is intact, but this
removal traded measurable agreement for a readable popover where the previous one traded
almost nothing.

It also split the Power Four, and the way it split them is worth knowing. Killdeer and
Franklin's Gull trade an egg for **cards** and did not move (#2, #3); Common and Chihuahuan
Raven trade for **wild food** and fell to #15 and #16. A 5% price change should not cost
4.7 VP — but gained food feeds the off-row consolidation term through a *squared* depth, so
it compounds, and both ravens lost ~3.9 VP of consolidation credit alone. That sensitivity
predates this change and is the first thing to look at in the next calibration pass.

`AVAIL_FEEDER` survived that pass on the grounds that P(the type is showing in the feeder)
— 0.42 for a rodent against 0.70 for a seed — was a far larger effect, and about whether
the food arrives at all rather than how well it fits once it has. It is **now 1.00 too**,
under the best-case rule below: whether the die is showing is something the player has real
influence over, and it was the largest surviving probability in the model. `food_cost.py`
and the usability tables live in `attic/`; `derive_prices.py` still prints the choice
premium if you want to see how big the retired effect was.

### The card price is derived; the food price is not

A card is not worth an average bird. Turns are the binding constraint, so an extra card
does not buy you an extra bird — it buys you a better one. Its price is a selection
premium, `E[best m of n+1] − E[best m of n]` over the model's own distribution of bird
values, solved as a fixed point (`python derive_prices.py`, converges in 11 damped
iterations). It lands **well above** the hand-set value it replaced —
1.55/1.15/0.75/0.30 → **2.63/2.38/1.32/0.42** — and it is the largest single improvement
in the model's agreement with the reference list.

The same integral replaces two unrelated guesses about selection: the tray-draw premium
(1.20 → a derived per-round 2.14/1.87/2.01/2.54, close to inert either way) and the
"[x] or [y]" food premium (1.02 → 1.039, which *confirms* the guess — the version that
reads 1.49 is double-counting availability, which `evAvail` already computes).

Food resisted. Regressing gross bird value on effective food units converges cleanly to
1.22/0.94/0.73/0.45, and shipping that costs round-1 correlation 0.639 → 0.536. It
measures what the *designers* charge for a food when pricing a card, not what a food is
worth to a player mid-game — and its round shape comes out **rising**, because face VP does
not decay. What kills late food is having no turn left to spend it. `RESOURCES.food` stays
hand-set, deliberately. Both are still sliders.

### Best-case feasibility — every gate is 1.00

**A bird whose power needs a resource spent or a slot open is scored assuming it has one**
(2026-08-26, Ethan's instruction). Killdeer's "discard 1 \[egg], draw 2 \[card]" is priced
at two full cards minus one full egg, not at 45% of that on P(you kept an egg back).

The reasoning: the prerequisite is something the player *arranges*. You hold the egg back,
you keep a card in hand, you play the bird into an open column, you refill the feeder before
you need the rodent. Discounting the power for the chance you failed to arrange it scores
the pilot rather than the card, and the model's job is to rank cards.

Retired to 1.00, with the old values kept in `params.py` for the record:

| gate | what it asked | R1 → R4 |
|---|---|---|
| `spareEgg` | a spare egg on a bird to discard | 0.45 0.70 0.85 0.90 |
| `spareFood` | a spare food in supply to discard | 0.75 0.80 0.78 0.72 |
| `hand` | a spare card in hand to tuck | 0.90 0.88 0.84 0.78 |
| `rightmost` | this bird is still rightmost | 0.45 0.55 0.68 0.88 |
| `openColumn` | an open column in the target habitat | 0.98 0.92 0.78 0.55 |
| `AVAIL_FEEDER` | the named food is showing | 0.42 rodent … 0.70 seed |

`GATES_IN_ROW` goes with them: it existed to give in-row birds a gate near 1.00, which is
now what everyone gets.

Two of these are worth naming as deliberate rather than incidental. `rightmost` is not
strictly a "do you have it" question — it gates the eight T04 birds and it is self-limiting
at the table, since playing another bird in that row ends it; maxed anyway, on the same
rule. `openColumn` no longer reaches a scored term at all, surviving only as the modal's
`playability` readout, so its move changes display and not ranking.

**What it moved.** 198 of 720 cells. The gainers are exactly the gated archetypes — tuck-
from-hand (Blue Jay #70→#38, Clark's Nutcracker #71→#40, Canada Goose #115→#88) and
discard-food-to-tuck (Acorn Woodpecker #56→#26, Red-Headed Woodpecker #45→#18). The S-tier
four tightened to round-1 #2/#3/#4/#5 and their separation from A widened to +14.9 against
+7.0. The one cost is Common Raven's habitat, described above.

### Row consolidation — the mechanic that decides the top of the list

Forest and wetland exist to **feed** the engine; grassland is the engine's **output**. So a
bird that supplies food or cards from a habitat that is not that resource's own row does
something categorically different from one that merely supplies more of it: it makes the
row itself optional. You stop spending turns there and pour them into the grassland, and
your remaining cubes concentrate into fewer rows and reach deeper, higher-yield columns.
You play the rest of the game on two rows instead of three.

**Off-row only.** Tempo is credited for the **action cubes the bird saves**, never for the
resources it generates — those are already paid in full, at gain-side prices, in the power's
own line. So the term fires only when the resource is *not* natively available from the row
the bird sits in. A wetland bird that draws cards saves nothing: you took the wetland turn
anyway, and the extra card is worth exactly the extra card. A *grassland* bird that draws
cards retires the wetland outright. `OFF_ROW_SAME_ROW_WEIGHT` is 0.00 for all three
resources (2026-08-26, Ethan's instruction); it was 1.00 for food and card for five days
before that, which paid dense on-row engines for retiring the very row they lived in and
put four wetland card-drawers — Canvasback, Northern Shoveler, Spotted Sandpiper, Mallard —
6.70 VP above where they belong in round 1.

This is why the imported tier list's entire S tier is four cards with the same shape —
Common Raven, Chihuahuan Raven, Franklin's Gull, Killdeer — every one of which converts
eggs (the grassland's output) into food or cards, from a habitat that includes the
grassland.

A purely per-resource model cannot see any of it. Before this term existed the model
scored all four in the bottom quarter, and it placed **Killdeer in the wetland and Common
Raven in the forest** — both the wrong rows.

Four things were needed:

**1. Habitat-aware feasibility gates.** A brown power resolves *after* the row's action
benefit, so a "discard 1 egg" power sitting in the grassland fires immediately after you
laid 2–4 eggs: it essentially never misses. The habitat-blind 0.45 "do you have a spare
egg" gate understated the whole egg-conversion archetype by more than half. In-row it was
0.95 (`GATES_IN_ROW`).

*Superseded 2026-08-26 by best-case feasibility — every gate is 1.00, so this correction is
subsumed rather than disabled: all four birds now get what the in-row birds used to get.
The one visible consequence is that Common Raven, the only tri-habitat card of the four,
no longer has a reason to sit in the grassland and takes the wetland instead. See below.*

**2. Freed turns land on BOTH surviving rows, not just the grassland.** Retiring a row
leaves two rows standing. The grassland takes the larger share because eggs are points
outright, but the surviving means-row keeps a real slice: retire the wetland and you still
need food, retire the forest and you still need cards. `FREED_TO_GRASSLAND = 0.55` splits
them. Crediting only grassland birds made the mechanic arbitrarily asymmetric and hid the
one bird in the set that grants cards from the forest — see Wood Duck below.

**3. Every freed turn becomes a lay-eggs action — which activates the bird again.** This is
the compounding half, and the part that makes these cards feel broken rather than merely
good. Retire the forest and those turns go to the grassland; a grassland action activates
*every brown bird in the grassland*, including the one that freed the turn. So the bird
accelerates itself: more activations produce more food, which is what retired the row in
the first place. Common Raven goes from 6.2 activations to **10.9**.

Implemented as one feedback pass, not a fixed point — the extra activations are sized from
a probe pass and not re-fed. That under-credits slightly, which is the safe direction, and
it keeps the figure predictable instead of chasing its own tail. A row has 5 slots, so it
cannot absorb unlimited turns (`ROW_SLOTS`).

**4. The consolidation VP term**, for the eggs those freed turns lay, split across two
channels that scale differently:
  - *reallocation*, **linear** in the fraction retired: every turn the bird frees is
    credited at `resources.action[r]` — **the price of a turn**, the same number the cost
    block charges for the turn spent playing the bird (2026-08-25, Ethan's instruction: one
    number for a turn on both sides of the ledger). It replaced `eggsPerActionBase × eggVP`,
    the bare egg yield of a base lay-eggs action, which sat below the turn price on purpose
    because `actionVP` folds in a grassland brown-engine contribution the activations term
    already counts. Taking the turn price knowingly re-admits a little of that overlap, the
    same trade as `GAIN_SPLIT`. This term *rises* steeply by round 4, because a turn is
    worth more on a developed board while food and cards collapse.
  - *depth*, **squared** — the part that requires actually abandoning the row. A bird
    covering 30% of the forest's job does not let you concentrate anything; you still take
    forest actions, just fewer. Without squaring, every incidental cross-row food gain
    collected a bonus it had not earned and mid-tier birds crowded the round-1 top ten.

All of it sits behind a single **Row consolidation** slider. Setting it to 0 removes both
halves — the VP term *and* the extra activations — so "score resources only" is the whole
truth rather than half of it.

**Validation not tuned for.** Mean round-1 value grouped by imported tier went from a flat,
non-monotonic S=+1.3 / A=+3.4 / F=+1.3 to, *as measured at that pass*:

| imported tier | S | A | B | C | D | F |
|---|---|---|---|---|---|---|
| mean R1 value | **+11.1** | +3.8 | +3.7 | +3.6 | +1.9 | +1.4 |

Perfectly monotonic, with S an order of magnitude clear of the field. Round-1 correlation
rose 0.36 → 0.47 at that pass while round 4 still inverted to −0.43. Only the mechanic was
added; no scores were fitted to the list.

Several passes later (derived prices, then the removal of the two end-game scoring
channels) the grouping is still monotonic and the gap has widened:

| imported tier | S | A | B | C | D | F |
|---|---|---|---|---|---|---|
| mean R1 value | **+13.8** | +8.8 | +6.7 | +6.3 | +3.0 | +2.0 |

`node compare.js` prints this table, so it is the figure to trust over any transcription of
it here. Two of the four S-tier birds are in the model's round-1 top three — Killdeer +15.5
(#2) and Franklin's Gull +15.0 (#3), with Wood Duck +16.7, a B on the list, at #1. The
other two, Common and Chihuahuan Raven, sit at #15 and #16; they were #1 and #2 before
food-type flexibility came out, and why they moved so far on a 5% price change is written
up under "Food-type flexibility — removed".

### Things that turned out to be load-bearing

- **Activation decay is asymmetric.** Forest actions decay 6.6× over the game and wetland
  6.5×, but grassland only 3.0× — you take the eggs action *more* as the game ages. So
  grassland brown powers are structurally the most round-robust, and a multi-habitat
  bird's best habitat legitimately **switches by round** (forest in R1, grassland in R4).
  Recomputed per round.

- **Egg capacity is consumed chronologically.** A "lay 1 egg on this bird" power fills the
  bird from 0 to its egg limit and then stops paying. This has to be blended per round;
  subtracting an overflow at the end double-counts, because the egg credit may already
  have been clamped by a `max(0, …)`. Getting this wrong scored perfectly decent cards at
  −4 VP.

- **The crowding-out discount is zero, not a penalty.** If the power fills a slot your
  grassland action would have filled anyway, it instead frees a fraction of a lay-eggs
  action — and since `actionVP ≡ eggsPerAction × 1.00` by construction, a freed slot is
  worth exactly 1.00 VP. What actually bites is the egg *limit*, and for a 2-egg bird it
  saturates so early the power is worth the same in all four rounds.

- **Diminishing returns are essential.** Turns are the binding constraint (26 of them,
  fixed), so generated food, cards and off-bird eggs are capped at what you can still
  spend. Without this, any "gain 1 food" brown engine prints ~8 VP and dominates every
  round.

- **Two templates move in opposite directions**, both from card decay: "tuck 1, may lay 1
  egg" rises 3.8× per firing across the game, while "draw 1, discard 1" falls 5.2×. Both
  are asserted in `verify.js`.

### Corrections made to the original plan

Three numbers in the plan were re-derived from the game's own structure, and two plan
predictions were wrong:

- **Egg cost to play** was 0/1/1/2. Cost is charged by the habitat column, and at the
  start of round 4 you have ~2.1 birds per habitat, putting the leftmost open column at
  ~3.1 — a **1.07** egg cost, not 2. Charging 2 made a 7 VP bird score negative in round
  4, which is plainly wrong.
- **`actionVP(4)`** was 4.30. Action cubes reset each round and you take only 1–2
  grassland actions per round, so the mean column never passes ~1.6 and base yield stays
  flat at ~2.0 eggs — the row's own escalation contributes almost nothing. Now **3.30**.
- **`bonusDraw`** was 3.20–3.80. The designer's own `VP Average` over the 23 scoreable
  core bonus cards is 1.28 VP; best-of-two selection is worth ~1.6–2.0× that. Now
  **2.10–2.70**. At the old value, 8 of the round-4 top ten were the same template.
- A design pass claimed egg cost is charged by the *play-a-bird action row* (which resets
  each round), implying a start-of-round play costs 0 eggs in every round. That is wrong —
  the cost is per habitat column, which is permanent.
- The plan predicted every no-power bird rises R1→R4. The closed form is sharper: the
  slope is `foodCost·Δfood − Δaction − Δegg + Δcapacity`, so there is a **break-even food
  cost** near 2. `verify.js` asserts each bird's direction against its own slope, and the
  delta against the closed form exactly.
- The plan predicted the `play_extra_bird` pool cap binds in round 1. It cannot: all ten
  core birds with that power are **white** (one-time), so a single firing never approaches
  a game-long pool. The cap is retained for correctness but is inert for the base set.

### Wood Duck — and a template bug it exposed

Wood Duck is the **only bird in the set that grants cards from the forest**, which is what
lets you abandon the wetland outright. The model had it in C tier.

Two separate things were wrong, and the first was not a modelling gap but a plain bug:

- **"Draw 2 [card]. If you do, discard 1 at the end of your turn" is net +1 card**, not a
  zero-net filter. The `draw_filter` template took only the draw count and threw the
  discard count away, flattening all eight birds in the family into pure filters. Worse,
  because the atom then logged no card *units*, it also stripped every one of them of
  cross-row credit. Five of the eight actually net a card per activation; Wood Duck is the
  only one that can sit in the forest, so the bug erased exactly its defining property.
- **Freed turns only fed grassland birds** (the point above).

With both fixed, Wood Duck goes from C tier to **#2 overall (S tier)** and — the part worth
trusting — the model works out *on its own* that it belongs in the **forest** rather than
the wetland, retiring 66% of the wetland's job and gaining +1.5 extra forest activations
for it.

The template fix was not local to one bird. Four *other* birds in that family are A tier on
the imported list and the model had been burying them; Pied-Billed Grebe and Ruddy Duck
went from roughly #147 to #88. The A-tier mean rose from +3.8 to **+4.3**, making the tier
means strictly monotonic for the first time, and round-1 correlation rose 0.47 → **0.51**.
Fixing one bug the user's observation exposed improved agreement across a whole tier.

Ordering caveat, stated plainly: consensus puts Wood Duck around 5th; the model has it 2nd.
The top-five *set* is now exactly right — the four egg-converters plus Wood Duck — but the
order inside that set is a finer distinction than this model can claim to resolve.

### Mourning Dove — eggs are currency, not only points

Consensus rates Mourning Dove A; the model had it #126, and had it *below* Northern
Bobwhite (consensus F) — inverted. Dove is 0 VP / 1 food / 5 capacity / tri-habitat;
Bobwhite is 5 VP / 3 food / grassland-only. The model was rewarding Bobwhite's face value
and blind to what Dove actually buys.

Two fixes, one small and one structural:

- **Egg capacity recycles.** Playing 8 birds costs 4.28 eggs in column fees, and those come
  off your board. A bird whose power is "lay 1 egg on this bird" refills those slots for
  free, so its effective capacity exceeds the printed limit. The model treated the limit as
  fill-once, which made every self-layer go inert the moment it topped up — Dove died in
  round 3. (`EGG_RECYCLE`) #126 → #94.

- **Egg-fee tempo.** Eggs are points *and* the currency that lets you keep playing birds,
  and the second use is satiable (4.28 eggs a game) and front-loaded — which makes it a
  tempo question, not a scoring one. To play into column 2+ you must **already hold** an
  egg, so the grassland turn comes first and the play turn second: two turns for one bird.
  A bird laying eggs in the *forest* hands you that egg on a turn you were spending anyway
  and collapses the sequence to one. A bird laying eggs in the *grassland* cannot — its
  eggs arrive on the very action they were meant to save. (`EGG_FEE_TEMPO`) #94 → **#24**,
  and the Bobwhite inversion is fixed.

**Why the model couldn't see it.** `actionVP` is anchored as `eggsPerAction × 1.00`, which
makes eggs and grassland turns *fungible by construction* — so under that anchor no egg
source can ever show a tempo gain, wherever it sits. That is an artifact of the anchor, not
a fact about the game. What breaks the fungibility is sequencing, and sequencing is
invisible to a model that only counts totals.

`EGG_FEE_TEMPO` is the least-derived number in the model for exactly that reason: it cannot
be read off the anchor chain. It is set at the knee of the agreement curve — correlation
rises 0.524 → 0.542 and then plateaus, so pushing it higher would lift one bird without
improving anything, which is overfitting. It has its own slider.

## Known limits

- **Enabler birds are still undervalued, though much less so.** Row consolidation now
  captures the biggest case — a bird that retires an entire row. What remains uncaptured
  is plain hand-quality and tempo: Mallard and Pied-Billed Grebe have 0 face VP and draw
  cards *from the wetland*, so they make that row better rather than replacing another
  one, and their contribution lands on the birds they let you play.
- **Cross-bird combos are unmodelled** — a per-bird model cannot price "bird A feeds bird
  B". Feeder-dependent forest birds are lower bounds on combo-heavy boards.
- **Food-type flexibility is unmodelled by choice** on both sides: a 3-rodent cost and a
  3-wild cost are the same cost here, and gaining a rodent pays the same as gaining a wild.
  Restrictive-cost birds are therefore over-rated and wild-cost birds under-rated, by up to
  roughly ±40% of one pip. See "Food-type flexibility — removed" for the trade this bought.
- **Both end-game scoring channels are unmodelled by choice** — end-of-round goals (up to
  ~8 VP) and bonus-card qualification. They disproportionately favour cheap birds,
  eggs-in-a-habitat, same-nest and star-nest builds, so a board built around either will
  beat these numbers. See "The two end-game scoring channels — removed" for why pricing
  them per card was worse than leaving them out.

## Correlation with the imported tier list

Spearman against the Tuck and Cache ordering: **+0.63 in round 1, falling to −0.35 by
round 4.** (0.588 → 0.686 over the three-block pass; see
`docs/superpowers/specs/2026-08-25-three-block-frame-design.md`.) Two simplification passes
since, with very different price tags: removing the bonus-card and end-of-round-goal terms
moved round 1 only 0.674 → 0.671, while removing food-type flexibility moved it
0.671 → 0.627. The first was a pedestal; the second was signal, knowingly traded for a
popover whose every figure can be checked against the card. The inversion is the point — that list ranks *opening* strength, so its F tier
(Golden Eagle, Great Horned Owl, Atlantic Puffin: expensive, high-face-value) is exactly
what you want to be drawing in round 4. `compare.js` prints the biggest disagreements in
both directions, and the per-tier means, which are the quickest read on whether the model
has signal.
