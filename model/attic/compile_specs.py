"""Compile the 180 core birds into a JS bundle for in-browser scoring.

Python's job here is NOT to produce scores -- it is to turn 180 free-text powers into
structured effect specs. The VP arithmetic lives in JavaScript so the resource-value
sliders can re-score everything live.

The two end-game scoring channels -- bonus-card qualification and end-of-round goals --
are NOT modelled. A bird is scored on what the card itself buys, so no bonus-flag
marginals and no per-habitat goal table are compiled. See attic/ for the retired
derivations (goals.py, params.build_bonus_marginals).

Emits ev_bundle.js containing:
    EV_PARAMS  -- every constant from params.py, including the slider defaults
    EV_BIRDS   -- one spec per bird, keyed by the same `id` as TIER_RANK

Run:  python compile_specs.py
"""
import json
import os
import re
import sys

import fetch_data
import food_cost
import params
import predator
import templates

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_JS = os.path.join(HERE, "ev_bundle.js")


def resolve_wing_probs(atoms, cdf):
    """Replace a tuck_deck wingspan threshold with its measured success probability.

    The deck IS the core set, so P(wingspan < T) is measured from the 180 wingspans
    rather than assumed.
    """
    for a in atoms:
        if a.get("a") == "tuck_deck" and "wing" in a:
            a["p"] = round(cdf(a.pop("wing")), 4)
        if isinstance(a.get("rider"), dict):
            resolve_wing_probs([a["rider"]], cdf)
    return atoms


def build():
    birds = fetch_data.load_birds()
    cdf = fetch_data.wingspan_cdf(birds)

    # Effective food pips -- what the cost would be if every pip were as easy to get as an
    # average one. Normalized so the set's total is unchanged, which makes this a pure
    # redistribution across birds rather than a shift in the food-cost level.
    food_eff, food_k = food_cost.effective_units(birds)

    specs, unmapped = [], []
    for b in birds:
        tpl = b["template"]
        if tpl not in templates.TEMPLATES:
            unmapped.append((b["name"], tpl))
            continue
        nums = [int(n) for n in re.findall(r"\d+", b["power"])]
        try:
            atoms = templates.TEMPLATES[tpl](b, nums)
        except Exception as exc:                                  # noqa: BLE001
            unmapped.append((b["name"], "%s -- %s" % (tpl[:60], exc)))
            continue
        atoms = resolve_wing_probs(json.loads(json.dumps(atoms)), cdf)

        specs.append({
            "id": b["id"],
            "name": b["name"],
            "color": b["color"],
            "vp": b["vp"],
            "foodCost": b["foodCost"],
            "wild": b["wild"],
            "either": b["either"],
            # Type difficulty + concentration; see food_cost.py. The page blends between
            # this and the printed cost with the FOOD_RESTRICT slider.
            "foodEff": round(food_eff[b["id"]], 4),
            "eggLimit": b["eggLimit"],
            "nest": b["nest"],
            "hab": b["hab"],
            "trigger": templates.TRIGGERS.get(tpl),
            "atoms": atoms,
        })

    if unmapped:
        print("UNMAPPED -- refusing to emit (a silent zero would read as 'this power is "
              "worthless', which is invisible):", file=sys.stderr)
        for name, tpl in unmapped:
            print("   %-30s %s" % (name, tpl), file=sys.stderr)
        sys.exit(1)

    assert len(specs) == 180, "expected 180 specs, got %d" % len(specs)

    pink_missing = [s["name"] for s in specs if s["color"] == "pink" and not s["trigger"]]
    assert not pink_missing, "pink birds with no trigger class: %s" % pink_missing

    ev_params = {
        "resources": params.RESOURCES,
        "turns": params.TURNS,
        "nPlay": params.N_PLAY,
        "U": params.U,
        "habitats": params.HABITATS,
        "eggCost": params.EGG_COST,
        "availFeeder": params.AVAIL_FEEDER,
        # Derived per habitat AND per round; see predator.py. params.P_PRED is retired
        # and shipped at zero so saved slider sets keep loading.
        "pPred": predator.table(),
        "pPredRetired": params.P_PRED,
        "diePWmean": params.FEEDER_DICE_MEAN,
        "dieP": params.DIE_P,
        "foodUsability": params.FOOD_USABILITY,
        "foodRestrict": params.FOOD_RESTRICT,
        "choiceUsability": params.CHOICE_USABILITY,
        "gates": params.GATES,
        "gateRow": params.GATE_ROW,
        "gatesInRow": params.GATES_IN_ROW,
        "foodNeed": params.FOOD_NEED,
        "cardNeed": params.CARD_NEED,
        "nativeRow": params.NATIVE_ROW,
        "offRowNeed": params.OFF_ROW_NEED,
        "offRowSameRowWeight": params.OFF_ROW_SAME_ROW_WEIGHT,
        "offRowReliability": params.OFF_ROW_RELIABILITY,
        "eggsPerActionBase": params.EGGS_PER_ACTION_BASE,
        "foodPerAction": params.FOOD_PER_ACTION,
        "cardPerAction": params.CARD_PER_ACTION,
        "rowSlots": params.ROW_SLOTS,
        "freedToGrassland": params.FREED_TO_GRASSLAND,
        "rowDepthGain": params.ROW_DEPTH_GAIN,
        "rowConsolScale": params.ROW_CONSOL_SCALE,
        "eggFrictionThis": params.EGG_FRICTION_THIS,
        "eggRecycle": params.EGG_RECYCLE,
        "eggFeePerRound": params.EGG_FEE_PER_ROUND,

        "eggFrictionAny": params.EGG_FRICTION_ANY,
        "nBirds": params.N_BIRDS,
        "nestShare": params.NEST_SHARE,
        "gammaCap": params.GAMMA_CAP,
        "eggFill": params.EGG_FILL,
        "rho": params.RHO_OPPONENT,
        "nOpponents": params.N_OPPONENTS,
        "drawTrayPremium": params.DRAW_TRAY_PREMIUM,
        "drawFilterValue": params.DRAW_FILTER_VALUE,
        "moveBirdValue": params.MOVE_BIRD_VALUE,
        "tradeWildValue": params.TRADE_WILD_VALUE,
        "repeatBrownBest": params.REPEAT_BROWN_BEST,
        "repeatBrownP": params.REPEAT_BROWN_P,
        "repeatPredBest": params.REPEAT_PRED_BEST,
        "repeatPredP": params.REPEAT_PRED_P,
        "catchupP": params.CATCHUP_P,
        "playExtra": params.PLAY_EXTRA,
        "pink": params.PINK,
        "tierThresholds": params.TIER_THRESHOLDS,
    }

    header = (
        "/* Generated by model/compile_specs.py -- do not hand-edit.\n"
        "   EV_PARAMS: model constants and the resource-slider defaults.\n"
        "   EV_BIRDS:  one effect spec per core bird, keyed by the same id as TIER_RANK.\n"
        "   Scoring itself runs in evScore() in the page, so the sliders are live. */\n"
    )
    body = (
        header
        + "const EV_PARAMS=" + json.dumps(ev_params, separators=(",", ":")) + ";\n"
        + "const EV_BIRDS=" + json.dumps(specs, separators=(",", ":")) + ";\n"
    )
    with open(OUT_JS, "w", encoding="utf-8") as f:
        f.write(body)

    # ---- report
    print("wrote %s  (%.1f KB)" % (OUT_JS, len(body) / 1024))
    print("birds: %d   templates: %d   unmapped: 0" % (len(specs), len(templates.TEMPLATES)))
    by_color = {}
    for s in specs:
        by_color[s["color"]] = by_color.get(s["color"], 0) + 1
    print("colors:", by_color)
    return specs


if __name__ == "__main__":
    build()
