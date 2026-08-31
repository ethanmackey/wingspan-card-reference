/* Wingspan full-game bird valuation -- scoring engine.

   evScore(spec, round, P) -> {total, parts:{...}}

   Runs in the browser so the resource-value sliders are live. Every number it reads
   comes from P (EV_PARAMS merged with slider overrides); nothing is hardcoded here
   except structural game rules.

   Currency is valued at the round the activation OCCURS, not the round the bird was
   played. That is what makes a food-gaining brown power decay toward round 4 while a
   tucking or egg-laying power holds full value.

   Two constraints beyond raw per-activation value do most of the interesting work:

   1. Egg capacity is consumed CHRONOLOGICALLY. A "lay 1 egg on this bird" power fills
      the bird from 0 up to its egg limit and then stops paying. Earlier activations get
      the egg; later ones fall back to whatever the rest of the power is worth. This has
      to be blended per round -- subtracting an overflow at the end double-counts,
      because the egg credit may already have been clamped by a max(0, ...).

   2. Generated food and cards hit DIMINISHING RETURNS. Turns are the real binding
      constraint in Wingspan (26 of them, fixed), so a bird that hands you 7 surplus
      food has handed you maybe 5 usable ones. Without this, any "gain 1 food" brown
      engine prints ~8 VP and dominates every list. */

/* ---------------------------------------------------------------- resolution

   The COMPONENTS are quarter points. An egg is 1.00, a turn is 2.00 rising to 3.25, a card
   is 2.00 falling to 0.50: the numbers you reason with at the table, the numbers on the
   values panel, and params.py holds every one of them on the 0.25 grid.

   Everything DERIVED from a component is EXACT. A price times a probability times an
   activation count is not a quarter, and snapping it to one -- which this model used to do
   at every per-firing value, every round contribution, every ceiling and every block
   line -- cost more than it bought. It zeroed any effect worth less than an eighth of a
   point (the wild trade at 0.12, the migration power at ~0.07), and it left the rows it
   touched carrying a residual that no component in the row explained. So: sums are exact,
   products are exact, and a bird's total is whatever its components multiply out to --
   +17.13, not +17.25.

   The breakdown still reconciles, and now it reconciles because nothing rounds rather than
   because everything rounds the same way: the per-round rows sum to the power line, the
   named lines sum to their block, and the three blocks reconstruct the total, all to
   floating-point tolerance. The one thing a reader still cannot always reproduce by eye is
   a product of two figures that were rounded FOR PRINT -- "1.9 cards x 2.00" shows two
   decimals apiece, while the model multiplied the unrounded pair.

   NOT quantized anywhere, then or now: probabilities, activation counts, food units, egg
   counts. Those are not points. */
const EV_STEP = 0.25;

/* Holds the COMPONENT prices on the grid (see evParams in ev_ui.js) and lets the harnesses
   assert that they are on it. Never applied to a derived figure. */
function evQ(x) { return Math.round(x / EV_STEP) * EV_STEP; }

/* The display view of one score. Nothing is rounded on the way to the screen, so this is a
   pass-through -- it exists so the UI has one shape to read and the harnesses have one
   place to assert against. */
function evDisplay(s) {
  const p = s.parts, k = p.blocks;
  const out = {
    total: s.total,
    playReward: p.playReward,
    activate: p.activate,
    costToPlay: p.costToPlay,
    lines: {
      playReward: k.playReward,
      activate: k.activate,
      costToPlay: k.costToPlay
    }
  };
  if (p.trace) {
    const t = p.trace;
    out.owner = p.oneTime ? "playReward" : "activate";
    out.rows = t.rows.map(function (r) { return r.sub; });
    out.consol = t.consol.map(function (c) { return c.vp; });
  }
  return out;
}

/* GAIN-side price. `resources.food` is acquisition cost and stays on the PAY side
   (evFoodCost); crediting a power's output at acquisition cost is what paid a bird twice
   for the row actions its production made unnecessary -- once here, once in the off-row
   term. See RESOURCES["foodGain"] in params.py. */
/* One food is one food. This used to scale the gain-side price by how USABLE the type is
   -- wild x1.05, seed/invertebrate x0.98, fish x0.92, fruit x0.88, rodent x0.85, and an
   "x or y" menu x1.039 -- on the reasoning that a specific food may not fit what you want
   to play next. It is gone, along with the cost-side twin in evFoodUnits.

   Two reasons. The spread was +-15% around 1.00, which is smaller than the round-to-round
   price decay it rode on top of, so it reordered almost nothing while making every food
   figure in the score popover impossible to check off the card: a power reading "gain 2
   [wild]" priced its two food at 2.10, and the 0.10 had nowhere to go but an unexplained
   constant at the end of the line. A number you cannot reconcile against the card costs
   more trust than a 5% correction buys.

   `food` is kept in the signature because every caller names the type it is gaining, and
   evAvail -- P(the type is showing in the feeder), which is a genuinely large effect at
   0.42 for rodents against 0.70 for seed -- still uses it. */
function evFoodVal(food, rr, P) {
  return P.resources.foodGain[rr];
}

/* P(the named food is present when the power fires). Brown powers resolve AFTER the
   action benefit, so a forest power reads a feeder you just drained -- hence two
   columns rather than one number. */
function evAvail(food, src, hab, P) {
  if (src !== "feeder") return 1;
  const tbl = P.availFeeder[hab === "forest" ? "forest" : "other"];
  if (food.indexOf("|") >= 0) {
    let miss = 1;
    food.split("|").forEach(function (p) { miss *= (1 - (tbl[p] || 0)); });
    return 1 - miss;
  }
  return tbl[food] === undefined ? 0.7 : tbl[food];
}

/* A feasibility gate, aware of where the bird sits.

   Brown powers resolve AFTER the action benefit, so a bird in the row that PRODUCES the
   resource its power spends is handed that resource on the same turn. A "discard 1 egg"
   power sitting in the grassland fires right after you laid 2-4 eggs, so it essentially
   never misses -- 0.95, not the habitat-blind 0.45. Using the blind gate for those birds
   understated the entire egg-conversion archetype by more than half. */
function evGate(name, rr, hab, P) {
  if (P.gateRow[name] === hab && P.gatesInRow[name]) return P.gatesInRow[name][rr];
  return P.gates[name][rr];
}

/* Star ("wild") nests count as every nest type. */
function evNestShare(nest, P) {
  return (P.nestShare[nest] || 0) + (P.nestShare.star || 0);
}

/* P(you own at least one bird with this nest type) at round rr. */
function evHasNest(nest, rr, P) {
  return 1 - Math.pow(1 - evNestShare(nest, P), Math.max(P.nBirds[rr], 0));
}

/* Expected eggs this atom would lay on THIS bird per firing -- drives the chronological
   capacity blend. Counted whether the lay sits at the top level or inside a rider. */
function evSelfEggs(atoms) {
  let n = 0;
  for (let i = 0; i < atoms.length; i++) {
    const a = atoms[i];
    if (a.a === "lay_egg" && a.tgt === "this") n += a.n;
    if (a.rider) n += evSelfEggs([a.rider]);
  }
  return n;
}

/* VP of one firing of a single atom at round index rr, for a bird sitting in `hab`.

   ctx.eggMult scales any "lay on this bird" component (1 = capacity available, 0 =
   full). ctx.acc collects quantities that must be capped over the whole remaining game
   rather than per activation; it is only written when ctx.accumulate is true, because
   the blend evaluates each atom twice. */
function evAtom(a, rr, hab, b, P, ctx) {
  const R = P.resources;
  const egg = R.egg[rr], cached = R.cachedFood[rr], tucked = R.tuckedCard[rr];
  const card = R.cardGain[rr];       // gain side; R.card stays the pay-side price
  const habKey = hab === "forest" ? "forest" : "other";
  const acc = ctx.acc, w = ctx.w, on = ctx.accumulate;

  /* Food and cards are bucketed by whether the bird generates them from their OWN row
     or from a different one. Same-row output is efficiency -- it stacks on top of what
     that row was already giving you, so it saturates fast. Cross-row output is
     substitution: it replaces the row, which is categorically bigger and stays useful
     right up to your whole remaining requirement. */
  function food(units, food_, vp) {
    if (on) {
      if (hab === "forest") { acc.foodUnits += w * units; acc.foodVP += w * vp; }
      else { acc.crossFoodUnits += w * units; acc.crossFoodVP += w * vp; }
    }
    return vp;
  }
  function eggs(units, vp) {                 // record eggs laid on OTHER birds
    if (on) { acc.eggUnits += w * units; acc.eggVP += w * vp; }
    return vp;
  }
  /* Eggs SPENT. Powers that discard eggs used to be invisible to the egg budget, so a
     bird could eat nine eggs across a game and still escape the egg_lay cap while
     inflating eggsTotal, which sizes cover.egg. The VP charge already lands inside each
     atom; this only keeps the unit ledger honest. */
  function eggsSpent(units) {
    if (on) acc.eggUnits -= w * units;
  }
  /* A feasibility gate that this atom has already multiplied into its OWN quantities --
     "discard 1 egg to gain 2 wild" is worth 0.95 x the trade in the grassland, so it
     accumulates 1.9 food and 0.95 eggs rather than 2 and 1.

     Reporting it lets the trace print the card's real numbers with the gate as a named
     factor, instead of printing a food count of 1.9 that appears nowhere on the card. The
     VP is identical either way; this is a display channel only, and it is deliberately
     NOT used by the gates that scale a bare VP with no quantities behind it (tuck_hand,
     discard_food_tuck) -- those have nothing to divide out. */
  function gated(name, p) {
    if (on && acc.rowGates) acc.rowGates.push({ name: name, p: p });
  }
  function cards(units, vp) {                // record surplus-prone cards
    // ctx.noCardUnits is set while evaluating a tuck-and-draw rider: that draw only
    // REPLACES the card the tuck consumed, so it adds nothing to your hand and must not
    // count against the surplus cap.
    if (on && !ctx.noCardUnits) {
      if (hab === "wetland") { acc.cardUnits += w * units; acc.cardVP += w * vp; }
      else { acc.crossCardUnits += w * units; acc.crossCardVP += w * vp; }
      acc.cardShown += w * units;             // display-only twin; see acc init
    }
    return vp;
  }

  switch (a.a) {
    case "gain_food": {
      const units = a.n * evAvail(a.food, a.src, hab, P);
      return food(units, a.food, units * evFoodVal(a.food, rr, P));
    }

    /* Cached food is terminal VP, not surplus food -- no diminishing returns. */
    case "cache":
      return a.n * evAvail(a.food, a.src, hab, P) * cached;

    /* "You may cache it" is a CHOICE, so the cache option is a hard floor: once food is
       worth less than a cached token you simply cache it instead. Only the food branch
       counts toward the surplus cap. */
    case "gain_or_cache": {
      const avail = a.n * evAvail(a.food, a.src, hab, P);
      const asFood = evFoodVal(a.food, rr, P);
      if (asFood >= cached) return food(avail, a.food, avail * asFood);
      return avail * cached;
    }

    case "draw": {
      // The tray premium is now a per-round vector (derived); tolerate a scalar so a
      // saved slider set from before the change still loads.
      const tp = P.drawTrayPremium;
      const tray = tp == null ? 1 : (typeof tp === "number" ? tp : tp[rr]);
      const vp = a.n * card * (a.src === "tray" ? tray : 1);
      return cards(a.n, vp);
    }

    /* "Draw N, discard M at end of turn" is two effects at once: (N - M) cards you
       actually keep, plus a filter over the M you hand back. Only the kept cards are real
       hand growth, so only they count as card units -- the filter is quality, not volume.
       For the draw-1-discard-1 birds the net is zero and this reduces to pure filtering. */
    case "draw_filter": {
      const nd = (a.discard == null ? a.n : a.discard);
      const net = Math.max(0, a.n - nd);
      const filtered = Math.min(a.n, nd);
      if (net > 0) cards(net, net * card);        // record the units; value added below
      // The filter is priced in cards, so the trace names it in cards too (1 kept +
      // 1 filtered at a quarter each reads "1.25 cards") rather than leaving it as an
      // unexplained remainder. Display ledger only -- the surplus cap still sees `net`.
      if (on && !ctx.noCardUnits) acc.cardShown += w * filtered * P.drawFilterValue;
      return net * card + filtered * P.drawFilterValue * card;
    }

    case "tuck_hand": {
      /* The card spent and (for the draw rider) the card drawn cancel exactly, which is
         why tuck-and-draw is the premium engine template. Only a tuck with a NET card
         cost draws down the card pool, so only that variant is capped. */
      const selfSustaining = !!(a.rider && a.rider.a === "draw");
      let riderCtx = ctx;
      if (selfSustaining) {
        riderCtx = { eggMult: ctx.eggMult, acc: acc, w: w,
                     accumulate: on, noCardUnits: true };
      }
      const rider = a.rider ? evAtom(a.rider, rr, hab, b, P, riderCtx) : 0;
      if (on && !selfSustaining) acc.tuckNet += w * a.n;
      return a.n * evGate("hand", rr, hab, P) * Math.max(0, tucked - card + rider);
    }

    case "tuck_deck":
      return a.n * a.p * tucked;

    case "lay_egg":
      if (a.tgt === "this") return a.n * P.eggFrictionThis * egg * ctx.eggMult;
      if (a.tgt === "any") return eggs(a.n, a.n * P.eggFrictionAny * egg);
      if (a.tgt.indexOf("nest:") === 0) {
        const p = evHasNest(a.tgt.slice(5), rr, P);
        return eggs(a.n * p, a.n * P.eggFrictionAny * egg * p);
      }
      return eggs(a.n, a.n * P.eggFrictionAny * egg);

    /* Near-dead in round 1, among the strongest powers in the game by round 4. */
    case "lay_each_nest": {
      const n = a.n * P.nBirds[rr] * evNestShare(a.nest, P);
      return eggs(n, n * P.eggFrictionAny * egg);
    }

    case "all_lay_nest": {
      const p = evHasNest(a.nest, rr, P);
      const mine = (a.n + a.extra) * P.eggFrictionAny * egg * p;
      const theirs = P.nOpponents * P.rho * a.n * egg;
      return eggs((a.n + a.extra) * p, mine) - theirs;
    }

    /* "Roll all dice not in birdfeeder." The success chance is derived per habitat AND
       per round in predator.py -- a forest power fires on a tray you just drained, but
       draining it to empty REFILLS it and leaves nothing to roll, so the two nearly
       cancel and the old flat forest bonus does not survive the derivation. */
    case "pred_dice": {
      const row = P.pPred[habKey][a.food];
      const p = row == null ? 0 : (typeof row === "number" ? row : row[rr]);
      if (a.payout === "cache") return p * cached;
      return food(p * 1, a.food, p * evFoodVal(a.food, rr, P));
    }

    case "draw_bonus":
      return a.nKeep * R.bonusDraw[rr];

    /* A turn substitute, not a free bird -- the bird still has to be paid for. All ten
       core birds with this power are WHITE (one-time), so the global cap below is inert
       for the base set; it is kept for correctness if a brown variant ever appears. */
    case "play_extra": {
      const pe = P.playExtra;
      const feas = pe.feas[rr];
      if (on) acc.playExtra += w * feas;
      return feas * (pe.face + pe.engine[rr]
                     - pe.foodCost * R.food[rr] - pe.eggCost[rr] * egg);
    }

    case "repeat_brown":
      return P.repeatBrownBest[rr] * P.repeatBrownP[rr];

    case "repeat_pred":
      return P.repeatPredBest[rr] * P.repeatPredP[rr];

    case "move_bird":
      return P.moveBirdValue * P.gates.rightmost[rr];

    /* An R1-only accelerator: dead once food is worth less than the egg it costs. */
    case "trade_egg_food": {
      const g = evGate("spareEgg", rr, hab, P);
      const vp = g * Math.max(0, a.nFood * evFoodVal(a.food, rr, P) - a.nEgg * egg);
      /* An unprofitable trade produces nothing: you simply decline to use the power, so
         no food reaches the row and cover must not count any. That makes the gain-side
         price load-bearing for this family -- at foodGain below ~0.5 the trade goes
         negative in every round and the bird loses its off-row credit along with its
         engine. Sensitivity noted in the design doc; it is the behaviour, not a bug. */
      if (vp <= 0) return 0;
      gated("spareEgg", g);
      eggsSpent(a.nEgg * g);
      return food(a.nFood * g, a.food, vp);
    }

    /* Killdeer / Franklin's Gull. The max(0, ...) is not a fudge: once the trade is bad
       you simply stop using the power, you do not lose points for owning the bird. */
    case "trade_egg_card": {
      const g = evGate("spareEgg", rr, hab, P);
      const vp = g * Math.max(0, a.nCard * card - a.nEgg * egg);
      if (vp <= 0) return 0;
      gated("spareEgg", g);
      eggsSpent(a.nEgg * g);
      return cards(a.nCard * g, vp);
    }

    case "discard_food_tuck":
      return evGate("spareFood", rr, hab, P)
             * Math.max(0, a.nCard * tucked - a.nFood * evFoodVal(a.food, rr, P));

    case "all_players": {
      if (a.cur === "card") {
        const vp = a.n * (1 - P.nOpponents * P.rho) * card;
        return cards(a.n, vp);
      }
      const unit = evFoodVal(a.food || "wild", rr, P);
      return food(a.n, a.food, a.n * (1 - P.nOpponents * P.rho) * unit);
    }

    /* A die from the feeder is whatever face you pick from what is showing. */
    case "gain_die":
      return food(a.n, "wild", a.n * R.food[rr]);

    case "gain_all_feeder": {
      const n = P.diePWmean * (P.dieP[a.food] || 0);
      return food(n, a.food, n * evFoodVal(a.food, rr, P));
    }

    case "each_player_die": {
      const mine = a.n * R.food[rr];
      return food(a.n, "wild", mine * (1 - P.nOpponents * P.rho));
    }

    case "trade_wild":
      return P.tradeWildValue;

    case "catchup": {
      const p = P.catchupP[rr];
      if (a.kind === "card") return cards(a.n * p, p * a.n * card);
      return food(a.n * p, "wild", p * a.n * R.food[rr]);
    }

    /* You keep the extra card, so you pick from a pool of players+1; each opponent takes
       one too. */
    case "draft": {
      const dp = P.drawTrayPremium;
      const tray = dp == null ? 1 : (typeof dp === "number" ? dp : dp[rr]);
      const vp = (tray - P.nOpponents * P.rho) * card;
      return cards(1, vp);
    }

    default:
      throw new Error("evScore: unknown atom '" + a.a + "'");
  }
}

/* Engine value for a bird sitting in a specific habitat, played at the start of `round`
   (1-4). */
/* `wantTrace` turns on an arithmetic log: every per-round engine row, every cap that
   trimmed something, and the consolidation split. It is OFF by default because the page
   scores all 180 birds x 4 rounds on every slider drag, and nobody needs 720 traces --
   only the one bird whose bubble was clicked. */
function evEngine(b, round, hab, P, wantTrace) {
  const r0 = round - 1;

  /* How many times this bird's power fires in each round, before any consolidation
     feedback. Brown birds fire on their habitat's action; pink on an opponent trigger;
     white exactly once, when played. */
  function baseWeights() {
    /* Whole activations. You take an action or you do not -- "2.4 forest actions" is an
       average over games, not something that happens at a table, and a power that fires
       2.4 times cannot be checked against anything. Rounding here rather than only in the
       display keeps the printed row honest: `2 firings x 3.00 VP` really is what the model
       added. It costs some resolution between habitats (grassland 1.1/1.4/1.6/2.1 becomes
       1/1/2/2), and that is the trade. */
    const w = [0, 0, 0, 0];
    if (b.color === "brown") {
      for (let rr = r0; rr < 4; rr++) w[rr] = Math.round(P.U[hab][rr]);
    } else if (b.color === "pink") {
      const T = P.pink[b.trigger];
      for (let rr = r0; rr < 4; rr++) w[rr] = Math.round(T[rr]);
    } else if (b.color === "white") {
      w[r0] = 1;
    }
    // color "none" -> all zeros. The six no-power birds are the model's zero point.
    return w;
  }

  /* One evaluation of the power across the remaining rounds, at the given per-round
     firing counts. Called twice: once to size how much of a row the bird can retire,
     then again with the freed actions folded back in as extra activations. */
  function runPass(weights, trace) {
    /* cardShown is a DISPLAY-ONLY twin of the card ledger: it tracks what the trace row
       should name as cards, which is not always what the surplus cap may count. A
       "draw 2, discard 1" filter is worth a fraction of a card but adds no volume to your
       hand, so it belongs in cardShown and nowhere else. Nothing numeric reads it. */
    const acc = { foodUnits: 0, foodVP: 0, cardUnits: 0, cardVP: 0,
                  crossFoodUnits: 0, crossFoodVP: 0, crossCardUnits: 0, crossCardVP: 0,
                  eggUnits: 0, eggVP: 0, tuckNet: 0, playExtra: 0, cardShown: 0,
                  rowGates: null };
    let vp = 0, activations = 0, eggsLaid = 0;

    /* Chronological egg-capacity blend. The bird arrives empty, so early firings fill it
       and later ones stop paying for the egg.

       The crowding-out discount is deliberately ZERO: if the slot would have been filled
       by your grassland action anyway, the power instead frees a fraction of a lay-eggs
       action, and since one egg is one VP, a freed slot is worth exactly 1.00 VP. The two
       channels are value-neutral substitutes. */
    const perFiring = evSelfEggs(b.atoms);
    /* Effective capacity, not the printed limit: eggs are spent on column fees and
       egg-discard powers as the game goes on, and a self-laying bird refills those slots
       for free. See EGG_RECYCLE in params.py. */
    let capacity = b.eggLimit + (P.eggRecycle ? P.eggRecycle[r0] : 0);

    for (let rr = r0; rr < 4; rr++) {
      const w = weights[rr];
      /* Snapshot BEFORE the egg-capacity block, which is where a self-layer's own eggs
         land -- taking it after would read a delta of zero for exactly the birds whose
         power is laying eggs on themselves. */
      const before = trace ? {
        card: acc.cardShown,
        food: acc.foodUnits + acc.crossFoodUnits,
        egg: acc.eggUnits + eggsLaid      // eggs on other birds AND on this one
      } : null;
      acc.rowGates = trace ? [] : null;
      if (!w || w <= 0) continue;
      activations += w;

      let frac = 0;
      if (perFiring > 0) {
        const want = w * perFiring;
        const allowed = Math.min(want, Math.max(capacity, 0));
        frac = want > 0 ? allowed / want : 0;
        capacity -= allowed;
        eggsLaid += allowed;
      }

      let roundVP = 0;
      const capNote = (perFiring > 0 && frac < 1)
        ? (frac <= 0 ? "egg limit full" : "egg limit " + Math.round(frac * 100) + "% covered")
        : null;
      /* Atoms that reported a display gate, counted so the trace only lifts one out when
         it covers the WHOLE row. Every trade bird in the core set is single-atom, so today
         this is always all-or-nothing; the count is what stops a future compound template
         from printing counts divided by a gate that only applied to one of its halves. */
      let gatedAtoms = 0;
      for (let j = 0; j < b.atoms.length; j++) {
        const a = b.atoms[j];
        const gBefore = acc.rowGates ? acc.rowGates.length : 0;
        if (perFiring > 0 && frac > 0 && frac < 1) {
          // Blend: part of this round's firings still have capacity, part do not.
          const withEgg = evAtom(a, rr, hab, b, P,
            { eggMult: 1, acc: acc, w: w * frac, accumulate: true });
          const without = evAtom(a, rr, hab, b, P,
            { eggMult: 0, acc: acc, w: w * (1 - frac), accumulate: true });
          roundVP += frac * withEgg + (1 - frac) * without;
        } else {
          roundVP += evAtom(a, rr, hab, b, P,
            { eggMult: frac >= 1 ? 1 : 0, acc: acc, w: w, accumulate: true });
        }
        if (acc.rowGates && acc.rowGates.length > gBefore) gatedAtoms++;
      }
      /* Exact in both directions: the round's contribution is the per-firing value times
         the firing count with nothing snapped, and `vp` is a plain sum of those. The figure
         the trace prints is the figure the model added. */
      const sub = w * roundVP;
      vp += sub;
      if (trace) {
        /* What the firing actually produced, per activation, so the row can name the
           resource rather than only its price. Read as the delta this round left in the
           accumulator, divided back out by the firing count. Compound powers (tuck AND
           draw, trade egg FOR food) list more than one, which is why the row's arithmetic
           stays `per-activation VP x firings` rather than pretending to be one product. */
        const gained = [];
        if (w > 0) {
          [["card", acc.cardShown - (before.card || 0)],
           ["food", acc.foodUnits + acc.crossFoodUnits - (before.food || 0)],
           ["egg", acc.eggUnits + eggsLaid - (before.egg || 0)]].forEach(function (g) {
            const n = g[1] / w;
            if (Math.abs(n) > 0.02) gained.push({ res: g[0], n: n });
          });
        }
        /* Only lift the gate out when ONE gate covers EVERY atom in the row. Two different
           gates, or one atom gated and another not, leaves no single factor to divide the
           counts by -- and guessing one would print arithmetic that does not multiply out,
           which is the exact failure this whole channel exists to remove. */
        const gs = acc.rowGates || [];
        const oneGate = (gs.length && gatedAtoms === b.atoms.length
          && gs.every(function (x) {
            return x.name === gs[0].name && Math.abs(x.p - gs[0].p) < 1e-12;
          })) ? gs[0] : null;
        trace.rows.push({
          round: rr + 1, firings: w, per: roundVP, sub: sub, note: capNote,
          gained: gained, gate: oneGate
        });
      }
    }

    /* There are no quantity ceilings any more. Generated food and cards used to be
       trimmed against what you could still spend, and the biggest play-extra / tuck
       engines were scaled down on top of that; both are gone. The per-round price decay
       is now the only thing that says a resource is worth less the later it arrives, so
       a bird's engine is credited in full at the price of the round it fires in. */
    if (trace) trace.scale = 1;

    return { vp: vp, acc: acc, activations: activations, eggsLaid: eggsLaid,
             eggsTotal: eggsLaid + acc.eggUnits, capScale: 1 };
  }

  /* ---- off-row production -----------------------------------------------------
     ONE mechanic, six combinations. Every row exists to supply one resource -- forest
     gives food, grassland gives eggs, wetland gives cards -- and a bird that hands you a
     resource from a row that does not normally produce it lets you stop serving that row.
     "Eggs in the forest", "food in the grassland", "cards in the forest" are all the same
     card, and all of them are strong for the same reason.

     Sized per resource by how much of the need the bird covers. The magnitudes differ, but
     for a DERIVED reason: what a freed turn earns depends on how its resource is priced
     against what it costs to acquire.

       food, cards  are priced at acquisition cost (foodVP is anchored to actionVP/yield),
                    so crediting the resource ALREADY pays for the turns saved. A freed turn
                    can only earn the difference between its new use and its old one.
       eggs         are priced at terminal value, 1.00, which is below acquisition cost --
                    and a fee-egg's terminal value is 0, because it always gets spent. So
                    the whole acquisition cost is saved. */
  /* Two passes: the first sizes how much of a row the bird can retire, the second is the
     scored run. They now use the SAME weights (the feedback loop that made the second one
     differ is gone), so the probe exists only to compute `cover` before the trace is
     collected. Kept separate because the probe must run untraced. */
  const base = baseWeights();
  const probe = runPass(base, null);
  const consolScale = (P.rowConsolScale == null ? 1 : P.rowConsolScale);
  const RES = ["food", "card", "egg"];
  const cover = {}, freedBy = {}, offRowVP = {};

  RES.forEach(function (res) {
    const inGrass = hab === "grassland";
    const off = res === "food" ? probe.acc.crossFoodUnits
      : res === "card" ? probe.acc.crossCardUnits
      : (inGrass ? 0 : probe.eggsTotal);
    const on = res === "food" ? probe.acc.foodUnits
      : res === "card" ? probe.acc.cardUnits
      : (inGrass ? probe.eggsTotal : 0);
    /* ONLY off-row supply counts. This term prices the action cubes the bird saves, not
       the resources it makes -- those are paid in full on the gain side. On-row output
       saves no cube by construction: a forest bird's food arrives on the forest turn you
       were taking anyway, so the turn is spent either way and the food is worth the food.
       `srw` is 0.00 for all three resources; it stays a parameter so the panel and saved
       parameter sets keep loading. See OFF_ROW_SAME_ROW_WEIGHT in params.py.

       The rest of the claim is about TIMING -- the resource arriving on a turn you were
       taking anyway -- so it needs supply you control. A pink power fires on an opponent's
       turn; you cannot plan a column payment around it. */
    const reliability = (P.offRowReliability || {})[b.color];
    const srw = typeof P.offRowSameRowWeight === "object"
      ? P.offRowSameRowWeight[res] : P.offRowSameRowWeight;
    const supply = (off + on * srw)
                   * (reliability == null ? 1 : reliability);
    const need = P.offRowNeed[res][r0];
    cover[res] = need > 0 ? Math.min(1, supply / need) : 0;
    freedBy[res] = [0, 0, 0, 0];
    offRowVP[res] = 0;
    if (cover[res] <= 1e-9) return;

    for (let rr = r0; rr < 4; rr++) {
      /* Turns that were serving this need. For food and cards that is the whole row --
         forest and wetland exist only to feed you. For eggs it is only the slice of
         grassland turns spent funding column fees; the rest of the grassland makes points
         directly and is never worth retiring. That asymmetry is why eggs-as-points can
         never buy tempo while eggs-as-currency can. */
      const serving = res === "egg"
        ? P.eggFeePerRound[rr] / P.eggsPerActionBase[rr]
        : P.U[P.nativeRow[res]][rr];
      const freed = cover[res] * serving;
      if (freed <= 1e-9) continue;
      freedBy[res][rr] = freed;

      // A freed turn is worth what a turn is worth -- the same price the bird is charged
      // for the turn it costs to play, flat. No netting against what the retired row was
      // producing: see the note on EGGS_PER_ACTION_BASE in params.py for why this is the
      // turn price and not the bare egg yield of a lay-eggs action.
      const newUse = P.resources.action[rr];
      offRowVP[res] += freed * newUse;
    }
    offRowVP[res] *= consolScale;
  });

  /* The trace prints one off-row row per round, summed across the three resources, so that
     sum is what the row has to equal. Nothing is snapped on the way to it. */
  const tempoByRound = [0, 0, 0, 0];
  for (let rr = r0; rr < 4; rr++) {
    let v = 0;
    RES.forEach(function (res) {
      if (freedBy[res][rr] > 1e-9) {
        v += freedBy[res][rr] * P.resources.action[rr];
      }
    });
    tempoByRound[rr] = v * consolScale;
  }
  let consolidation = 0;
  for (let rr = r0; rr < 4; rr++) consolidation += tempoByRound[rr];
  const retireFood = cover.food, retireCard = cover.card, retireEgg = cover.egg;

  /* The engine term is now exactly `activations x EV per activation`, and `activations`
     means the bird's base firing count -- nothing else.

     Freed turns used to be fed back in here as EXTRA activations, on the reasoning that a
     turn reallocated into the grassland re-triggers every brown bird sitting there. That
     is true at the table, but as an accounting term it was a positive feedback loop with
     no damping: production freed turns, freed turns bought activations, activations
     produced more, and the loop's output landed inside the engine line where no one could
     see it. Common Raven's 1.1 base grassland firings read as 2.04.

     The freed turn is now paid for once, in the off-row term, at the value of the
     lay-eggs action it becomes. The two terms no longer feed each other, which is the
     whole point of the split -- each is separately auditable. */
  const weights = base;

  const trace = wantTrace ? { rows: [], consol: [] } : null;
  const pass = runPass(weights, trace);
  let vp = pass.vp + consolidation;

  if (trace) {
    for (let rr = r0; rr < 4; rr++) {
      const parts = [];
      RES.forEach(function (res) {
        if (freedBy[res][rr] <= 1e-9) return;
        parts.push(freedBy[res][rr].toFixed(1) + " " + P.nativeRow[res]);
      });
      if (tempoByRound[rr] !== 0) {
        let saved = 0;
        RES.forEach(function (res) { saved += freedBy[res][rr]; });
        trace.consol.push({ round: rr + 1, vp: tempoByRound[rr],
                            saved: saved, freed: parts.join(" + ") });
      }
    }
  }

  return {
    vp: vp,
    /* The power's own output, with the off-row tempo it bought kept separate. The two
       are billed to the same block -- whichever block the power itself belongs to -- but
       they are different claims and the trace shows them as different lines. */
    engineOnly: pass.vp,
    activations: pass.activations,
    eggsLaid: pass.eggsLaid,
    consolidation: consolidation,
    offRowVP: offRowVP,
    cover: cover,
    eggTempo: offRowVP.egg,
    eggsTotal: pass.eggsTotal,
    retireFood: retireFood,
    retireCard: retireCard,
    freedActions: ["food", "card", "egg"].reduce(function (a, res) {
      return a + freedBy[res].reduce(function (x, y) { return x + y; }, 0);
    }, 0),
    foodUnits: pass.acc.foodUnits + pass.acc.crossFoodUnits,
    crossFoodUnits: pass.acc.crossFoodUnits,
    cardUnits: pass.acc.cardUnits + pass.acc.crossCardUnits,
    crossCardUnits: pass.acc.crossCardUnits,
    eggUnits: pass.acc.eggUnits,
    eggLimit: b.eggLimit,
    trace: trace
  };
}

/* The food cost is the number of pips printed on the card. Nothing else.

   REMOVED: `foodEff`, an effective-cost model in which two pips of the same printed cost
   were not the same cost -- the feeder serves seed and invertebrate off two die faces each
   and fish, fruit and rodent off one, so a rodent is harder to find than a seed, and
   because the feeder is only refilled when it drops to one die, needing THREE rodents was
   worse than three times as hard. It was derived in food_cost.py (now in attic/) and
   normalized so the 180 birds paid the same total as their printed costs, then blended
   against the printed figure by a FOOD_RESTRICT dial.

   Being normalized is exactly what made it expendable: it only ever moved cost BETWEEN
   birds, never the level, and the spread it moved was small enough that a 3-food bird paid
   2.90 instead of 3.00. What that bought in realism it took back at the popover, where the
   cost line had to read "3 food, but 2.90 to pay" -- a figure you cannot check against the
   card, attached to a correction too small to change an opinion. */
function evFoodUnits(b) {
  return b.foodCost;
}
function evFoodCost(b, rr, P) {
  return evFoodUnits(b) * P.resources.food[rr];
}

function evScore(b, round, P, wantTrace) {
  const r0 = round - 1;
  const R = P.resources;

  /* A multi-habitat bird picks the row it actually uses -- and because forest decays
     6.6x while grassland decays only 3.0x, the best habitat can legitimately SWITCH by
     round. Recompute per round rather than once.

     The row is chosen on the engine alone. It used to be chosen on engine + goal EV
     together, because three of the eight goal tiles counted birds or eggs BY HABITAT and
     so the goal term belonged inside the choice rather than bolted on after it. With the
     goal term gone there is nothing else in the comparison. */
  const habs = (b.hab && b.hab.length) ? b.hab : ["forest"];
  let best = null, bestHab = habs[0];
  for (let i = 0; i < habs.length; i++) {
    const e = evEngine(b, round, habs[i], P);
    if (best === null || e.vp > best.vp) { best = e; bestHab = habs[i]; }
  }

  /* Habitat choice is made on untraced runs (cheap); only the winner is re-scored with
     the trace on, so a click pays for one trace instead of three. */
  if (wantTrace) best = evEngine(b, round, bestHab, P, true);

  /* REMOVED: the habitat-flexibility premium, an omega x (habitats - 1) option value for
     multi-habitat birds. It was a fudge -- the real benefit of extra habitats is that the
     bird can sit in whichever row scores best, and the model already gets that for free by
     scoring every habitat and keeping the winner. Paying a second time for the option was
     double-counting a choice that has already been made. `playability` below still reports
     P(some column is open) for the modal; it is a readout, not a term. */
  const open = 1 - Math.pow(1 - P.gates.openColumn[r0], habs.length);

  /* Every VP figure below is exact -- a component price times what the bird actually
     brings -- so the blocks are plain sums of those and the total is a plain sum of the
     blocks. Nothing rounds, so there is nothing to reconcile.

     REMOVED: the two end-game scoring channels, bonus cards (bonusRaw x kHold/26) and
     end-of-round goals (goalRaw, per habitat and per round played). Both credited every
     bird with a share of a scoring track that depends on what the rest of your board and
     the rest of the table are doing, not on the card -- and between them they were worth
     ~2.1 VP of an average round-1 bird, most of it a near-flat pedestal that moved the
     level without separating the birds. What is left is only what the card itself buys:
     face value, egg capacity, its power, and the tempo the power earns. */

  /* Egg capacity: every slot this bird offers is worth whatever chance there is of an egg
     sitting in it when the game is scored, and an egg is exactly 1 VP. So a 4-egg bird in
     round 1 is 4 x 0.50 = 2.00, which is a sum you can do off the card.

     Slots the bird's OWN power fills are excluded. Those eggs are already paid for inside
     the power, and counting them again here would pay a self-laying bird twice for the
     same egg -- the one real double-count this reformulation could have introduced. */
  const freeSlots = Math.max(0, b.eggLimit - best.eggsLaid);
  const cap = freeSlots * P.eggFill[r0];

  const costAction = R.action[r0];
  const costFood = evFoodCost(b, r0, P);
  const costEgg = P.eggCost[r0] * R.egg[r0];

  /* ---- the three blocks ------------------------------------------------------
     A bird has exactly ONE power colour, so routing the power's value is a clean
     partition rather than a split: a white power resolves once, on the turn you play the
     bird, so it is part of what playing the bird BUYS. A brown or pink power is only
     ever worth what its firings are worth, so it belongs to the activate block. The
     off-row tempo a power earns follows the power into the same block -- a white bird
     that hands you three food off-row really does retire part of that row, and the turns
     it saves are bought with the play, not with an activation.

     `color === "none"` birds contribute zero either way; they fall into the activate
     block, which keeps the six no-power birds as the model's clean zero point. */
  const oneTime = b.color === "white";
  const playPower = oneTime ? best.engineOnly : 0;
  const playTempo = oneTime ? best.consolidation : 0;
  const actPower = oneTime ? 0 : best.engineOnly;
  const actTempo = oneTime ? 0 : best.consolidation;

  const playReward = b.vp + cap + playPower + playTempo;
  const activate = actPower + actTempo;
  const costToPlay = costAction + costFood + costEgg;

  const total = playReward + activate - costToPlay;

  return {
    total: total,
    parts: {
      /* Block sums. `playReward + activate - costToPlay === total` is the identity the
         verifier and browser_check assert over all 180 birds x 4 rounds. */
      playReward: playReward,
      activate: activate,
      costToPlay: costToPlay,
      oneTime: oneTime,
      blocks: {
        playReward: { face: b.vp, capacity: cap,
                      power: playPower, tempo: playTempo },
        activate:   { power: actPower, tempo: actTempo },
        costToPlay: { action: costAction, food: costFood, egg: costEgg }
      },
      face: b.vp,
      engine: best.vp,
      engineRaw: best.vp,
      capacity: cap,
      costAction: -costAction,
      costFood: -costFood,
      costEgg: -costEgg,
      habitat: bestHab,
      activations: best.activations,
      eggsLaid: best.eggsLaid,
      foodUnits: best.foodUnits,
      cardUnits: best.cardUnits,
      eggUnits: best.eggUnits,
      consolidation: best.consolidation,
      offRowVP: best.offRowVP,
      cover: best.cover,
      eggTempo: best.eggTempo,
      eggsTotal: best.eggsTotal,
      retireFood: best.retireFood,
      retireCard: best.retireCard,
      freedActions: best.freedActions,
      eggLimit: best.eggLimit,
      firings: best.firings,
      trace: best.trace,
      // the factors behind each cost line, so the popover can show the arithmetic
      foodUnitsPaid: evFoodUnits(b),
      foodPrice: R.food[r0],
      actionPrice: R.action[r0],
      // the factors behind the capacity line, so the popover can show the arithmetic
      // rather than a bare figure
      freeSlots: freeSlots,
      eggFill: P.eggFill[r0],
      eggCostUnits: P.eggCost[r0],
      eggPrice: R.egg[r0],
      habOptions: habs,
      playability: open
    }
  };
}

function evTier(total, P) {
  const t = P.tierThresholds;
  for (let i = 0; i < t.length; i++) if (total >= t[i][1]) return t[i][0];
  return "F";
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = { evScore: evScore, evTier: evTier, evEngine: evEngine,
                    evAtom: evAtom, evFoodUnits: evFoodUnits,
                    evQ: evQ, evDisplay: evDisplay, EV_STEP: EV_STEP };
}
