# wingspan_tiers

A 180-bird Wingspan field guide (single self-contained HTML page) plus the "Ethan Rankings"
expected-VP model that is compiled into it.

## Never open the guide HTML

`wingspan-guide.html` is a **build artifact**, not a source file. It is generated in full by
`model/inject.py`. Nothing is ever hand-edited into it.

**Do not Read it. Do not Edit it. Do not Write it.** 94% of the file is a single
7,117,322-character line (`BIRDS_ENC`, the AES-GCM bird payload), plus a second
234,634-character line (`IC`, the base64 icon map). Reading it pulls megabytes onto one
line, and every edit runs string matching and diff rendering across that line. This is what
makes "a small change" take minutes. Disk is not the bottleneck — a full read is 95 ms.

The same applies to `index.html`, `wingspan-guide.orig.html` and `wingspan-guide.html.bak`,
which carry the same giant lines. `index.html` is the GitHub Pages deploy copy and is
written by the same `inject.py` pass that writes `wingspan-guide.html`, so the two are
byte-identical and neither is ever edited by hand.

If you genuinely need to see something inside one of them, `Grep` with a narrow pattern
(it omits over-long matching lines) or slice by byte offset in Python. Never read it whole.

## Where to make changes instead

Everything that ends up in the guide has a real source file in `model/`, 9–42 KB each:

| Change | Edit | Then run |
|---|---|---|
| Scoring math, prices, any tunable number | `model/params.py` | `python compile_specs.py` then `python inject.py` |
| Power → effect-spec templates | `model/templates.py` | `python compile_specs.py` then `python inject.py` |
| Scoring engine (`evScore`) | `model/ev_score.js` | `python inject.py` |
| UI — ranking toggle, round selector, resource panel, breakdown modal | `model/ev_ui.js` | `python inject.py` |
| Styles for the above | `model/ev_style.css` | `python inject.py` |
| Guide shell — filters, card grid, tier view, effect drawer, base CSS | `wingspan-guide.orig.html` (rare; see warning above) | `python inject.py` |

`python inject.py` always rebuilds from the pristine `wingspan-guide.orig.html` snapshot, is
idempotent, asserts that every one of its replacements matched, and takes ~150 ms. It writes
both `wingspan-guide.html` and the deploy copy `index.html`. Run it after **any** change in
`model/`. All commands run from `model/`.

## Deploying

`index.html` is what GitHub Pages serves from `ethanmackey/wingspan-card-reference`. Because
`inject.py` writes it directly, deploying is just committing it — there is no separate copy
step to forget.

## Verifying a change

```bash
cd model
node verify.js                  # model assertions (--full for the whole 180x4 table)
node compare.js --baseline      # rank deltas vs baseline.json; gates "numerically inert" changes
node browser_check.js <password>  # headless Chrome end-to-end + screenshots
```

`model/README.md` has the full pipeline, the resolution policy, and the derivations.

## Large files — never scan these

`bird-cutouts/` (220 MB, 180 PNGs — orphaned but irreplaceable pre-encryption source),
`WS_Rulebook_r23-LR.pdf` (17.6 MB), `model/cache/master.json` (1.6 MB, upstream wingsearch
data). None are needed to make a change. Do not glob or grep across them.

`model/attic/` holds retired derivations that `README.md`, `params.py`, and `ev_score.js`
still cite by name. Keep it.
