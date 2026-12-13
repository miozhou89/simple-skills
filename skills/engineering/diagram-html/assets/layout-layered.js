function layoutLayered(graph, opts = {}) {
  const TB = (opts.direction || graph.direction || 'TB') === 'TB';
  const NW = opts.nodeW || 180, NH = opts.nodeH || 58;
  const size = TB ? NH : NW, cross = TB ? NW : NH;
  const GAP = TB ? 78 : 90, ADV = size + GAP, CROSS = cross + (TB ? 34 : 26);
  // A return edge into layer zero needs half a gap above the first node.
  const PAD = GAP / 2 + 20;
  const nodes = graph.nodes.map(({id, label, sub, kind}) => ({id, label, sub, kind, w:NW, h:NH}));
  const byId = new Map(nodes.map(n => [n.id, n]));
  const out = new Map(nodes.map(n => [n.id, []]));
  for (const e of graph.edges) {
    if (!byId.has(e.from) || !byId.has(e.to)) throw Error('Unknown edge endpoint');
    out.get(e.from).push(e);
  }

  // DFS removes back edges (including self loops) for longest-path ranking only.
  const seen = new Set(), active = new Set(), back = new Set(), topo = [];
  function visit(id) {
    if (seen.has(id)) return;
    seen.add(id);
    active.add(id);
    for (const e of out.get(id)) {
      if (active.has(e.to)) back.add(e);
      else visit(e.to);
    }
    active.delete(id);
    topo.push(id);
  }
  nodes.forEach(n => visit(n.id));
  const layer = new Map(nodes.map(n => [n.id, 0]));
  for (const id of topo.reverse()) {
    for (const e of out.get(id)) {
      if (!back.has(e)) layer.set(e.to, Math.max(layer.get(e.to), layer.get(id) + 1));
    }
  }
  const maxL = Math.max(...layer.values());
  const layers = Array.from({length:maxL + 1}, () => []);
  nodes.forEach(n => layers[layer.get(n.id)].push(n));
  if (layers.some(row => row.length > 6)) throw Error('At most 6 nodes per layer');
  if ([...back].filter(e => e.from !== e.to).length > 3) throw Error('At most 3 back edges');
  graph.edges.forEach((e, i) => {
    if (Math.abs(layer.get(e.to) - layer.get(e.from)) > 2) throw Error(`edges[${i}] spans more than 2 layers`);
  });

  // Alternate four stable barycenter sweeps using adjacent layers only.
  const pred = new Map(nodes.map(n => [n.id, []])), succ = new Map(nodes.map(n => [n.id, []]));
  for (const e of graph.edges) {
    if (layer.get(e.to) !== layer.get(e.from) + 1) continue;
    pred.get(e.to).push(e.from);
    succ.get(e.from).push(e.to);
  }
  for (let pass = 0; pass < 4; pass++) {
    const down = pass % 2 === 0;
    for (let k = 1; k <= maxL; k++) {
      const i = down ? k : maxL - k;
      const index = new Map(layers[i + (down ? -1 : 1)].map((n,j) => [n.id,j]));
      const scores = new Map(layers[i].map((n,j) => {
        const nb = (down ? pred : succ).get(n.id);
        return [n.id, nb.length ? nb.reduce((s,id) => s + index.get(id), 0) / nb.length : j];
      }));
      layers[i].sort((a,b) => scores.get(a.id) - scores.get(b.id));
    }
  }
  // Route in (cross, main) coordinates, then transpose for LR.
  const point = (x,y) => TB ? [x,y] : [y,x];
  const extent = row => (row.length - 1) * CROSS + cross;
  const maxExt = Math.max(...layers.map(extent));
  const top = i => PAD + i * ADV;
  layers.forEach((row,i) => row.forEach((n,j) => {
    [n.x,n.y] = point(PAD + (maxExt - extent(row)) / 2 + j * CROSS, top(i));
    n.cx = n.x + NW / 2;
    n.cy = n.y + NH / 2;
  }));
  let channels = 0;
  function route({from,to}) {
    const u = byId.get(from), v = byId.get(to);
    const x = TB ? u.cx : u.cy, z = TB ? v.cx : v.cy;
    const a = layer.get(from), b = layer.get(to), end = top(b);
    const start = top(a) + (b >= a ? size : 0);
    if (from === to) {
      const d = cross * .22;
      return [[x+d,start],[x+d,start+24],[x-d,start+24],[x-d,start]];
    }
    const mid = start + (b > a ? GAP/2 : -GAP/2);
    if (b === a + 1) return x === z ? [[x,start],[z,end]] : [[x,start],[x,mid],[z,mid],[z,end]];
    const ch = PAD + maxExt + 30 + (++channels) * 12;
    return [[x,start],[x,mid],[ch,mid],[ch,end-GAP/2],[z,end-GAP/2],[z,end]];
  }
  const edges = graph.edges.map(e => ({...e, points:route(e).map(([x,y]) => point(x,y))}));
  const bands = (graph.bands || []).map(({label,layers},i) => {
    const lo = Math.min(...layers), hi = Math.max(...layers);
    if (hi > maxL) throw Error(`bands[${i}].layers exceeds final layer ${maxL}`);
    const [x,y] = point(PAD - 18, top(lo) - 20);
    const [w,h] = point(maxExt + 36, (hi-lo)*ADV + size + 40);
    return {x,y,w,h,label};
  });
  const [width,height] = point(PAD*2 + maxExt + (channels ? 30 + channels*12 : 0), top(maxL) + size + PAD);
  return {width,height,nodes,edges,bands};
}
