/* Headless browser check for the Ethan Rankings layer.

   Drives system Chrome over the DevTools protocol using Node's built-in WebSocket, so
   there is no puppeteer/playwright dependency to install. Unlocks the guide, switches to
   Ethan Rankings, steps through all four rounds, checks the values panel, opens a
   bird modal, and reports every console error and uncaught exception along the way.

   Usage:  node browser_check.js <password> [outdir]
*/
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const os = require("os");

const PW = process.argv[2];
const OUT = process.argv[3] || path.join(os.tmpdir(), "wingspan-shots");
const GUIDE = path.resolve(__dirname, "..", "wingspan-guide.html");
const PORT = 9333;
const GUIDE_URL = "file:///" + GUIDE.split("\\").join("/");
const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";

if (!PW) { console.error("usage: node browser_check.js <password> [outdir]"); process.exit(2); }
fs.mkdirSync(OUT, { recursive: true });

const problems = [];
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function getTargets() {
  const res = await fetch("http://127.0.0.1:" + PORT + "/json/list");
  return res.json();
}

function cdp(ws) {
  let id = 0;
  const pending = new Map();
  ws.addEventListener("message", ev => {
    const msg = JSON.parse(ev.data);
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject } = pending.get(msg.id);
      pending.delete(msg.id);
      msg.error ? reject(new Error(JSON.stringify(msg.error))) : resolve(msg.result);
      return;
    }
    if (msg.method === "Runtime.exceptionThrown") {
      const d = msg.params.exceptionDetails;
      problems.push("UNCAUGHT: " + (d.exception && d.exception.description || d.text));
    }
    if (msg.method === "Runtime.consoleAPICalled" && /error|warning/.test(msg.params.type)) {
      const txt = msg.params.args.map(a => a.value !== undefined ? a.value
        : (a.description || a.type)).join(" ");
      problems.push(msg.params.type.toUpperCase() + ": " + txt);
    }
  });
  return {
    send(method, params) {
      const mid = ++id;
      return new Promise((resolve, reject) => {
        pending.set(mid, { resolve, reject });
        ws.send(JSON.stringify({ id: mid, method, params: params || {} }));
      });
    }
  };
}

/* Evaluate an expression and return its JSON value. Throws on a thrown exception so a
   broken assertion inside the page surfaces here rather than being silently dropped. */
async function evaluate(c, expr, awaitPromise) {
  const r = await c.send("Runtime.evaluate", {
    expression: expr, returnByValue: true, awaitPromise: !!awaitPromise
  });
  if (r.exceptionDetails) {
    throw new Error("page threw: " + (r.exceptionDetails.exception
      && r.exceptionDetails.exception.description || r.exceptionDetails.text));
  }
  return r.result.value;
}

async function shot(c, name) {
  const r = await c.send("Page.captureScreenshot", { format: "png" });
  const p = path.join(OUT, name + ".png");
  fs.writeFileSync(p, Buffer.from(r.data, "base64"));
  return p;
}

(async () => {
  const chrome = spawn(CHROME, [
    "--headless=new", "--remote-debugging-port=" + PORT, "--disable-gpu",
    "--hide-scrollbars", "--window-size=1500,1400",
    "--no-first-run", "--no-default-browser-check",
    "--user-data-dir=" + path.join(os.tmpdir(), "wschrome" + Date.now()),
    // Start blank and navigate explicitly below, so there is exactly ONE page load and it
    // happens after Runtime.enable. Launching straight into the guide gave two loads and a
    // window where evaluations landed in a context navigation was about to discard.
    "about:blank"
  ], { stdio: "ignore" });

  try {
    let targets = [];
    for (let i = 0; i < 60 && !targets.length; i++) {
      await sleep(500);
      try { targets = (await getTargets()).filter(t => t.type === "page" && t.webSocketDebuggerUrl); }
      catch (e) { /* not up yet */ }
    }
    if (!targets.length) throw new Error("Chrome did not expose a debuggable page");

    const ws = new WebSocket(targets[0].webSocketDebuggerUrl);
    await new Promise((res, rej) => {
      ws.addEventListener("open", res);
      ws.addEventListener("error", () => rej(new Error("ws failed")));
    });
    const c = cdp(ws);
    await c.send("Runtime.enable");
    await c.send("Page.enable");
    // Navigate only AFTER Runtime.enable, so a top-level error during script evaluation
    // is captured. Such an error aborts the rest of the script -- including the gate's
    // submit handler -- and otherwise presents only as "BIRDS never loaded".
    await c.send("Page.navigate", { url: GUIDE_URL });

    /* Wait for the SCRIPT to finish evaluating, not just for the gate markup to exist.
       #gatePw is in the DOM the moment the parser reaches it, but the gate's submit
       listener is registered by an IIFE at the very end of a 7.4 MB script. Dispatching a
       synthetic submit inside that window silently does nothing, which showed up only as
       an intermittent "BIRDS never loaded". `unlock` is declared immediately before that
       IIFE, so once it exists the listener is attached. */
    let ready = false;
    for (let i = 0; i < 60; i++) {
      ready = await evaluate(c, "typeof unlock === 'function'"
        + " && !!document.getElementById('gatePw')");
      if (ready) break;
      await sleep(500);
    }
    if (!ready) throw new Error("the page script never finished evaluating");

    console.log("unlocking...");
    await evaluate(c,
      "(()=>{const i=document.getElementById('gatePw');i.value=" + JSON.stringify(PW) + ";"
      + "document.getElementById('gateForm')"
      + ".dispatchEvent(new Event('submit',{cancelable:true,bubbles:true}));return true})()");

    let ok = false;
    for (let i = 0; i < 90; i++) {
      await sleep(1000);
      ok = await evaluate(c,
        "(typeof BIRDS!=='undefined') && !!BIRDS && !!BIRDS.length");
      if (ok) break;
      const wrongPw = await evaluate(c,
        "(()=>{const e=document.getElementById('gateErr');return !!e && !e.hidden;})()");
      if (wrongPw) throw new Error("the guide rejected that password");
    }
    if (!ok) {
      const globals = await evaluate(c, "JSON.stringify({"
        + "EV_BIRDS: typeof EV_BIRDS, evScore: typeof evScore, evOf: typeof evOf,"
        + "state: typeof state, initApp: typeof initApp, unlock: typeof unlock,"
        + "buildEvPanel: typeof buildEvPanel})");
      console.log("globals after load: " + globals);
      throw new Error("BIRDS never loaded -- see the exception above, or a bad password");
    }
    console.log("unlocked: " + (await evaluate(c, "BIRDS.length")) + " birds");

    // ---- the scoring layer is present and agrees with the node-side model
    const wired = await evaluate(c, "JSON.stringify({"
      + "specs: (typeof EV_BIRDS!=='undefined') && EV_BIRDS.length,"
      + "params: typeof EV_PARAMS!=='undefined',"
      + "score: typeof evScore==='function',"
      + "toggle: !!document.getElementById('rkEthan'),"
      + "rounds: document.querySelectorAll('#roundPick button').length,"
      + "panel: !!document.getElementById('evPanel')})");
    console.log("wiring: " + wired);
    const w = JSON.parse(wired);
    if (w.specs !== 180) problems.push("EV_BIRDS is " + w.specs + ", expected 180");
    if (!w.params || !w.score || !w.toggle || !w.panel || w.rounds !== 4) {
      problems.push("wiring incomplete: " + wired);
    }

    // ---- every bird must join the spec table by id
    const unjoined = await evaluate(c,
      "BIRDS.filter(b=>!EV_SPEC.has(b.id)).map(b=>b.name).join(', ')");
    if (unjoined) problems.push("birds with no EV spec: " + unjoined);
    else console.log("join: all 180 birds matched a spec by id");

    await shot(c, "01-early-game");

    // ---- switch to Ethan Rankings and walk the rounds
    await evaluate(c, "setRanking('ethan')");
    await sleep(400);
    for (const r of [1, 2, 3, 4]) {
      await evaluate(c, "setRound(" + r + ")");
      await sleep(350);
      const info = await evaluate(c, "JSON.stringify((()=>{"
        + "const t={};BIRDS.forEach(b=>{const k=tierOf(b);t[k]=(t[k]||0)+1;});"
        + "const top=BIRDS.slice().sort((x,y)=>evOf(y).total-evOf(x).total).slice(0,3)"
        + ".map(b=>b.name+' '+fmtEV(evOf(b).total));"
        + "return {round:state.round,tiers:t,top:top,"
        + "badge:document.querySelector('#gallery .tiertag').textContent,"
        + "pill:(document.querySelector('#gallery .evtag')||{}).textContent||null,"
        + "cards:document.querySelectorAll('#gallery .cardwrap').length};})())");
      console.log("R" + r + ": " + info);
      const d = JSON.parse(info);
      if (!d.pill) problems.push("R" + r + ": no EV score pill rendered on the cards");
      if (!d.cards) problems.push("R" + r + ": no cards rendered");
      await shot(c, "0" + (r + 1) + "-ethan-round" + r);
    }

    // ---- tier counts must actually differ between rounds (fixed thresholds)
    const shifts = await evaluate(c, "JSON.stringify([1,2,3,4].map(r=>{"
      + "setRound(r);const t={};BIRDS.forEach(b=>{const k=tierOf(b);t[k]=(t[k]||0)+1;});return t;}))");
    const uniq = new Set(JSON.parse(shifts).map(o => JSON.stringify(o)));
    if (uniq.size !== 4) problems.push("tier distribution did not change across all 4 rounds");
    else console.log("tier counts shift across all four rounds");

    /* ---- the values panel renders, read-only -------------------------------
       The sliders are gone: every number on this panel is now either derived or pinned by
       rule, and a control you can drag implies the value is a matter of opinion. So the
       check is no longer "does dragging move the ranking" but "does the table show the
       right column, and is there really nothing left to drag". */
    await evaluate(c, "setRound(1)");
    await sleep(200);
    const panel = await evaluate(c, "(()=>{"
      + "const el=document.getElementById('evPanel');"
      + "const inputs=el.querySelectorAll('input,button.evreset').length;"
      + "const rows=el.querySelectorAll('table.evvals tr').length;"
      + "const now=[...el.querySelectorAll('td.evnow')].map(t=>t.textContent);"
      + "const notQ=now.filter(t=>{const n=parseFloat(t);"
      + "return !isFinite(n)||Math.abs(n*4-Math.round(n*4))>1e-9;});"
      + "return JSON.stringify({inputs:inputs,rows:rows,shown:now.length,notQ:notQ});})()");
    console.log("values panel: " + panel);
    const pn = JSON.parse(panel);
    if (pn.inputs !== 0) problems.push("the values panel still has " + pn.inputs
      + " controls on it; it is supposed to be read-only");
    if (pn.rows < 8) problems.push("values panel rendered only " + pn.rows + " rows");
    if (!pn.shown) problems.push("values panel does not mark the round in use");
    if (pn.notQ.length) problems.push("values panel shows non-quarter figures: "
      + pn.notQ.join(", "));
    await shot(c, "06-values-panel");

    /* ---- the score bubble opens a line-by-line breakdown ----------------------
       The bubble sits OUTSIDE the card's [data-i] click target, so it needs its own
       handler; this check exists because a silently inert bubble looks identical to a
       working one in a screenshot. */
    await evaluate(c, "setRound(1)");
    await sleep(300);
    const pop = await evaluate(c, "(()=>{"
      + "const b=document.querySelector('#gallery .evtag');"
      + "if(!b) return JSON.stringify({err:'no bubble found'});"
      + "const br=b.getBoundingClientRect();"
      + "if(br.top>innerHeight||br.bottom<0)"
      + " return JSON.stringify({err:'the test bubble is off screen; grow --window-size'});"
      + "b.click();"
      + "if(!document.getElementById('evPop'))"
      + " return JSON.stringify({err:'click did not open a popover'});"
      + "const el=document.getElementById('evPop');"
      + "if(!el) return JSON.stringify({err:'click did not open a popover'});"
      + "const rows=[...el.querySelectorAll('.evpop-t tr')].map(r=>["
      + "r.className,(r.querySelector('td.l')||{}).textContent,"
      + "(r.querySelector('td.v')||{}).textContent]);"
      + "const tot=el.querySelector('.evpop-t tr.tot td.v').textContent;"
      + "const r=el.getBoundingClientRect();"
      + "const head=el.querySelector('.evpop-tot').textContent;"
      + "const nums=[...el.querySelectorAll('.evpop-t td.v')].map(x=>x.textContent.trim())"
      + ".filter(x=>x&&x!=='—');"
      // Only the COMPONENT prices are quarters now, so the popover is checked for being
      // printable arithmetic -- every cell a number at two decimals -- not for quarters.
      + "const notQ=nums.filter(x=>!/^[+−]?\\d+\\.\\d\\d$/.test(x));"
      + "const desc=[...el.querySelectorAll('.evpop-t td.d')]"
      + ".map(x=>x.textContent.trim()).filter(Boolean);"
      + "const badDec=[],badWord=[];"
      + "desc.forEach(d=>{"
      + "(d.match(/\\d+(?:\\.\\d+)?/g)||[]).forEach(n=>{"
      + "if(!/^\\d+\\.\\d\\d$/.test(n))badDec.push(d);});"
      + "(d.match(/\\d+\\.\\d\\d(?!\\d)[\\u0020]*(?:[^\\u0020]|$)/g)||[])"
      + ".forEach(m=>{const c=m.slice(-1);if(!/[A-Za-z—]/.test(c)&&c!=='')badWord.push(d);});"
      + "});"
      + "return JSON.stringify({rows:rows.length,total:tot,head:head,notQ:notQ.slice(0,3),"
      + "badDec:[...new Set(badDec)].slice(0,3),badWord:[...new Set(badWord)].slice(0,3),"
      + "pill:b.textContent,"
      + "onscreen:r.top>=0&&r.left>=0&&r.right<=innerWidth+1&&r.bottom<=innerHeight+1,"
      + "labels:rows.map(x=>x[1]).filter(Boolean)});})()");
    console.log("bubble popover: " + pop);
    const pv = JSON.parse(pop);
    if (pv.err) problems.push("score bubble: " + pv.err);
    else {
      /* The bubble and the popover total are the SAME number rendered two ways -- trailing
         zeros dropped on the pill, two fixed decimals in the column -- so this is an exact
         check rather than the 0.1 VP tolerance it used to need. */
      const pillN = parseFloat(pv.pill.replace("−", "-").replace("+", ""));
      const totN = parseFloat(pv.total.replace("−", "-").replace("+", ""));
      // The header carries the total too, because a long breakdown scrolls; it drifted
      // out of sync with the column once already, so it is checked rather than trusted.
      if (pv.head.trim() !== pv.total.trim()) {
        problems.push("popover header says " + pv.head + " but the column totals " + pv.total);
      }
      if (pv.notQ.length) {
        problems.push("popover prints figures that are not two-decimal numbers: "
          + pv.notQ.join(", "));
      }
      if (pv.badDec && pv.badDec.length) {
        problems.push("breakdown arithmetic prints a number that is not at two "
          + "decimals: " + pv.badDec.join(" | "));
      }
      if (pv.badWord && pv.badWord.length) {
        problems.push("breakdown arithmetic prints a number with no word saying "
          + "what it is: " + pv.badWord.join(" | "));
      }
      if (!(Math.abs(pillN - totN) < 1e-9)) {
        problems.push("bubble says " + pv.pill + " but the breakdown totals " + pv.total);
      }
      if (pv.rows < 4) problems.push("breakdown has only " + pv.rows + " rows");
      if (!pv.onscreen) problems.push("popover rendered outside the viewport");
      // The three block headers must be present by name -- if a block stops rendering,
      // its rows silently vanish from the breakdown while the total still reconciles.
      const need = ["Play reward", "Cost to play", "The turn", "Total"];
      need.forEach(function (n) {
        if (pv.labels.indexOf(n) < 0) problems.push("breakdown is missing a '" + n + "' row");
      });
      console.log("   rows: " + pv.labels.join(" | "));
    }

    // The rows must actually add up to the total, not merely be displayed near it.
    const traceSums = await evaluate(c, "(()=>{"
      + "const P=evParams();const bad=[];"
      + "EV_BIRDS.forEach(s=>{for(let r=1;r<=4;r++){"
      + "const x=evScore(s,r,P,true),p=x.parts,t=p.trace;"
      + "const eng=t.rows.reduce((a,q)=>a+q.sub,0);"
      + "const con=t.consol.reduce((a,q)=>a+q.vp,0);"

      /* The power's own value and the off-row tempo it bought land in ONE block -- play
         for a white bird, activate for brown and pink -- so the trace rows reconcile
         against that block's power+tempo pair. Nothing is deducted between the two any
         more: with the caps gone, the engine rows ARE the block's power. */
      + "const blk=p.oneTime?p.blocks.playReward:p.blocks.activate;"
      + "if(Math.abs(eng-blk.power)>1e-9)bad.push(s.name+' R'+r+' power');"
      + "if(Math.abs(con-blk.tempo)>1e-9)bad.push(s.name+' R'+r+' tempo');"
      + "}});return JSON.stringify(bad.slice(0,5));})()");
    if (JSON.parse(traceSums).length) {
      problems.push("trace rows do not reconcile with the score: " + traceSums);
    } else {
      console.log("   trace reconciles EXACTLY for all 180 birds x 4 rounds "
        + "(engine rows == block power; off-row rows == block tempo)");
    }
    await shot(c, "10-bubble-breakdown");

    // Escape must dismiss it, and a second click on the same bubble must toggle it shut.
    const dismiss = await evaluate(c, "(()=>{"
      + "document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}));"
      + "const afterEsc=!!document.getElementById('evPop');"
      + "const b=document.querySelector('#gallery .evtag');"
      + "b.click();const opened=!!document.getElementById('evPop');"
      + "b.click();const toggled=!!document.getElementById('evPop');"
      + "return JSON.stringify({afterEsc:afterEsc,opened:opened,toggled:toggled});})()");
    console.log("dismiss behaviour: " + dismiss);
    const dv = JSON.parse(dismiss);
    if (dv.afterEsc) problems.push("Escape did not close the popover");
    if (!dv.opened) problems.push("bubble did not reopen after Escape");
    if (dv.toggled) problems.push("clicking the same bubble again did not close it");

    // ---- modal breakdown, and its parts must sum to the total
    await evaluate(c, "openModal(BIRDS.indexOf("
      + "BIRDS.slice().sort((x,y)=>evOf(y).total-evOf(x).total)[0]))");
    await sleep(400);
    const modal = await evaluate(c, "JSON.stringify({"
      + "hasBreakdown: !!document.querySelector('.evbreak'),"
      + "rows: document.querySelectorAll('.evbreak tr').length,"
      + "total: (document.querySelector('.evbreak .evtot td:nth-child(2)')||{}).textContent})");
    console.log("modal: " + modal);
    if (!JSON.parse(modal).hasBreakdown) problems.push("modal shows no EV breakdown");
    await shot(c, "07-modal-breakdown");
    await evaluate(c, "closeModal()");

    const sums = await evaluate(c, "JSON.stringify((()=>{const bad=[];"
      + "EV_BIRDS.forEach(s=>{for(let r=1;r<=4;r++){const x=evScore(s,r,evParams());const p=x.parts;"
      // The identity the whole model is stated in, checked over all 720 cells: each
      // block equals the sum of its own named lines, and the three reconstruct the total.
      + "const k=p.blocks,S=o=>Object.keys(o).reduce((a,q)=>a+o[q],0);"
      + "if(Math.abs(S(k.playReward)-p.playReward)>1e-9)bad.push(s.name+' R'+r+' play');"
      + "if(Math.abs(S(k.activate)-p.activate)>1e-9)bad.push(s.name+' R'+r+' activate');"
      + "if(Math.abs(S(k.costToPlay)-p.costToPlay)>1e-9)bad.push(s.name+' R'+r+' cost');"
      + "const sum=p.playReward+p.activate-p.costToPlay;"
      + "if(Math.abs(sum-x.total)>1e-9)bad.push(s.name+' R'+r);"
      /* And the same identity again on the DISPLAYED numbers, in the page rather than in
         node -- verify.js proves the display layer is sound, this proves the page is
         actually using it. A regression here means the popover is printing figures that
         do not add up, which is the thing the exact-sums rule exists to prevent. */
      + "const D=evDisplay(x);"
      + "['playReward','activate','costToPlay'].forEach(bk=>{"
      + "const L=Object.keys(D.lines[bk]).map(q=>D.lines[bk][q]);"
      + "if(Math.abs(L.reduce((a,q)=>a+q,0)-D[bk])>1e-9)bad.push(s.name+' R'+r+' q:'+bk);});"
      + "if(Math.abs(D.playReward+D.activate-D.costToPlay-D.total)>1e-9)"
      + "bad.push(s.name+' R'+r+' q:total');}});"
      + "return bad.slice(0,5);})())");
    if (JSON.parse(sums).length) problems.push("breakdown parts do not sum to total: " + sums);
    else console.log("play + activate - cost reconstructs the total, in the model and "
      + "again in the numbers the page prints, for all 180 birds x 4 rounds");

    // ---- tier-list view and the early ranking must both still render
    await evaluate(c, "document.getElementById('viewTier').click()");
    await sleep(500);
    await shot(c, "08-ethan-tierview");
    await evaluate(c, "setRanking('early');document.getElementById('viewGallery').click()");
    await sleep(500);
    const backOk = await evaluate(c, "JSON.stringify({"
      + "badge:document.querySelector('#gallery .tiertag').textContent,"
      + "pill:!!document.querySelector('#gallery .evtag'),"
      + "panelHidden:document.getElementById('evPanel').hidden,"
      + "roundHidden:document.getElementById('roundPick').hidden,"
      + "cards:document.querySelectorAll('#gallery .cardwrap').length})");
    console.log("back to Tuck and Cache: " + backOk);
    const bk = JSON.parse(backOk);
    if (bk.pill) problems.push("EV pill still shown in the gallery under the early ranking");
    if (!bk.panelHidden) problems.push("resource panel still visible under the early ranking");
    if (!bk.roundHidden) problems.push("round selector still visible under the early ranking");
    await shot(c, "09-back-to-early");

  } catch (err) {
    problems.push("FATAL: " + err.message);
  } finally {
    try { chrome.kill(); } catch (e) { /* already gone */ }
  }

  console.log("");
  console.log("screenshots -> " + OUT);
  if (problems.length) {
    console.log("PROBLEMS (" + problems.length + "):");
    problems.forEach(p => console.log("  x " + p));
    process.exit(1);
  }
  console.log("BROWSER CHECK PASSED");
})();
