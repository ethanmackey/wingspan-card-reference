/* Parameter sensitivity sweep.

   For every tunable in EV_PARAMS, perturb it and measure how much the ranking actually
   moves. The point is to find parameters that do not earn their keep: if swinging a knob
   by 25% leaves the order essentially unchanged, that knob is complexity without
   consequence and should be collapsed to a constant or deleted.

   Reports, per parameter: Spearman correlation between the original and perturbed R1
   ordering (1.000 = nothing moved), the largest single rank displacement, and how many
   birds moved more than 5 places.

   Usage:  node sensitivity.js [pct]      (default 25)
*/
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const PCT = (parseFloat(process.argv[2]) || 25) / 100;
const HERE = __dirname;
const ctx = { module: { exports: {} }, Math: Math, console: console, Error: Error, JSON: JSON };
ctx.exports = ctx.module.exports;
vm.createContext(ctx);
vm.runInContext(
  fs.readFileSync(path.join(HERE, "ev_bundle.js"), "utf8") + "\n" +
  fs.readFileSync(path.join(HERE, "ev_score.js"), "utf8") + "\n" +
  "this.__o={EV_PARAMS,EV_BIRDS,evScore};", ctx);
const { EV_PARAMS: P0, EV_BIRDS: BIRDS, evScore } = ctx.__o;

function order(P, round) {
  return BIRDS.map(function (b) { return { n: b.name, v: evScore(b, round, P).total }; })
    .sort(function (a, b) { return b.v - a.v; })
    .map(function (x) { return x.n; });
}
function spearman(a, b) {
  const n = a.length, ra = {}, rb = {};
  a.forEach(function (x, i) { ra[x] = i; });
  b.forEach(function (x, i) { rb[x] = i; });
  let num = 0, da = 0, db = 0;
  const m = (n - 1) / 2;
  a.forEach(function (x) {
    num += (ra[x] - m) * (rb[x] - m);
    da += Math.pow(ra[x] - m, 2);
    db += Math.pow(rb[x] - m, 2);
  });
  return num / Math.sqrt(da * db);
}
function displacement(a, b) {
  const ra = {}, rb = {};
  a.forEach(function (x, i) { ra[x] = i; });
  b.forEach(function (x, i) { rb[x] = i; });
  let max = 0, over5 = 0, worst = "";
  a.forEach(function (x) {
    const d = Math.abs(ra[x] - rb[x]);
    if (d > max) { max = d; worst = x; }
    if (d > 5) over5++;
  });
  return { max: max, over5: over5, worst: worst };
}

/* Walk EV_PARAMS and collect every numeric leaf as a settable path. */
function paths(obj, prefix, out) {
  out = out || [];
  for (const k in obj) {
    const v = obj[k];
    const p = prefix ? prefix + "." + k : k;
    if (typeof v === "number") out.push(p);
    else if (Array.isArray(v) && v.every(function (x) { return typeof x === "number"; })) out.push(p);
    else if (v && typeof v === "object" && !Array.isArray(v)) paths(v, p, out);
  }
  return out;
}
function getAt(o, p) { return p.split(".").reduce(function (a, k) { return a[k]; }, o); }
function setAt(o, p, val) {
  const ks = p.split("."), last = ks.pop();
  ks.reduce(function (a, k) { return a[k]; }, o)[last] = val;
}

const base1 = order(P0, 1), base4 = order(P0, 4);
const all = paths(P0).filter(function (p) {
  // tierThresholds only buckets an existing order; it cannot reorder anything
  return p.indexOf("tierThresholds") < 0;
});

const rows = [];
all.forEach(function (p) {
  const P = JSON.parse(JSON.stringify(P0));
  const cur = getAt(P, p);
  // Perturb upward; for arrays scale every entry.
  const bumped = Array.isArray(cur)
    ? cur.map(function (x) { return x * (1 + PCT); })
    : cur * (1 + PCT);
  // A parameter sitting at zero cannot be scaled -- nudge it absolutely instead.
  const isZero = Array.isArray(cur)
    ? cur.every(function (x) { return x === 0; }) : cur === 0;
  setAt(P, p, isZero ? (Array.isArray(cur) ? cur.map(function () { return PCT; }) : PCT) : bumped);

  const o1 = order(P, 1), o4 = order(P, 4);
  const d1 = displacement(base1, o1), d4 = displacement(base4, o4);
  rows.push({
    p: p,
    rho1: spearman(base1, o1), rho4: spearman(base4, o4),
    max1: d1.max, over5: d1.over5, max4: d4.max,
    worst: d1.max >= d4.max ? d1.worst : d4.worst,
    inert: d1.max === 0 && d4.max === 0
  });
});

rows.sort(function (a, b) { return (b.max1 + b.max4) - (a.max1 + a.max4); });

console.log("Perturbing every parameter by +" + (PCT * 100) + "% and re-ranking all 180 birds.");
console.log("rho = Spearman vs the unperturbed order (1.000 = nothing moved).\n");
console.log("  " + "parameter".padEnd(26) + "rho R1   rho R4   maxMove R1  R4   >5 places  most-moved bird");
console.log("  " + "-".repeat(104));
rows.forEach(function (r) {
  console.log("  " + r.p.padEnd(26)
    + r.rho1.toFixed(4).padStart(7) + "  " + r.rho4.toFixed(4).padStart(7)
    + String(r.max1).padStart(10) + String(r.max4).padStart(5)
    + String(r.over5).padStart(11) + "   " + (r.inert ? "— INERT" : r.worst));
});

const inert = rows.filter(function (r) { return r.inert; });
const trivial = rows.filter(function (r) { return !r.inert && r.max1 <= 2 && r.max4 <= 2; });
console.log("");
console.log("INERT (a " + (PCT * 100) + "% swing changes no bird's rank at all): " + inert.length);
inert.forEach(function (r) { console.log("   " + r.p); });
console.log("");
console.log("NEAR-INERT (nothing moves more than 2 places): " + trivial.length);
trivial.forEach(function (r) {
  console.log("   " + r.p + "  (max " + Math.max(r.max1, r.max4) + ")");
});
