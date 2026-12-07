// Timeline engine for the browser: the same rules as src/timeline_repair/paradox_types.py
// (kinds of paradox, loop policy, double presence) and an EXACT repair by branch and bound.
// Checked against the Python solver by tests/test_viewer_engine.py (node must be installed).
//
// A timeline here is {events:[{id,year,place,people,active,drop}], links:[{from,to,travel,active,cut}],
// rules:[{p,q}]}; drop / cut is the price of the repair, or null when the repair is not permitted.

(function (root) {
  "use strict";

  // ---------- timeline notation (.timeline) ----------
  function parseNotation(text) {
    const events = new Map(), links = [], rules = [], dropPrice = new Map(), cutPrice = new Map();
    const lines = text.split(/\r?\n/);
    for (let i = 0; i < lines.length; i++) {
      const line = lines[i].split("#")[0].trim();
      if (!line) continue;
      let m;
      if ((m = line.match(/^@(-?\d+)\s+([\w.-]+)\s*(?:\|\s*([^|]*?)\s*(?:\|\s*(.*))?)?$/))) {
        events.set(m[2], { id: m[2], year: parseInt(m[1], 10), place: m[3] || "unknown",
          people: (m[4] || "").split(",").map(s => s.trim()).filter(Boolean), active: true, drop: null });
      } else if ((m = line.match(/^price\s+(?:drop\s+([\w.-]+)|cut\s+([\w.-]+)\s*(=>|~>)\s*([\w.-]+))\s+([\d.]+)$/i))) {
        const price = parseFloat(m[5]);
        if (m[1]) dropPrice.set(m[1], price); else cutPrice.set(m[2] + "|" + m[4], price);
      } else if ((m = line.match(/^([\w.-]+)\s*(=>|~>|!!)\s*([\w.-]+)$/))) {
        if (m[2] === "!!") rules.push({ p: m[1], q: m[3] });
        else links.push({ from: m[1], to: m[3], travel: m[2] === "~>", active: true, cut: null });
      } else {
        throw new Error(`line ${i + 1}: cannot read '${lines[i].trim()}'`);
      }
    }
    const used = [];
    links.forEach(l => used.push(l.from, l.to));
    rules.forEach(r => used.push(r.p, r.q));
    dropPrice.forEach((_, k) => used.push(k));
    cutPrice.forEach((_, k) => used.push(...k.split("|")));
    for (const x of used) if (!events.has(x)) throw new Error(`event '${x}' is used but never declared with '@<year> ${x}'`);
    dropPrice.forEach((p, k) => { events.get(k).drop = p; });
    links.forEach(l => { const k = l.from + "|" + l.to; if (cutPrice.has(k)) l.cut = cutPrice.get(k); });
    return { events: [...events.values()], links, rules };
  }

  // ---------- helpers ----------
  function view(tl, dropped, cut) {
    const ev = new Map(tl.events.filter(e => e.active && !dropped.has(e.id)).map(e => [e.id, e]));
    const links = tl.links.filter((l, i) => l.active && !cut.has(i) && ev.has(l.from) && ev.has(l.to));
    return { ev, links };
  }

  function tarjan(nodes, adj) {           // iterative Tarjan: returns list of components
    let counter = 0;
    const index = new Map(), low = new Map(), onStack = new Set(), stack = [], comps = [];
    for (const root of nodes) {
      if (index.has(root)) continue;
      const work = [[root, 0]];
      index.set(root, counter); low.set(root, counter); counter++; stack.push(root); onStack.add(root);
      while (work.length) {
        const top = work[work.length - 1], v = top[0], succ = adj.get(v) || [];
        if (top[1] < succ.length) {
          const w = succ[top[1]++];
          if (!index.has(w)) {
            index.set(w, counter); low.set(w, counter); counter++; stack.push(w); onStack.add(w); work.push([w, 0]);
          } else if (onStack.has(w)) low.set(v, Math.min(low.get(v), index.get(w)));
        } else {
          work.pop();
          if (work.length) { const u = work[work.length - 1][0]; low.set(u, Math.min(low.get(u), low.get(v))); }
          if (low.get(v) === index.get(v)) {
            const comp = []; let w;
            do { w = stack.pop(); onStack.delete(w); comp.push(w); } while (w !== v);
            comps.push(comp);
          }
        }
      }
    }
    return comps;
  }

  function adjacency(nodes, edges) {
    const adj = new Map(nodes.map(n => [n, []]));
    edges.forEach(([u, v]) => adj.get(u).push(v));
    return adj;
  }

  function hasCycle(nodes, edges) {
    const adj = adjacency(nodes, edges);
    return tarjan(nodes, adj).some(c => c.length > 1 || (adj.get(c[0]) || []).includes(c[0]));
  }

  function shortestPath(adj, s, t) {      // BFS, returns node list or null
    const prev = new Map([[s, null]]), q = [s];
    while (q.length) {
      const v = q.shift();
      if (v === t) { const path = []; let x = t; while (x !== null) { path.push(x); x = prev.get(x); } return path.reverse(); }
      for (const w of adj.get(v) || []) if (!prev.has(w)) { prev.set(w, v); q.push(w); }
    }
    return null;
  }

  function doublePresence(ev) {
    const byPerson = new Map(), out = [];
    for (const e of ev.values()) for (const p of e.people || []) {
      if (!byPerson.has(p)) byPerson.set(p, []);
      byPerson.get(p).push(e);
    }
    for (const [person, list] of byPerson) {
      list.sort((a, b) => a.year - b.year || String(a.id).localeCompare(String(b.id)));
      for (let i = 0; i < list.length; i++) for (let j = i + 1; j < list.length; j++) {
        if (list[j].year - list[i].year > 0) break;
        if (list[i].place !== list[j].place) out.push({ person, a: list[i], b: list[j] });
      }
    }
    return out;
  }

  // ---------- kinds of paradox ----------
  function classify(tl, policy, dropped = new Set(), cut = new Set()) {
    const { ev, links } = view(tl, dropped, cut);
    const nodes = [...ev.keys()], findings = [], allowed = [];
    const adj = adjacency(nodes, links.map(l => [l.from, l.to]));
    const linkOf = new Map(links.map(l => [l.from + "|" + l.to, l]));
    for (const comp of tarjan(nodes, adj)) {
      const set = new Set(comp);
      const inner = links.filter(l => set.has(l.from) && set.has(l.to));
      if (!inner.length) continue;
      const ordinary = inner.filter(l => !l.travel);
      const backward = inner.filter(l => ev.get(l.to).year <= ev.get(l.from).year);
      backward.sort((a, b) => (ev.get(b.from).year - ev.get(b.to).year) - (ev.get(a.from).year - ev.get(a.to).year)
        || (b.travel - a.travel));
      const resp = backward[0];
      const sub = adjacency(comp, inner.map(l => [l.from, l.to]));
      const loop = shortestPath(sub, resp.to, resp.from).concat([resp.to]);
      const item = { events: comp.slice().sort(), loop, responsible: [resp.from, resp.to] };
      const travelEdges = inner.filter(l => l.travel);
      if (!travelEdges.length || hasCycle(comp, ordinary.map(l => [l.from, l.to]))) {
        findings.push({ ...item, kind: "ordinary causal loop",
          explanation: "ordinary causes only: an event would precede itself with no time travel involved" });
      } else {
        const f = { ...item, kind: "time-travel causal loop",
          explanation: "the loop is closed by a time travel: these events are their own cause" };
        (policy === "allow-consistent-loops" ? allowed : findings).push(f);
      }
    }
    for (const l of links) if (!l.travel && ev.get(l.from).year > ev.get(l.to).year) {
      findings.push({ kind: "chronology violation", events: [l.from, l.to], responsible: [l.from, l.to],
        explanation: `the effect (${ev.get(l.to).year}) happens before its cause (${ev.get(l.from).year})` });
    }
    for (const r of tl.rules) if (ev.has(r.p) && ev.has(r.q)) {
      const chain = shortestPath(adj, r.q, r.p);
      findings.push({ kind: chain ? "grandfather paradox" : "rule conflict", events: [r.p, r.q], chain,
        explanation: chain ? `${r.p} rules out ${r.q}, yet ${r.q} is among the causes of ${r.p}`
                           : `${r.p} rules out ${r.q}, but both still happen` });
    }
    for (const c of doublePresence(ev)) {
      findings.push({ kind: "double presence", events: [c.a.id, c.b.id],
        explanation: `${c.person} would be in ${c.a.place} and in ${c.b.place} in ${c.a.year}` });
    }
    return { consistent: findings.length === 0, findings, allowed };
  }

  // ---------- exact repair: branch and bound on the first unresolved finding ----------
  // Every repair must fix the first finding, so branching over its permitted fixes
  // (cheapest first) and pruning by the best price found so far is exact.
  function fixesForFirstFinding(tl, policy, dropped, cut) {
    const { ev, links } = view(tl, dropped, cut);
    const idx = new Map(tl.links.map((l, i) => [l, i]));
    const dropFix = id => { const e = ev.get(id); return e && e.drop != null ? [{ type: "drop", id, price: e.drop }] : []; };
    const cutFix = l => (l.cut != null ? [{ type: "cut", i: idx.get(l), price: l.cut }] : []);
    for (const r of tl.rules) if (ev.has(r.p) && ev.has(r.q)) return [...dropFix(r.p), ...dropFix(r.q)];
    for (const l of links) if (!l.travel && ev.get(l.from).year > ev.get(l.to).year)
      return [...cutFix(l), ...dropFix(l.from), ...dropFix(l.to)];
    const dp = doublePresence(ev);
    if (dp.length) return [...dropFix(dp[0].a.id), ...dropFix(dp[0].b.id)];
    // a loop: under allow-consistent-loops only loops without a time travel count
    const loopLinks = policy === "allow-consistent-loops" ? links.filter(l => !l.travel) : links;
    const nodes = [...ev.keys()], adj = adjacency(nodes, loopLinks.map(l => [l.from, l.to]));
    let best = null;
    for (const comp of tarjan(nodes, adj)) {
      const set = new Set(comp);
      const inner = loopLinks.filter(l => set.has(l.from) && set.has(l.to));
      if (!inner.length) continue;
      const sub = adjacency(comp, inner.map(l => [l.from, l.to]));
      for (const l of inner) {                       // shortest loop through each link
        const path = shortestPath(sub, l.to, l.from);
        if (path && (!best || path.length < best.length)) best = path;
      }
    }
    if (!best) return null;                          // no finding left: consistent
    const fixes = [];
    for (let i = 0; i < best.length; i++) {
      fixes.push(...dropFix(best[i]));
      const u = best[i], v = best[(i + 1) % best.length];
      const l = loopLinks.find(x => x.from === u && x.to === v);
      fixes.push(...cutFix(l));
    }
    return fixes;
  }

  function repair(tl, policy, nodeLimit = 200000) {
    let bestPrice = Infinity, bestSet = null, nodes = 0, complete = true;
    function search(dropped, cut, price) {
      if (price >= bestPrice - 1e-9) return;
      if (++nodes > nodeLimit) { complete = false; return; }
      const fixes = fixesForFirstFinding(tl, policy, dropped, cut);
      if (fixes === null) { bestPrice = price; bestSet = { dropped: [...dropped], cut: [...cut] }; return; }
      fixes.sort((a, b) => a.price - b.price);
      for (const f of fixes) {
        if (f.type === "drop") { dropped.add(f.id); search(dropped, cut, price + f.price); dropped.delete(f.id); }
        else { cut.add(f.i); search(dropped, cut, price + f.price); cut.delete(f.i); }
      }
    }
    search(new Set(), new Set(), 0);
    if (!bestSet) return { found: false, proven: complete, nodes };
    return { found: true, price: bestPrice, proven: complete, nodes,
             dropped: bestSet.dropped.sort(), cut: bestSet.cut.map(i => [tl.links[i].from, tl.links[i].to]) };
  }

  const api = { parseNotation, classify, repair };
  if (typeof module !== "undefined" && module.exports) module.exports = api; else root.TimelineEngine = api;
})(typeof window !== "undefined" ? window : globalThis);
