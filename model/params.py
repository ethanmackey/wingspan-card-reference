"""Every tunable number in the model, in one place.

Nothing numeric belongs anywhere else. These values are emitted into the page as
EV_PARAMS defaults; the seven resource values are exposed as live sliders, so
the page can re-score all 180 birds without re-running Python.

The whole table is anchored to the lay-eggs action -- the one basic action whose output
is denominated directly in VP with no conversion loss. actionVP(r) := expected eggs from
one lay-eggs action in round r. Everything else is priced off that chain.
"""
import math
import re

# ---------------------------------------------------------------- resource values
# Indexed [r1, r2, r3, r4] by the round in which the currency is GAINED, not the round
# the bird was played. Eggs / cached food / tucked cards are terminal -- they are already
# VP on the board -- so they are pinned at 1.00 by rule, not by estimate.
RESOURCES = {
    "egg":         [1.00, 1.00, 1.00, 1.00],
    "cachedFood":  [1.00, 1.00, 1.00, 1.00],
    "tuckedCard":  [1.00, 1.00, 1.00, 1.00],
    # HAND-SET at [2.00, 2.50, 3.00, 3.50] (2026-08-25, Ethan's instruction): a turn is
    # worth 2 points to start and half a point more each round. The derivation it replaces
    # read 2.10 / 2.50 / 2.90 / 3.30 -- close enough that this is the same claim stated in
    # numbers you can hold in your head, which is the standing rule for every price here.
    #
    # Rises because a late lay-eggs action on a developed board yields more eggs. But only
    # moderately -- the row's own escalation contributes almost nothing, because action
    # cubes RESET every round and you take just 1-2 grassland actions per round, so the
    # mean column never gets past ~1.6 and base yield stays flat at ~2.0 eggs in all four
    # rounds. The entire rise comes from brown grassland engines and food->egg tolls.
    # An earlier draft used 4.30 in R4, which implied +2.3 eggs from engines alone -- an
    # engine-heavy build, not an average one -- and made a 5 VP bird not worth a round-4
    # turn, which is wrong. Turn-weighted mean here is 2.65 VP/turn, i.e. a ~69 point
    # game, the right band for average 3-player.
    "action":      [2.00, 2.50, 3.00, 3.50],
    # Falls: food is instrumental only, and its exit paths evaporate as the horizon ends.
    # Food left in your supply at scoring is worth exactly 0.
    #
    # NOT derived, and the attempt is worth recording. derive_prices.py regresses each
    # bird's gross value on its effective food units and reads the slope as "what a food
    # buys"; it converges cleanly to 1.22 / 0.94 / 0.73 / 0.45. Shipping that COSTS a lot
    # of agreement -- round-1 Spearman 0.639 -> 0.536, round 2 0.479 -> 0.306, round 3 to
    # negative. Two reasons, and both say the regression is answering a different
    # question. It measures what the DESIGNERS charge for a food when they price a card,
    # not what a food is worth to a player mid-game. And its round shape comes out RISING
    # (1.22, 1.39, 1.57, 1.68) because face VP does not decay, which is backwards: what
    # kills late food is having no turn left to spend it, a fact about the horizon rather
    # than the exchange rate. Kept hand-set, deliberately.
    #
    # Set to 2.00 / 1.50 / 1.00 / 0.50 on 2026-08-25 at Ethan's instruction -- the same
    # straight 0.50-a-round decay as the card price, so the two resources are priced
    # alike. Was 1.75 / 1.35 / 1.05 / 0.65.
    "food":        [2.00, 1.50, 1.00, 0.50],
    # HAND-SET, at Ethan's instruction (2026-08-25): a card and a food are both worth 2.00
    # in round 1 and shed 0.50 a round from there. This is a deliberate override of the
    # fixed-point derivation in derive_prices.py, which is still there and still runs --
    # it lands at 2.63 / 2.38 / 1.32 / 0.42, reading a card's price as the selection
    # premium E[best m of n+1] - E[best m of n] over the model's own bird distribution.
    # If you want that number back, this line is the only thing overriding it.
    #
    # The R4 entry must never be 0: that floor is the option value of a tuck outlet, and
    # it is what lets tuck engines arbitrage a dead card into a 1.00 VP tuck. 0.50 clears
    # it comfortably.
    "card":        [2.00, 1.50, 1.00, 0.50],
    # NOTE: there is no separate gain-side price any more. Gain == pay, for every
    # resource, by rule -- see the block below the table.
    #
    # RISES. "Draw 2 bonus, keep 1" is E[max of N draws scored on your FINAL board].
    # Early you can steer your board but mis-pick; late you cannot steer at all but you
    # pick the max of N realized values on a board you can see. Realized-max wins, so the
    # power gets BETTER in absolute terms every round -- the one counterintuitive entry
    # in this table.
    #
    # Grounded in bonus.json rather than assumed: the designer's own `VP Average` over the
    # 23 scoreable core bonus cards is 1.28 VP (median 1.00). Keeping the better of two
    # for your own board is worth roughly 1.6-2.0x that, i.e. ~2.1-2.6 VP. An earlier
    # draft used 3.20-3.80, ~40% high, which put 8 of the round-4 top ten into a single
    # template and drowned out everything else.
    "bonusDraw":   [2.10, 2.30, 2.50, 2.70],
}

# ---------------------------------------------------------------- gain == pay
# ONE PRICE PER RESOURCE PER ROUND. A food is worth the same whether a bird is handing it
# to you or you are handing it over to play a bird; likewise a card. `foodGain`/`cardGain`
# survive only as names the scorer already reads -- they are aliases, not a second table.
#
# This is Ethan's standing rule (2026-08-25) and it is a REASONING constraint, not a fit:
# a resource should have one number you can hold in your head, so a breakdown line can be
# read without asking which side of the trade it is on. Do not reintroduce a split.
#
# What that gives up, for the record. The old GAIN_SPLIT = 0.80 existed because crediting
# a power's OUTPUT at full acquisition cost double counts: it pays the bird for the row
# actions its production made unnecessary, and the off-row Tempo term then bills for those
# same actions again. That double count is now back in the model, deliberately. Anything
# shaped like an off-row engine -- the egg-trade family especially -- reads high because
# of it. The sweep that set 0.80 (round-1 ranks: Common Raven / Chihuahuan / Gull /
# Killdeer) is kept here so the trade is not lost:
#     0.50 -> 40 / 56 / 72 / 96      0.80 -> 1 / 2 / 5 / 10
#     0.60 -> 28 / 46 / 65 / 85      0.90 -> 1 / 2 / 5 /  6
#     0.70 ->  9 / 33 /  7 / 25      1.00 -> 1 / 2 / 4 /  6   (= where we are now)
RESOURCES["foodGain"] = list(RESOURCES["food"])
RESOURCES["cardGain"] = list(RESOURCES["card"])


# ---------------------------------------------------------------- quarter points
# Every VP-denominated PRICE snaps to 0.25. These are the numbers on the panel -- the ones
# you actually reason with ("an egg is a point, a turn is two") -- and holding them on the
# grid is what makes a breakdown line readable. Nothing DERIVED from them is snapped any
# more (see the resolution note at the top of ev_score.js), so a total lands wherever the
# multiplication lands. The derivations above are kept at full precision on purpose: they
# record what was computed, and this records what is used, so the gap between the two stays
# visible instead of being silently rewritten.
#
#     food       2.00 1.50 1.00 0.50  ->  2.00 1.50 1.00 0.50   (hand-set, already exact)
#     card       2.00 1.50 1.00 0.50  ->  2.00 1.50 1.00 0.50   (hand-set, already exact)
#     a turn     2.00 2.50 3.00 3.50  ->  2.00 2.50 3.00 3.50   (hand-set, already exact)
#     bonusDraw  2.10 2.30 2.50 2.70  ->  2.00 2.25 2.50 2.75
#
# Food, card and the turn now pass through untouched -- all three are hand-set on the
# quarter grid. The only entry the snapping still moves is bonusDraw.
STEP = 0.25


def quarters(xs):
    return [round(round(x / STEP) * STEP, 2) for x in xs]


for _k in ("food", "card", "action", "bonusDraw", "egg", "cachedFood", "tuckedCard"):
    RESOURCES[_k] = quarters(RESOURCES[_k])

# Re-alias AFTER the snapping pass, so the gain names track the snapped pay prices rather
# than a pre-snap copy of them. With gain == pay this is a straight rebind; it is kept
# explicit because forgetting it is exactly how the two tables drifted apart before.
RESOURCES["foodGain"] = list(RESOURCES["food"])
RESOURCES["cardGain"] = list(RESOURCES["card"])

# ---------------------------------------------------------------- turn structure
TURNS = [8, 7, 6, 5]                      # 26 total
N_PLAY = [2.6, 2.4, 1.9, 1.1]             # turns spent playing birds; ~8 birds a game

# U[habitat][r] -- expected times you take that habitat action in round r. Habitat turns
# are TURNS - N_PLAY, split shifting from buying fuel early to harvesting eggs late.
# Every entry is <= 5, so the 5-slots-per-row cap never binds for an average player.
U = {
    "forest":    [2.4, 1.8, 1.4, 1.0],    # game total 6.6 -- decays 6.6x
    "grassland": [1.1, 1.4, 1.6, 2.1],    # game total 6.2 -- decays only 3.0x
    "wetland":   [1.9, 1.4, 1.1, 0.8],    # game total 5.2 -- decays 6.5x
}
HABITATS = ["forest", "grassland", "wetland"]

# Egg cost to play, by round. Cost is charged by the HABITAT COLUMN (permanent -- bird
# cards never leave the mat), not by the play-a-bird action row (which resets each
# round). Columns 2-3 cost 1 egg, columns 4-5 cost 2, so the leftmost open column
# marches right as the game goes on.
#
# DERIVED, not assumed. The plan carried a hand-picked 0/1/1/2, but that over-charges
# late plays badly: at the start of round 4 you have N_BIRDS[2] = 6.2 birds spread over
# three habitats, so ~2.1 per habitat, putting the leftmost open column at ~3.1 -- a
# ~1.07 egg cost, not 2. Charging 2 there made a 7 VP bird score negative in round 4,
# which is plainly wrong: 7 VP for one turn beats any lay-eggs action in the game.
# Interpolating the 0,1,1,2,2 column steps over the expected column gives:
#     R1 col 1.00 -> 0.00     R3 col 2.40 -> 1.00
#     R2 col 1.67 -> 0.67     R4 col 3.07 -> 1.07
# then shaded down slightly because you get to pick your emptiest habitat.
EGG_COST = [0.0, 0.55, 0.95, 1.05]

# ---------------------------------------------------------------- probabilities
# Birdfeeder: 5 dice, faces = invertebrate, seed, fish, rodent, fruit, and one
# seed-or-invertebrate face. So p(seed-capable) = p(invert-capable) = 2/6; the other
# three are 1/6 each.
DIE_P = {"seed": 2/6, "invertebrate": 2/6, "fish": 1/6, "rodent": 1/6, "fruit": 1/6}
FEEDER_DICE_MEAN = 3.28

# BEST CASE, 1.00 across the board (2026-08-26, Ethan's instruction). A bird is scored
# assuming the food its power names IS showing when the power fires -- you refill the
# feeder, you sequence your food action, you play the bird on the turn the die is there.
#
# This used to be P(the named food is present), in two columns because brown powers resolve
# AFTER the action benefit and so a forest power reads a feeder you just drained:
#     forest  seed/invert 0.70, fish/rodent/fruit 0.42
#     other   seed/invert 0.72, fish/rodent/fruit 0.45
# It was the largest surviving probability in the model and it taxed the narrow foods
# hardest -- a rodent power kept 42% of its face value on a coin the player has real
# influence over. Kept as a full table rather than deleted so the shape is one edit away
# from being restored, and so the per-habitat asymmetry is on record.
AVAIL_FEEDER = {
    "forest": {"seed": 1.00, "invertebrate": 1.00, "fish": 1.00, "rodent": 1.00, "fruit": 1.00},
    "other":  {"seed": 1.00, "invertebrate": 1.00, "fish": 1.00, "rodent": 1.00, "fruit": 1.00},
}

# RETIRED. "Roll all dice not in the birdfeeder" is now computed per habitat AND per round
# in predator.py, from the tray-occupancy model stated there. The hand-typed grid this
# replaces claimed the forest was nearly twice as good for a 1/6 target (0.47 vs 0.25) on
# the reasoning that your own food action had just pushed ~2 dice out. Derived, the forest
# edge disappears -- emptying the tray REFILLS it, which puts every die back inside and
# leaves the predator nothing to roll, and that cancels the drain almost exactly. Kept as
# a name so saved parameter sets still load; `node sensitivity.js` should show it inert.
P_PRED = {
    "forest": {"rodent": 0.0, "fish": 0.0, "fruit": 0.0, "seed": 0.0, "invertebrate": 0.0},
    "other":  {"rodent": 0.0, "fish": 0.0, "fruit": 0.0, "seed": 0.0, "invertebrate": 0.0},
}

# RETIRED -- food-type flexibility is no longer modelled on either side of the ledger.
# FOOD_USABILITY discounted a gained food by how well its TYPE fits what you want to play
# (wild 1.05, seed/invertebrate 0.98, fish 0.92, fruit 0.88, rodent 0.85) and
# CHOICE_USABILITY = 1.039 paid a premium for an "X or Y" menu. Both were +-15% around
# 1.00 -- smaller than one round of price decay -- and they reordered almost nothing while
# making every food figure in the score popover unreconcilable against the card: "gain 2
# [wild]" priced two food at 2.10, and the stray 0.10 could only surface as an unexplained
# constant at the end of the line. derive_prices.py still computes the choice premium and
# prints it, so the number is a command away if it is ever wanted back.
#
# What is NOT retired is AVAIL_FEEDER above -- P(the type is showing in the feeder) is a
# much bigger effect (0.42 for a rodent against 0.70 for a seed) and is about whether the
# food arrives at all, not how nice it is once it has.

# Feasibility gates, indexed by round. ALL 1.00 (2026-08-26, Ethan's instruction).
#
# A bird whose power needs a resource spent or a slot open is scored assuming it HAS it.
# The prerequisite is something the player arranges -- you hold the egg back, you keep a
# card in hand, you play the bird into an open column -- so discounting the power for the
# chance you failed to arrange it scores the pilot, not the card. Killdeer is the case
# this was decided on: "discard 1 egg, draw 2 cards" was keeping 45% of its value in
# round 1 purely on P(you have a spare egg).
#
# The retired values, for the record -- these were the pre-1.00 figures by round:
#     hand       0.90 0.88 0.84 0.78    a spare card in hand to tuck
#     spareEgg   0.45 0.70 0.85 0.90    a spare egg on a bird to discard
#     spareFood  0.75 0.80 0.78 0.72    a spare food in supply to discard
#     rightmost  0.45 0.55 0.68 0.88    this bird is still rightmost
#     openColumn 0.98 0.92 0.78 0.55    an open column in the target habitat
#
# `rightmost` is the one that is not strictly a "do you have it" question -- it gates the
# eight T04 birds ("if this bird is to the right of all other birds in its habitat, move
# it") and it is self-limiting at the table, since playing another bird in that row ends
# it. Maxed anyway, deliberately, on the same best-case rule.
#
# `openColumn` no longer reaches a scored term at all -- it survives only as the modal's
# `playability` readout -- so its move to 1.00 changes display, not ranking.
GATES = {
    "hand":      [1.00, 1.00, 1.00, 1.00],
    "spareEgg":  [1.00, 1.00, 1.00, 1.00],
    "spareFood": [1.00, 1.00, 1.00, 1.00],
    "rightmost": [1.00, 1.00, 1.00, 1.00],
    "openColumn":[1.00, 1.00, 1.00, 1.00],
}

# SUBSUMED by GATES = 1.00 above, and held at 1.00 so `evGate` returns the same number on
# both branches.
#
# This table existed because a brown power resolves AFTER the action benefit, so a bird
# sitting in the row that PRODUCES the resource its power wants to spend is handed that
# resource on the very same turn: a "discard 1 egg" power in the grassland fires right
# after you laid 2-4 eggs and essentially never misses. Using the habitat-blind gates for
# those birds understated the whole egg-conversion archetype -- the four cards the tier
# list puts in S -- by more than half.
#
# That correction is now unnecessary rather than wrong: under the best-case rule every
# bird gets what the in-row birds used to get. The distinction it drew is real and would
# have to come back with the gates if they ever do, so the retired values are on record:
#     spareEgg   0.95 0.96 0.97 0.97   (grassland)
#     spareFood  0.90 0.92 0.90 0.88   (forest)
#     hand       0.95 0.94 0.92 0.88   (wetland)
GATE_ROW = {"spareEgg": "grassland", "spareFood": "forest", "hand": "wetland"}
GATES_IN_ROW = {
    "spareEgg":  [1.00, 1.00, 1.00, 1.00],
    "spareFood": [1.00, 1.00, 1.00, 1.00],
    "hand":      [1.00, 1.00, 1.00, 1.00],
}

# ---------------------------------------------------------------- row consolidation
# Forest and wetland exist to FEED the engine; grassland is the engine's output. So a
# bird that supplies food or cards from a habitat that is not that resource's own row
# lets you retire a whole means-row and pour those turns into the output row.
#
# This is the single biggest thing a per-resource model misses. Killdeer sitting in the
# grassland turns the lay-eggs action into "eggs AND cards", so the wetland row can be
# abandoned outright: you spend the whole game on two rows instead of three. Two effects
# compound -- the freed turns move to a more valuable row, and concentrating your cubes
# into fewer rows drives them into deeper, higher-yield columns.
#
# Food/card requirement over the remaining rounds (2.1 food and ~1.25 cards per bird,
# against the birds you have left to play). A bird covering this much of a row's job can
# retire that row completely.
# Each row exists to supply one resource. A bird handing you a resource from a row that
# does not normally produce it lets you stop serving that row -- the single mechanic behind
# every "gives eggs in the forest" / "gives food in the grassland" card in the set.
NATIVE_ROW = {"food": "forest", "egg": "grassland", "card": "wetland"}

# The satiable requirement for each resource over the remaining rounds. Food and cards are
# needed to play the ~8 birds you will ever play. EGGS are different: as POINTS they are
# never satiable, so that use can never free a turn -- but as column-fee CURRENCY the need
# is finite and front-loaded, and that is the use that buys tempo.
OFF_ROW_NEED = {
    "food": [16.8, 11.3, 6.3, 2.3],     # 2.1 per bird
    "card": [10.0, 6.8, 3.8, 1.4],      # ~1.25 per bird
    "egg":  [4.28, 4.28, 2.96, 1.16],   # column fees only, NOT points
}
FOOD_NEED = OFF_ROW_NEED["food"]        # kept for the panel's readouts
CARD_NEED = OFF_ROW_NEED["card"]

# ZERO for every resource (2026-08-26, Ethan's instruction). Tempo is scoring the ACTION
# CUBES A BIRD SAVES, not the resources it generates -- those are already paid for, in
# full, on the gain side. So the term may only fire when the bird hands you a resource
# that is NOT normally accessible from the row it sits in.
#
# On-row production saves no cube by construction. A forest bird that makes food gives you
# that food on the forest turn you were taking anyway; the turn is spent either way, and
# the extra food is worth exactly the extra food. Crediting tempo on top bills a saved
# action that was never saved.
#
# This reverses the 1.00 that food and card carried between 2026-08-21 and 2026-08-26. The
# argument for it was that thinning a row is thinning a row wherever the bird sits -- true
# of the RESOURCE, but the resource is not what this term prices. Under it, a dense forest
# food engine collected off-row Tempo for retiring the forest while living in it, which is
# the double count the whole three-block split exists to prevent.
#
# Egg was already near zero (0.20) for the same reason stated one resource at a time: an
# egg laid in the grassland arrives on the very action it was meant to save, while one laid
# from the forest or wetland arrives free. That reasoning was always the general case; it
# is now applied to all three rather than to eggs alone.
#
# Kept as a per-resource dict rather than deleted so the UI's slider panel and any saved
# parameter sets keep loading, and so the decision stays one number per resource away from
# being revisited.
OFF_ROW_SAME_ROW_WEIGHT = {"food": 0.00, "card": 0.00, "egg": 0.00}

# Off-row credit is a TIMING claim: the resource is there on a turn you were spending
# anyway, so the acquisition turn never enters the sequence. That argument needs the supply
# to be under your control. A brown power fires when you take the row action -- you choose
# when. A pink power fires when an OPPONENT does something, so you cannot plan a column
# payment around it, and a white power fires once and is done.
#
# Without this, three pink egg-layers the consensus rates C (American Avocet, Barrow's
# Goldeneye, Yellow-Billed Cuckoo) outranked two it rates S.
OFF_ROW_RELIABILITY = {"brown": 1.0, "pink": 0.45, "white": 0.7, "none": 0.0}

# Retiring a row pays off through ONE channel now: reallocation, linear in the fraction
# of the row you cover. Every turn you no longer spend on the forest is a turn back in your
# hand, and it is credited at the price of a turn outright -- no netting against what the
# forest was producing, no superlinear depth kicker.
#
# Both of those corrections existed to defuse a double count that is gone. Food used to be
# credited at ACQUISITION cost on the way in, which silently paid the bird for the row
# actions its production made unnecessary; the residual subtraction then clawed most of
# that back, and the depth term added a fraction of it forward again. A discounted gain
# side used to remove that overlap at the source. It no longer does -- gain == pay now --
# so the overlap is live again and off-row Tempo is billing actions the engine line has
# already been paid for. See the "gain == pay" note at the top of this file.
#
# See RESOURCES["foodGain"] and the design note in
# docs/superpowers/specs/2026-08-22-ev-action-frame-design.md.
#
# RETIRED. Kept exported at zero so the UI's slider panel and any saved parameter sets
# keep loading; delete once those have been migrated.
ROW_DEPTH_GAIN = [0.0, 0.0, 0.0, 0.0]

# A freed turn is credited at RESOURCES["action"] -- the price of a turn, the same number
# the bird is charged for the turn it costs to play (2026-08-25, Ethan's instruction). One
# number for a turn on both sides of the ledger, the same reasoning rule as gain == pay for
# the resources: what tempo hands back is a turn, so it is worth what a turn is worth.
#
# This replaces `eggsPerActionBase(r) x eggVP(r)` (2.00 / 2.05 / 2.10 / 2.30), which priced a
# freed turn strictly as the eggs a BASE lay-eggs action lays. That was deliberately below
# the turn price: actionVP folds in a grassland brown-engine contribution, and crediting it
# here pays a little for engine output the engine term already counted. Ethan's call, taken
# knowingly -- the same trade as GAIN_SPLIT. It matters most late, where the two diverge by
# 1.20 VP a turn (2.30 vs 3.50).
#
# EGGS_PER_ACTION_BASE is still the base egg yield of one lay-eggs action, and it is still
# used to convert an egg COLUMN FEE into the number of grassland turns that fee costs you.
# Row depth stays near-flat across rounds because action cubes reset each round, so you
# rarely get past the second column.
EGGS_PER_ACTION_BASE = [2.00, 2.05, 2.10, 2.30]

# Per-action yield of the two means-rows, used to net out what a freed turn was doing
# before. These are the same figures the panel's row-parity readout prints.
FOOD_PER_ACTION = [1.1, 1.6, 2.0, 2.3]
CARD_PER_ACTION = [1.1, 1.5, 1.7, 1.9]

# Slots on one action row, so a row cannot absorb an unlimited number of freed turns.
ROW_SLOTS = 5

# RETIRED by the action-frame refactor, along with the feedback loop it fed.
#
# It used to split a retired row's freed turns between the two survivors, so that a brown
# bird in either could be credited with the EXTRA ACTIVATIONS those turns bought it. The
# engine term no longer takes that feedback: it is exactly `activations x EV per
# activation` at the bird's base firing count, and a freed turn is paid for once, in the
# off-row term, at the value of the lay-eggs action it becomes.
#
# Kept exported so the UI's slider panel and any saved parameter sets keep loading; the
# scorer no longer reads it. `node sensitivity.js` lists it as inert, which is the check.
FREED_TO_GRASSLAND = 0.55

# User-facing multiplier on the whole consolidation term, exposed as a slider. This is
# the model's newest and least-settled mechanic, so it gets its own dial.
ROW_CONSOL_SCALE = 1.0
EGG_FRICTION_THIS = 0.92    # late placement friction, egg onto this bird
EGG_FRICTION_ANY  = 0.95    # onto any bird

# Eggs do not stay put. Playing a bird costs eggs from the play-a-bird column, and several
# powers eat eggs outright, so slots keep reopening -- and a bird whose power is "lay 1 egg
# on this bird" refills them for nothing. Treating the egg limit as fill-once made every
# self-layer go inert the moment it topped up, which is not how the game behaves.
#
# Derived from the model's own numbers: playing N_PLAY birds at EGG_COST per round costs
# 4.28 eggs in column fees over a game, and from round 3 onward 2.96. Those eggs come off
# your board, and a free-refilling bird is strictly the best donor, so it supplies most of
# them -- call it 60%. Extra effective capacity by the round the bird is played:
EGG_RECYCLE = [2.4, 2.4, 1.6, 0.6]

# ---------------------------------------------------------------- egg-fee tempo
# Column fees you must pay to keep playing birds, per round: N_PLAY x EGG_COST. Unlike
# eggs-as-points this need is SATIABLE and front-loaded, which is what makes it a tempo
# question rather than a scoring one.
EGG_FEE_PER_ROUND = [0.00, 1.32, 1.80, 1.16]        # 4.28 eggs over a game

# Superseded: the egg-fee tempo term is now the "egg" row of OFF_ROW_NEED, scored by the
# same code as food and cards. Its magnitude is no longer a free parameter -- it falls out
# of a fee-egg having zero residual value, because it was always going to be spent.

# Board-state series by round.
N_BIRDS = [2.0, 4.2, 6.2, 7.9]            # birds on your mat
NEST_SHARE = {"bowl": 0.25, "cavity": 0.24, "ground": 0.19, "platform": 0.13, "star": 0.19}

# RETIRED. Spare capacity used to be priced as "P(capacity is the binding constraint) x
# 1.00 VP per slot above two", which rose across rounds and was almost impossible to read
# off the card. Replaced by EGG_FILL below, which says the same thing in the form you can
# actually check: a slot is worth whatever chance there is of an egg sitting in it at
# scoring, and an egg is a point. Kept as a name so saved parameter sets still load.
GAMMA_CAP = [0.0, 0.0, 0.0, 0.0]

# Expected VP per EMPTY egg slot on a bird -- i.e. P(that slot holds an egg at scoring),
# since an egg is worth exactly 1 VP. Capacity is now `slots x EGG_FILL[r]`, which reads
# straight off the card: a 4-egg bird played in round 1 is 4 x 0.50 = 2.00.
#
# DERIVED, not chosen. At the end of the game a player has ~8.98 eggs on ~7.9 birds whose
# mean egg limit is 2.86, so ~22.6 slots hold ~9 eggs: 0.397 eggs per slot. A bird joining
# later is present for less of the laying, scaled by the grassland actions still ahead of
# it (1.00 / 0.82 / 0.60 / 0.34), giving 0.397 / 0.327 / 0.237 / 0.135.
#
# Snapped to quarters, which lands round 1 on exactly 0.50 and FLATTENS rounds 2-4 onto
# 0.25. Round 4 nearly doubles, 0.135 -> 0.25, so high-capacity birds are worth slightly
# more late than the derivation says, and that remains the largest single distortion in the
# model. It is now a CHOICE rather than a constraint: derived VP figures are no longer
# snapped anywhere, so the continuous rate would come out fine arithmetically. This stays on
# the grid because it is a component -- the breakdown prints it, as "4 eggs x 0.50 per egg",
# and a rate you can read off the card is worth more than a third decimal. Restoring
# [0.397, 0.327, 0.237, 0.135] is a one-line change if that trade ever stops being worth it.
EGG_FILL = [0.50, 0.25, 0.25, 0.25]

# Opponents' gains are weighted -0.5 each in 3p, times 0.70 for their lower conversion
# efficiency (they did not choose the timing). Set to 0 for pure-absolute scoring.
RHO_OPPONENT = 0.35
N_OPPONENTS = 2

# RETIRED with FOOD_USABILITY. This dialled in `foodEff` from food_cost.py (now in
# attic/), which priced a pip by how hard its TYPE is to pull off the feeder and
# surcharged repeats of one type. It was normalized over the 180 birds, which is what
# made it expendable: it only ever moved cost BETWEEN birds and never the level, and it
# cost the popover its one line you could check straight off the card. A bird's food cost
# is now the number of pips printed on it.

# DERIVED (derive_prices.py). A tray draw is the best of the 3 face-up cards plus a blind
# deck card, and its edge over a blind draw runs through the same selection integral as the
# card price itself. Comes out at roughly 2x rather than the flat 1.20 guessed here before.
# Only a handful of birds draw specifically from the tray, so this is close to inert --
# every value from 1.0 to 2.14 moves round-1 agreement by less than 0.001. Shipped derived
# because it costs nothing to be right.
DRAW_TRAY_PREMIUM = [2.138, 1.868, 2.011, 2.537]
DRAW_FILTER_VALUE = 0.25   # "draw N, discard N" buys a filter, not cards
MOVE_BIRD_VALUE   = 0.15   # the 8 "move it" birds are filler, and should score as such
TRADE_WILD_VALUE  = 0.12   # converting one food type to another

# repeat-a-brown-power: value of the best brown you own in that habitat, times the
# probability you own another one there. Rises per activation, total still falls.
REPEAT_BROWN_BEST = [0.70, 0.90, 1.00, 1.10]
REPEAT_BROWN_P    = [0.35, 0.65, 0.80, 0.85]
REPEAT_PRED_BEST  = [0.40, 0.55, 0.65, 0.70]
REPEAT_PRED_P     = [0.20, 0.35, 0.45, 0.50]

CATCHUP_P = [0.45, 0.40, 0.38, 0.35]   # P(you are the one with the fewest)

# play_extra_bird is a TURN substitute, not a free bird -- the bird still has to be paid
# for. Value = typical bird's face + engine, minus its food, minus the extra egg cost.
PLAY_EXTRA = {
    "face":     4.2,
    "engine":   [2.6, 1.9, 1.2, 0.6],
    "foodCost": 2.1,
    "eggCost":  [0.9, 0.9, 0.8, 0.4],
    "feas":     [0.60, 0.65, 0.58, 0.42],
}


# ---------------------------------------------------------------- pink triggers
# Once between each of YOUR turns, so windows per round = your turns that round, each
# window containing N_OPPONENTS opponent turns.
# T(r) = turns(r) * [1 - (1 - p_turn)^2] * delta
PINK_DELTA = 0.80
PINK = {
    "food":        [3.27, 2.51, 1.97, 1.44],
    "eggs":        [1.64, 2.02, 2.22, 2.66],   # the ONLY class that rises
    "cards":       [2.67, 2.02, 1.60, 1.18],
    "play_any":    [3.48, 3.18, 2.56, 1.57],
    "play_hab":    [1.56, 1.43, 1.14, 0.67],
    "pred":        [0.63, 0.96, 1.08, 0.97],
    "tuck":        [0.75, 1.06, 1.17, 1.04],
    # "opponent takes gain food AND gains a rodent" -- the food class, gated on rodents
    "food_rodent": [1.18, 0.90, 0.71, 0.52],
}

# Fixed VP thresholds for the S-F buckets. Shared across all four rounds on purpose, so
# tier counts shift by round -- that is what makes the round selector meaningful.
#
# The cuts are set so round 1 reproduces the imported list's own tier SIZES
# (4 / 31 / 39 / 26 / 42 / 38) as closely as clean numbers allow -- sizes only, not
# membership, so this rescales the axis without fitting the ranking to the reference.
#
# RESCALED twice in quick succession, both times because a term came OUT of the model and
# the whole distribution dropped under the old cuts:
#   9.5 / 6.5 / 4.5 / 2.0  ->  10.0 / 6.0 / 3.5 / 1.5   bonus cards + end-of-round goals
#   15.0 / 10.0 / 6.0 / 3.5 / 1.5 -> the line below     food-type flexibility
# The second pass moved the top of the distribution as well as the middle, which the first
# did not: food usability was a multiplier on gained food, so it compounded through the
# off-row consolidation term rather than sitting flat on every bird, and the birds it hit
# hardest were the ones consolidating a whole row on cheap food.
#
# Round-1 counts land at 3 / 36 / 35 / 27 / 45 / 34 against the imported list's own sizes
# of 4 / 31 / 39 / 26 / 42 / 38, and still empty out by round 4
# (0 / 0 / 1 / 10 / 57 / 112), which is the round selector doing its job. S cannot be 4 at
# any cut: the 4th and 5th birds tie at 14.45, so the honest choice is 3.
TIER_THRESHOLDS = [("S", 14.5), ("A", 9.5), ("B", 5.5), ("C", 3.75), ("D", 1.5), ("F", -99)]
