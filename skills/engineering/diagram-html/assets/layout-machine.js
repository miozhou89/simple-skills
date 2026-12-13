function layoutMachine(graph) {
  return layoutLayered(graph, { nodeW: 152, nodeH: 46, direction: graph.direction || 'LR' });
}
