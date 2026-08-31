"""Hand-authored mapping: normalized power template -> effect-atom spec.

There are exactly 65 distinct templates across the 180 core birds. Each entry returns a
list of atoms; pink birds additionally carry a trigger class (see TRIGGERS).

The atoms are pure DATA -- the VP arithmetic lives in JavaScript so the resource-value
sliders can re-score all 180 birds live. Nothing in this file may reference a resource
value.

A bird whose template is absent from TEMPLATES raises in compile_specs. A silent zero
would read as "this bird's power is worthless", which is invisible and the most dangerous
failure mode in the model.

`nums` is the list of integers appearing in the bird's power text, in order.
T numbers refer to the frequency-ordered dump in templates_dump.txt.
"""

# ---------------------------------------------------------------- atom constructors

def gain(n, food, src):           return {"a": "gain_food", "n": n, "food": food, "src": src}
def cache(n, food, src="supply"): return {"a": "cache", "n": n, "food": food, "src": src}
def gain_or_cache(n, food):       return {"a": "gain_or_cache", "n": n, "food": food, "src": "feeder"}
def draw(n, src="deck"):          return {"a": "draw", "n": n, "src": src}
def draw_filter(n, discard):      return {"a": "draw_filter", "n": n, "discard": discard}
def tuck_hand(n, rider=None):     return {"a": "tuck_hand", "n": n, "rider": rider}
def tuck_deck(n, wing):           return {"a": "tuck_deck", "n": n, "wing": wing}
def lay(n, tgt):                  return {"a": "lay_egg", "n": n, "tgt": tgt}
def lay_each_nest(n, nest):       return {"a": "lay_each_nest", "n": n, "nest": nest}
def all_lay_nest(n, nest, extra): return {"a": "all_lay_nest", "n": n, "nest": nest, "extra": extra}
def pred_dice(food, payout):      return {"a": "pred_dice", "food": food, "payout": payout}
def draw_bonus(nd, nk):           return {"a": "draw_bonus", "nDraw": nd, "nKeep": nk}
def play_extra(hab):              return {"a": "play_extra", "hab": hab}
def all_players(n, cur, food=None): return {"a": "all_players", "n": n, "cur": cur, "food": food}
def gain_die(n):                  return {"a": "gain_die", "n": n}
def gain_all_feeder(food):        return {"a": "gain_all_feeder", "food": food}
def trade_egg_food(ne, nf, food): return {"a": "trade_egg_food", "nEgg": ne, "nFood": nf, "food": food}
def trade_egg_card(ne, nc):       return {"a": "trade_egg_card", "nEgg": ne, "nCard": nc}
def discard_food_tuck(food, nf, nc): return {"a": "discard_food_tuck", "food": food, "nFood": nf, "nCard": nc}
def catchup(n, kind, hab):        return {"a": "catchup", "n": n, "kind": kind, "hab": hab}

MOVE_BIRD    = {"a": "move_bird"}
REPEAT_BROWN = {"a": "repeat_brown"}
REPEAT_PRED  = {"a": "repeat_pred"}
TRADE_WILD   = {"a": "trade_wild", "n": 1}
EACH_DIE     = {"a": "each_player_die", "n": 1}
DRAFT        = {"a": "draft", "n": 1}

# The odd curly quotes in the source data are folded to plain apostrophes by
# fetch_data.norm_power, so the keys below use "'lay eggs'" and "'gain food'".
LAY_EGGS_TRIG = "When another player takes the 'lay eggs' action, "
GAIN_FOOD_TRIG = "When another player takes the 'gain food' action, "

TEMPLATES = {

# ---- T01  n=15  white -------------------------------------------------------------
# Value RISES across rounds: late you cannot steer your board toward the card, but you
# pick the max of N realized values on a board you can actually see.
"Draw N new bonus cards and keep N.":
    lambda b, nums: [draw_bonus(nums[0], nums[1])],

# ---- T02  n=10  brown -------------------------------------------------------------
# Threshold varies (50/75/100cm). The deck IS the core set, so P(success) is measured
# from the 180 wingspans rather than assumed. Round-flat: a tucked card is terminal VP.
"Look at a [card] from the deck. If less than Ncm, tuck it behind this bird. If not, discard it.":
    lambda b, nums: [tuck_deck(1, nums[0])],

# ---- T03  n=9  brown --------------------------------------------------------------
# The premium engine template. The card spent and the card drawn cancel exactly, so the
# per-activation value collapses to 1.00 x handAvail(r) -- round-independent.
"Tuck N [card] from your hand behind this bird. If you do, draw N [card].":
    lambda b, nums: [tuck_hand(nums[0], draw(nums[1]))],

# ---- T04  n=8  brown --------------------------------------------------------------
# Filler. Its only real value is vacating a column and repositioning.
"If this bird is to the right of all other birds in its habitat, move it to another habitat.":
    lambda b, nums: [MOVE_BIRD],

# ---- T05  n=8  brown --------------------------------------------------------------
# BOTH numbers matter. Three of these draw 1 and discard 1 -- genuinely net-zero, so you
# are buying a filter, not cards. The other five draw 2 and discard 1: that is a real
# extra card every activation on top of the filter. Collapsing them all to the draw count
# and dropping the discard count cost those five a card each and, because the atom logged
# no card units, cost them every scrap of cross-row credit too.
"Draw N [card]. If you do, discard N [card] from your hand at the end of your turn.":
    lambda b, nums: [draw_filter(nums[0], nums[1])],

# ---- T06  n=7  brown --------------------------------------------------------------
"Roll all dice not in birdfeeder. If any are [rodent], cache N [rodent] from the supply on this bird.":
    lambda b, nums: [pred_dice("rodent", "cache")],

# ---- T07  n=6  brown --------------------------------------------------------------
# "You may cache it" is a CHOICE, giving a hard 1.00 VP floor once food value drops.
"Gain N [seed] from the birdfeeder, if available. You may cache it on this bird.":
    lambda b, nums: [gain_or_cache(nums[0], "seed")],

# ---- T08  n=6  none ---------------------------------------------------------------
# No power. These six are the model's calibration zero point.
"":
    lambda b, nums: [],

# ---- T09  n=6  brown --------------------------------------------------------------
"Roll all dice not in birdfeeder. If any are [fish], cache N [fish] from the supply on this bird.":
    lambda b, nums: [pred_dice("fish", "cache")],

# ---- T10  n=6  brown --------------------------------------------------------------
# RISES ~3x per activation: the hand card it consumes is nearly worthless by R4 while
# the egg stays worth exactly 1.00.
"Tuck N [card] from your hand behind this bird. If you do, you may also lay N [egg] on this bird.":
    lambda b, nums: [tuck_hand(nums[0], lay(nums[1], "this"))],

# ---- T11  n=5  brown --------------------------------------------------------------
# An R1-only accelerator; structurally dead by R4 once food is worth less than an egg.
"Discard N [egg] from any of your other birds to gain N [wild] from the supply.":
    lambda b, nums: [trade_egg_food(nums[0], nums[1], "wild")],

# ---- T12  n=5  brown --------------------------------------------------------------
"All players draw N [card] from the deck.":
    lambda b, nums: [all_players(nums[0], "card")],

# ---- T13  n=5  brown --------------------------------------------------------------
# Round-flat. Cached food is terminal VP.
"Cache N [seed] from the supply on this bird.":
    lambda b, nums: [cache(nums[0], "seed")],

# ---- T14  n=4  brown --------------------------------------------------------------
# Uncapped, so unlike T15 it decays with the activation count.
"Lay N [egg] on any bird.":
    lambda b, nums: [lay(nums[0], "any")],

# ---- T15  n=4  brown --------------------------------------------------------------
# Capped cumulatively at this bird's egg limit. For limit 2 that saturates so early the
# value is identical in all four rounds.
"Lay N [egg] on this bird.":
    lambda b, nums: [lay(nums[0], "this")],

# ---- T16  n=4  white --------------------------------------------------------------
"Play an additional bird in your [forest]. Pay its normal cost.":
    lambda b, nums: [play_extra("forest")],

# ---- T17  n=3  pink ---------------------------------------------------------------
"When another player's [predator] succeeds, gain N [die] from the birdfeeder.":
    lambda b, nums: [gain_die(nums[0])],

# ---- T18  n=3  brown --------------------------------------------------------------
"Discard N [seed] to tuck N [card] from the deck behind this bird.":
    lambda b, nums: [discard_food_tuck("seed", nums[0], nums[1])],

# ---- T19  n=3  white --------------------------------------------------------------
"Draw N [card].":
    lambda b, nums: [draw(nums[0])],

# ---- T20  n=3  brown --------------------------------------------------------------
"Gain N [invertebrate] from the supply.":
    lambda b, nums: [gain(nums[0], "invertebrate", "supply")],

# ---- T21  n=3  pink ---------------------------------------------------------------
# Targets ANY bowl-nest bird. Both cowbirds here have egg limit 0, so there is no
# self-cap -- the eggs go on other birds. Trigger class "eggs" is the only one that
# RISES across rounds.
LAY_EGGS_TRIG + "lay N [egg] on a bird with a [bowl] nest.":
    lambda b, nums: [lay(nums[0], "nest:bowl")],

# ---- T22  n=3  white --------------------------------------------------------------
"Play an additional bird in your [grassland]. Pay its normal cost.":
    lambda b, nums: [play_extra("grassland")],

# ---- T23  n=2  brown --------------------------------------------------------------
"Player(s) with the fewest birds in their [wetland] draw N [card].":
    lambda b, nums: [catchup(nums[0], "card", "wetland")],

# ---- T24  n=2  white --------------------------------------------------------------
"Gain N [seed] from the supply.":
    lambda b, nums: [gain(nums[0], "seed", "supply")],

# ---- T25  n=2  brown --------------------------------------------------------------
"Discard N [fish] to tuck N [card] from the deck behind this bird.":
    lambda b, nums: [discard_food_tuck("fish", nums[0], nums[1])],

# ---- T26  n=2  brown --------------------------------------------------------------
"Each player gains N [die] from the birdfeeder, starting with the player of your choice.":
    lambda b, nums: [EACH_DIE],

# ---- T27  n=2  brown --------------------------------------------------------------
"All players gain N [fruit] from the supply.":
    lambda b, nums: [all_players(nums[0], "food", "fruit")],

# ---- T28  n=2  brown --------------------------------------------------------------
"Tuck N [card] from your hand behind this bird. If you do, gain N [seed] from the supply.":
    lambda b, nums: [tuck_hand(nums[0], gain(nums[1], "seed", "supply"))],

# ---- T29  n=2  brown --------------------------------------------------------------
"All players gain N [invertebrate] from the supply.":
    lambda b, nums: [all_players(nums[0], "food", "invertebrate")],

# ---- T30  n=2  brown --------------------------------------------------------------
# Killdeer and Franklin's Gull. Trades a 1.00 VP egg for cards; goes net NEGATIVE by R4.
"Discard N [egg] to draw N [card].":
    lambda b, nums: [trade_egg_card(nums[0], nums[1])],

# ---- T31  n=2  brown --------------------------------------------------------------
"Repeat a brown power on another bird in this habitat.":
    lambda b, nums: [REPEAT_BROWN],

# ---- T32  n=2  white --------------------------------------------------------------
"Play an additional bird in your [wetland]. Pay its normal cost.":
    lambda b, nums: [play_extra("wetland")],

# ---- T33  n=2  brown --------------------------------------------------------------
"Gain N [invertebrate] or [fruit] from the birdfeeder, if available.":
    lambda b, nums: [gain(nums[0], "invertebrate|fruit", "feeder")],

# ---- T34  n=1  pink ---------------------------------------------------------------
LAY_EGGS_TRIG + "lay N [egg] on another bird with a [ground] nest.":
    lambda b, nums: [lay(nums[0], "nest:ground")],

# ---- T35  n=1  white --------------------------------------------------------------
# The draft. You keep the extra card; each opponent takes one.
"Draw [card] equal to the number of players +N. Starting with you and proceeding clockwise, each player selects N of those cards and places it in their hand. You keep the extra card.":
    lambda b, nums: [DRAFT],

# ---- T36  n=1  brown --------------------------------------------------------------
"Gain N [die] from the birdfeeder.":
    lambda b, nums: [gain_die(nums[0])],

# ---- T37  n=1  white --------------------------------------------------------------
"Lay N [egg] on each of your birds with a [cavity] nest.":
    lambda b, nums: [lay_each_nest(nums[0], "cavity")],

# ---- T38  n=1  white --------------------------------------------------------------
"Gain all [fish] that are in the birdfeeder.":
    lambda b, nums: [gain_all_feeder("fish")],

# ---- T39  n=1  pink ---------------------------------------------------------------
LAY_EGGS_TRIG + "lay N [egg] on another bird with a [cavity] nest.":
    lambda b, nums: [lay(nums[0], "nest:cavity")],

# ---- T40  n=1  pink ---------------------------------------------------------------
"When another player plays a bird in their [wetland], gain N [fish] from the supply.":
    lambda b, nums: [gain(nums[0], "fish", "supply")],

# ---- T41  n=1  white --------------------------------------------------------------
"Lay N [egg] on each of your birds with a [ground] nest.":
    lambda b, nums: [lay_each_nest(nums[0], "ground")],

# ---- T42  n=1  white --------------------------------------------------------------
"Draw the N face-up [card] in the bird tray.":
    lambda b, nums: [draw(nums[0], "tray")],

# ---- T43  n=1  white --------------------------------------------------------------
"Gain N [fish] from the supply.":
    lambda b, nums: [gain(nums[0], "fish", "supply")],

# ---- T44  n=1  brown --------------------------------------------------------------
"Tuck N [card] from your hand behind this bird. If you do, gain N [fruit] from the supply.":
    lambda b, nums: [tuck_hand(nums[0], gain(nums[1], "fruit", "supply"))],

# ---- T45  n=1  pink ---------------------------------------------------------------
# Eastern Kingbird. Declining triggers AND decaying food -- falls off a cliff.
"When another player plays a bird in their [forest], gain N [invertebrate] from the supply.":
    lambda b, nums: [gain(nums[0], "invertebrate", "supply")],

# ---- T46  n=1  brown --------------------------------------------------------------
"Gain N [invertebrate] from the birdfeeder, if available.":
    lambda b, nums: [gain(nums[0], "invertebrate", "feeder")],

# ---- T47  n=1  brown --------------------------------------------------------------
"Trade N [wild] for any other type from the supply.":
    lambda b, nums: [TRADE_WILD],

# ---- T48  n=1  brown --------------------------------------------------------------
"Player(s) with the fewest birds in their [forest] gain N [die] from birdfeeder.":
    lambda b, nums: [catchup(nums[0], "die", "forest")],

# ---- T49  n=1  brown --------------------------------------------------------------
"Repeat N [predator] power in this habitat.":
    lambda b, nums: [REPEAT_PRED],

# ---- T50  n=1  pink ---------------------------------------------------------------
"When another player plays a bird in their [grassland], tuck N [card] from your hand behind this bird.":
    lambda b, nums: [tuck_hand(nums[0], None)],

# ---- T51  n=1  white --------------------------------------------------------------
"Play an additional bird in this bird's habitat. Pay its normal cost.":
    lambda b, nums: [play_extra("this")],

# ---- T52  n=1  white --------------------------------------------------------------
"Lay N [egg] on each of your birds with a [platform] nest.":
    lambda b, nums: [lay_each_nest(nums[0], "platform")],

# ---- T53  n=1  brown --------------------------------------------------------------
"All players lay N [egg] on any N [bowl] bird. You may lay N [egg] on N additional [bowl] bird.":
    lambda b, nums: [all_lay_nest(1, "bowl", 1)],

# ---- T54  n=1  pink ---------------------------------------------------------------
# Loggerhead Shrike. Same pink timing as Eastern Kingbird but a TERMINAL payoff, so it
# decays far more gently. The gap between the two is the model's cleanest test that
# currency decay is wired in, not just activation counts.
GAIN_FOOD_TRIG + "if they gain any number of [rodent], cache N [rodent] from the supply on this bird.":
    lambda b, nums: [cache(nums[0], "rodent")],

# ---- T55  n=1  brown --------------------------------------------------------------
"Gain N [fruit] from the supply.":
    lambda b, nums: [gain(nums[0], "fruit", "supply")],

# ---- T56  n=1  white --------------------------------------------------------------
"Gain all [invertebrate] that are in the birdfeeder.":
    lambda b, nums: [gain_all_feeder("invertebrate")],

# ---- T57  n=1  brown --------------------------------------------------------------
"All players gain N [fish] from the supply.":
    lambda b, nums: [all_players(nums[0], "food", "fish")],

# ---- T58  n=1  brown --------------------------------------------------------------
"All players lay N [egg] on any N [cavity] bird. You may lay N [egg] on N additional [cavity] bird.":
    lambda b, nums: [all_lay_nest(1, "cavity", 1)],

# ---- T59  n=1  brown --------------------------------------------------------------
"Tuck N [card] from your hand behind this bird. If you do, gain N [invertebrate] or [seed] from the supply.":
    lambda b, nums: [tuck_hand(nums[0], gain(nums[1], "invertebrate|seed", "supply"))],

# ---- T60  n=1  brown --------------------------------------------------------------
"All players gain N [seed] from the supply.":
    lambda b, nums: [all_players(nums[0], "food", "seed")],

# ---- T61  n=1  brown --------------------------------------------------------------
"Gain N [seed] or [fruit] from the birdfeeder, if available.":
    lambda b, nums: [gain(nums[0], "seed|fruit", "feeder")],

# ---- T62  n=1  white --------------------------------------------------------------
"Lay N [egg] on each of your birds with a [bowl] nest.":
    lambda b, nums: [lay_each_nest(nums[0], "bowl")],

# ---- T63  n=1  brown --------------------------------------------------------------
"Tuck N [card] from your hand behind this bird. If you do, gain N [invertebrate] from the supply.":
    lambda b, nums: [tuck_hand(nums[0], gain(nums[1], "invertebrate", "supply"))],

# ---- T64  n=1  brown --------------------------------------------------------------
"All players lay N [egg] on any N [ground] bird. You may lay N [egg] on N additional [ground] bird.":
    lambda b, nums: [all_lay_nest(1, "ground", 1)],

# ---- T65  n=1  brown --------------------------------------------------------------
"Tuck N [card] from your hand behind this bird. If you do, lay N [egg] on any bird.":
    lambda b, nums: [tuck_hand(nums[0], lay(nums[1], "any"))],
}


# Pink trigger class per template -- drives how often the power fires (params.PINK).
# "eggs" is the only class that rises across rounds, because opponents take the lay-eggs
# action far more often in round 4.
TRIGGERS = {
    "When another player's [predator] succeeds, gain N [die] from the birdfeeder.": "pred",
    LAY_EGGS_TRIG + "lay N [egg] on a bird with a [bowl] nest.": "eggs",
    LAY_EGGS_TRIG + "lay N [egg] on another bird with a [ground] nest.": "eggs",
    LAY_EGGS_TRIG + "lay N [egg] on another bird with a [cavity] nest.": "eggs",
    "When another player plays a bird in their [wetland], gain N [fish] from the supply.": "play_hab",
    "When another player plays a bird in their [forest], gain N [invertebrate] from the supply.": "play_hab",
    "When another player plays a bird in their [grassland], tuck N [card] from your hand behind this bird.": "play_hab",
    GAIN_FOOD_TRIG + "if they gain any number of [rodent], cache N [rodent] from the supply on this bird.": "food_rodent",
}
