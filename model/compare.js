/* Cross-check the computed ranking against the imported Tuck and Cache tier list.

   The point is NOT agreement. The two rankings answer different questions -- the tier
   list is about opening strength in practice, this model is about expected victory
   points net of cost. Where they disagree is where each is saying something the other
   cannot, so the disagreements are the output.

   Usage:  node compare.js
*/
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const HERE = __dirname;
const ctx = { module: { exports: {} }, Math: Math, console: console, Error: Error, JSON: JSON };
ctx.exports = ctx.module.exports;
vm.createContext(ctx);
vm.runInContext(
  fs.readFileSync(path.join(HERE, "ev_bundle.js"), "utf8") + "\n" +
  fs.readFileSync(path.join(HERE, "ev_score.js"), "utf8") + "\n" +
  "this.__o={EV_PARAMS,EV_BIRDS,evScore,evTier};", ctx);
const { EV_PARAMS: P, EV_BIRDS: BIRDS, evScore, evTier } = ctx.__o;

/* Pull the ETIER literal straight out of the guide. Read the pristine snapshot if it
   exists so this keeps working after injection. */
const guide = ["wingspan-guide.orig.html", "wingspan-guide.html"]
  .map(f => path.join(HERE, "..", f)).find(fs.existsSync);
const html = fs.readFileSync(guide, "utf8");
const m = html.match(/const ETIER=\{([\s\S]*?)\};/);
if (!m) { console.error("could not find the ETIER map in " + guide); process.exit(1); }
const ETIER = {};
const re = /"([^"]+)"\s*:\s*"([SABCDF])"/g;
let mm;
while ((mm = re.exec(m[1]))) ETIER[mm[1]] = mm[2];

const norm = s => String(s || "").toLowerCase().replace(/[^a-z]/g, "");
const early = {};
for (const k in ETIER) early[norm(k)] = ETIER[k];

const ORDER = { S: 0, A: 1, B: 2, C: 3, D: 4, F: 5 };
const rows = BIRDS.map(b => {
  const e = early[norm(b.name)];
  return {
    name: b.name, color: b.color, earlyTier: e, earlyOrd: e == null ? null : ORDER[e],
    v: [1, 2, 3, 4].map(r => evScore(b, r, P).total)
  };
});
const matched = rows.filter(r => r.earlyOrd != null);
console.log("matched " + matched.length + " of " + rows.length + " birds to the imported list");
const unmatched = rows.filter(r => r.earlyOrd == null).map(r => r.name);
if (unmatched.length) console.log("UNMATCHED: " + unmatched.join(", "));

function spearman(a, b) {
  const n = a.length, rank = v => {
    const idx = v.map((x, i) => [x, i]).sort((p, q) => p[0] - q[0]);
    const r = new Array(n);
    idx.forEach((p, i) => { r[p[1]] = i + 1; });
    return r;
  };
  const ra = rank(a), rb = rank(b);
  const mean = z => z.reduce((x, y) => x + y, 0) / z.length;
  const ma = mean(ra), mb = mean(rb);
  let num = 0, da = 0, db = 0;
  for (let i = 0; i < n; i++) {
    num += (ra[i] - ma) * (rb[i] - mb);
    da += (ra[i] - ma) ** 2; db += (rb[i] - mb) ** 2;
  }
  return num / Math.sqrt(da * db);
}

console.log("");
console.log("Spearman vs the imported tier list (higher = more agreement):");
[0, 1, 2, 3].forEach(i => {
  // early tier is "lower ordinal = better", value is "higher = better", so negate.
  const rho = spearman(matched.map(r => -r.earlyOrd), matched.map(r => r.v[i]));
  console.log("   round " + (i + 1) + ": " + rho.toFixed(3));
});

/* Rank each bird in both systems and compare positions. */
const evOrder = matched.slice().sort((a, b) => b.v[0] - a.v[0]);
const evRank = new Map(evOrder.map((r, i) => [r.name, i + 1]));
// The imported list is ordinal-only, so rank inside it by tier with names as tiebreak.
const eaOrder = matched.slice().sort((a, b) =>
  (a.earlyOrd - b.earlyOrd) || a.name.localeCompare(b.name));
const eaRank = new Map(eaOrder.map((r, i) => [r.name, i + 1]));

const diffs = matched.map(r => ({
  r: r, ev: evRank.get(r.name), ea: eaRank.get(r.name),
  d: eaRank.get(r.name) - evRank.get(r.name)
}));

const f2 = x => (x >= 0 ? "+" : "−") + Math.abs(x).toFixed(1);
function table(title, list) {
  console.log("");
  console.log(title);
  console.log("   " + "bird".padEnd(26) + "early  model-R1   R1     R2     R3     R4");
  list.forEach(x => {
    console.log("   " + x.r.name.padEnd(26)
      + (x.r.earlyTier + " #" + x.ea).padEnd(7)
      + ("#" + x.ev).padEnd(10)
      + x.r.v.map(v => f2(v).padStart(6) + " ").join(""));
  });
}

table("MODEL RATES FAR HIGHER than the tier list (undervalued by the list, or the "
      + "model is missing why they are bad):",
  diffs.slice().sort((a, b) => b.d - a.d).slice(0, 12));
table("MODEL RATES FAR LOWER than the tier list (the list sees something VP alone "
      + "does not -- usually tempo, hand quality or engine enablement):",
  diffs.slice().sort((a, b) => a.d - b.d).slice(0, 12));

/* Mean computed value per imported tier -- if the model has any signal at all, S should
   outscore F on average even though individual birds disagree. */
console.log("");
console.log("Mean computed round-1 value, grouped by the imported tier:");
["S", "A", "B", "C", "D", "F"].forEach(t => {
  const g = matched.filter(r => r.earlyTier === t);
  if (!g.length) return;
  const mean = g.reduce((s, r) => s + r.v[0], 0) / g.length;
  const bar = "#".repeat(Math.max(0, Math.round((mean + 3) * 4)));
  console.log("   " + t + "  n=" + String(g.length).padStart(3) + "  "
    + f2(mean).padStart(6) + "  " + bar);
});

/* ---------------------------------------------------------------- baseline mode
   `node compare.js --baseline` freezes the current 180x4 table to baseline.json the
   first time it runs, and on every run after that reports how far the model has moved
   from it. That is the gate for the three-block restructure, which is supposed to be
   numerically INERT: if any total shifts by more than 1e-9, value leaked between blocks
   and the restructure is wrong, not merely relabelled.

   `--write` re-freezes deliberately, for after a phase whose numbers are meant to move. */
if (process.argv.includes("--baseline")) {
  const BPATH = path.join(HERE, "baseline.json");
  const now = {};
  rows.forEach(r => { now[r.name] = r.v; });

  if (!fs.existsSync(BPATH) || process.argv.includes("--write")) {
    fs.writeFileSync(BPATH, JSON.stringify(now, null, 1) + "\n");
    console.log("");
    console.log("baseline " + (fs.existsSync(BPATH) ? "written" : "created")
      + ": " + Object.keys(now).length + " birds x 4 rounds -> baseline.json");
  } else {
    const old = JSON.parse(fs.readFileSync(BPATH, "utf8"));
    const missing = Object.keys(old).filter(n => !(n in now));
    const added = Object.keys(now).filter(n => !(n in old));
    let worst = 0, worstAt = null, moved = 0;
    Object.keys(now).forEach(n => {
      if (!(n in old)) return;
      for (let i = 0; i < 4; i++) {
        const d = Math.abs(now[n][i] - old[n][i]);
        if (d > 1e-9) moved++;
        if (d > worst) { worst = d; worstAt = n + " R" + (i + 1); }
      }
    });
    console.log("");
    console.log("BASELINE DIFF");
    if (missing.length) console.log("   missing from current: " + missing.join(", "));
    if (added.length) console.log("   new since baseline:   " + added.join(", "));
    console.log("   cells moved > 1e-9:   " + moved + " of " + (Object.keys(now).length * 4));
    console.log("   largest move:         " + worst.toExponential(3)
      + (worstAt ? "  (" + worstAt + ")" : ""));

    if (moved) {
      // Rank deltas are the readable form of the move; raw VP shifts are not.
      const rank = (key) => {
        const o = rows.filter(r => r.name in old).slice()
          .sort((a, b) => key(b) - key(a));
        return new Map(o.map((r, i) => [r.name, i + 1]));
      };
      const rNow = rank(r => now[r.name][0]);
      const rOld = rank(r => old[r.name][0]);
      const d = rows.filter(r => r.name in old)
        .map(r => ({ n: r.name, was: rOld.get(r.name), is: rNow.get(r.name) }))
        .map(x => Object.assign(x, { d: x.was - x.is }))
        .filter(x => x.d !== 0)
        .sort((a, b) => Math.abs(b.d) - Math.abs(a.d));
      console.log("   birds whose R1 rank changed: " + d.length);
      d.slice(0, 20).forEach(x => console.log("      " + x.n.padEnd(26)
        + "#" + String(x.was).padStart(3) + " -> #" + String(x.is).padStart(3)
        + "  " + (x.d > 0 ? "+" : "") + x.d));
    } else {
      console.log("   INERT -- every total identical to the baseline.");
    }
  }
}
