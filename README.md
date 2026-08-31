# Wingspan Card Image Reference

**v3.0 — expected-VP rankings.**

A single-page, password-protected reference of the 180 base-set Wingspan birds,
rebuilt as faithful cards with strength tiers, filters, and sorting. Every bird
carries its place within its tier (`S.01`, `A.14`, …), and the Rank sort walks
each tier strongest-first.

Live at **https://ethanmackey.github.io/wingspan-card-reference/**.

## Two rankings

The page ships two independent orderings, switchable in the header:

- **Tiers** — the hand-authored S/A/B/C/D/F tier list.
- **Ethan Rankings** — a computed expected-VP model. Each bird is scored for the
  round it is played in (1–4), so a food-gaining brown power decays toward round
  4 while an egg-laying or tucking power holds its value. Selecting a round
  re-sorts the whole guide, and every score opens a breakdown showing which
  component contributed what.

The model is not a fudge factor on the tier list — it is derived from the card
text, and `model/compare.js` reports how the two orderings disagree.

## What is encrypted, and why

The bird data and the card art are AES-GCM encrypted and only decrypt in-browser
after entering the password, so the recreated card images are never exposed in
the page source. The high-resolution pre-encryption art is **not in this repo**
and never will be — `.gitignore` keeps it out. Same for the publisher's rulebook
PDF.

What *is* in the clear here is the upstream bird stat table under `model/cache/`
(power text, VP, food cost, egg limit). That is a straight copy of
[navarog/wingsearch](https://github.com/navarog/wingsearch), already public, and
the model needs it to compile. No artwork lives in it.

## Layout

| Path | What it is |
|---|---|
| `index.html` | The published page. **Generated** — never hand-edited. |
| `wingspan-guide.orig.html` | Pristine pre-injection guide shell. The build's input. |
| `model/` | The expected-VP model: sources, params, verifier, comparison tools. |
| `model/README.md` | Full pipeline, resolution policy, and every derivation. |
| `docs/` | Design specs for the scoring UI. |
| `screenshots/` | The original hand-authored tier lists the tier ranking came from. |
| `CLAUDE.md` | Working notes — most importantly, which files never to open. |

## Building

Everything runs from `model/`, needs Python 3 and Node, and takes well under a
second:

```bash
cd model
python compile_specs.py     # params.py + templates.py + cache/ -> ev_bundle.js
python inject.py            # ev_bundle + engine + UI -> wingspan-guide.html AND index.html
```

`inject.py` always rebuilds from the pristine `wingspan-guide.orig.html`
snapshot, is idempotent, and asserts that all 12 of its replacements matched. It
writes the deploy copy `index.html` in the same pass, so the published page
cannot drift behind the local build.

Verify before committing:

```bash
node verify.js                    # hard model assertions (--full for the 180x4 table)
node compare.js --baseline        # rank deltas vs baseline.json
node browser_check.js <password>  # headless Chrome end-to-end + screenshots
```

`compare.js --baseline` is the gate that tells you whether a change was
numerically inert or actually moved birds.

## A warning about the big files

`index.html`, `wingspan-guide.orig.html` and the build output each contain a
single 7.1 MB base64 line. Opening one in an editor, or letting a tool diff it,
will hang for minutes. `.gitattributes` marks them `-diff` for that reason. Edit
the real sources in `model/` instead.

## Attribution

Bird stat data from [navarog/wingsearch](https://github.com/navarog/wingsearch).
Wingspan is designed by Elizabeth Hargrave and published by Stonemaier Games;
this is an unaffiliated fan reference, not for redistribution of card art.
