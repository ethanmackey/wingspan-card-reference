"""Load and normalize the Wingspan core-set bird data.

Source: navarog/wingsearch src/assets/data/{master,bonus}.json (cached in ./cache).
Only the 180 `core` birds are used. The wingsearch extract uses `null` rather than 0/""
for absent values, so everything is coerced once, here -- a stray None reaching an
arithmetic path downstream is the likeliest source of a silently wrong score.
"""
import json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache")

FOODS = ["Invertebrate", "Seed", "Fish", "Fruit", "Rodent", "Nectar"]
HABITATS = ["Forest", "Grassland", "Wetland"]


def norm_power(text):
    """Collapse a power text to its template key.

    Digits become N so 'Gain 1 [seed]' and 'Gain 2 [seed]' share a template. The
    wingsearch data carries Windows-1252 curly quotes that survive as replacement
    chars, so any non-ASCII byte is folded to a plain apostrophe.
    """
    t = (text or "").strip()
    t = re.sub(r"[^\x00-\x7f]", "'", t)
    t = re.sub(r"\d+", "N", t)
    return t


def _i(v):
    return 0 if v is None else int(v)


def load_birds():
    with open(os.path.join(CACHE, "master.json"), encoding="utf-8") as f:
        raw = json.load(f)
    birds = []
    for x in raw:
        if x.get("Set") != "core":
            continue
        power = (x.get("Power text") or "").strip()
        birds.append({
            "id": int(x["id"]),
            "name": x["Common name"],
            # no-power birds carry Color: null, not ""
            "color": x.get("Color") or "none",
            "power": power,
            "template": norm_power(power),
            "vp": _i(x.get("Victory points")),
            "nest": x.get("Nest type") or "none",
            "eggLimit": _i(x.get("Egg limit")),
            "wing": _i(x.get("Wingspan")),
            "hab": [h.lower() for h in HABITATS if x.get(h)],
            "food": {f.lower(): _i(x.get(f)) for f in FOODS},
            "wild": _i(x.get("Wild (food)")),
            "foodCost": _i(x.get("Total food cost")),
            "either": bool(x.get("/ (food cost)")),
            "star": bool(x.get("* (food cost)")),
            "predator": bool(x.get("Predator")),
            "flocking": bool(x.get("Flocking")),
            "raw": x,
        })
    assert len(birds) == 180, "expected 180 core birds, got %d" % len(birds)
    return birds


def load_bonus():
    with open(os.path.join(CACHE, "bonus.json"), encoding="utf-8") as f:
        return json.load(f)


def wingspan_cdf(birds):
    """P(a card drawn from the deck has wingspan < T). The deck IS the core set, so
    this is measured, not assumed."""
    ws = sorted(b["wing"] for b in birds if b["wing"])
    n = len(ws)
    return lambda t: sum(1 for w in ws if w < t) / n


if __name__ == "__main__":
    bs = load_birds()
    cdf = wingspan_cdf(bs)
    print("birds: %d" % len(bs))
    print("templates: %d" % len({b["template"] for b in bs}))
    print("colors:", {c: sum(1 for b in bs if b["color"] == c) for c in
                      ("brown", "white", "pink", "none")})
    for t in (50, 75, 100):
        print("  P(wing < %dcm) = %.3f" % (t, cdf(t)))
