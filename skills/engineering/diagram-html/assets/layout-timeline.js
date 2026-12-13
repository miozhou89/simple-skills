function layoutTimeline(graph) {
  const COL = 176, ROW = 46, HEAD = 62, TOP = 34, BOTTOM = 30, DEAD = 34;
  const SIDE = (COL - 16) / 2 + 12;
  const nodes = graph.nodes.map(({id,label,sub,kind}, col) => {
    const cx = SIDE + col * COL;
    return {id,label,sub,kind, cx, cy:TOP + (HEAD - 18)/2,
            x:cx - COL/2 + 8, y:TOP, w:COL - 16, h:HEAD - 18};
  });
  const byId = new Map(nodes.map(n => [n.id,n]));
  const width = SIDE * 2 + (nodes.length - 1) * COL;
  let y = TOP + HEAD + DEAD;
  const edges = graph.edges.map((e,i) => {
    const a = byId.get(e.from), b = byId.get(e.to);
    if (!a || !b) throw Error(`edges[${i}]: unknown participant`);
    const points = a === b
      ? [[a.cx,y],[a.cx+26,y],[a.cx+26,y+20],[a.cx,y+20]]
      : [[a.cx,y],[b.cx,y]];
    y += ROW;
    return {...e,points};
  });
  const bottom = y - ROW + BOTTOM;
  const lifelines = nodes.map(p => ({x:p.cx, y1:TOP + HEAD - 18, y2:bottom}));
  return {width, height:bottom + SIDE, nodes, edges, bands:[], lifelines};
}
