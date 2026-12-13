#!/usr/bin/env node
import {readFileSync, statSync, writeFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {runInNewContext} from 'node:vm';

const asset = name => readFileSync(new URL(`../assets/${name}`, import.meta.url), 'utf8');
const layouts = new Map([
  ['architecture', 'Layered'], ['workflow', 'Layered'], ['dataflow', 'Layered'],
  ['sequence', 'Timeline'], ['lifecycle', 'Machine'],
]);
function check(ok, message) {
  if (!ok) throw new Error(message);
}
function text(value, path) {
  check(typeof value === 'string' && value.trim(), `${path}: expected non-empty string`);
}
function validate(graph, palette) {
  const {type, title, nodes, edges, bands = []} = graph;
  check(layouts.has(type), 'type: expected architecture, workflow, dataflow, sequence or lifecycle');
  text(title,'title');
  for (const key of ['subtitle','footer','lang']) if (key in graph) text(graph[key],key);
  if ('static' in graph) check(typeof graph.static === 'boolean', 'static: expected boolean');
  if (type === 'sequence') {
    check(!('direction' in graph) || graph.direction === 'TB', 'sequence direction must be TB');
    check(!('bands' in graph), 'sequence does not support bands');
  } else {
    if (!('direction' in graph)) graph.direction = type === 'architecture' ? 'TB' : 'LR';
    check(['TB','LR'].includes(graph.direction), 'direction: expected LR or TB');
  }
  check(Array.isArray(nodes) && nodes.length >= 1 && nodes.length <= 20, 'nodes: expected 1–20 nodes');
  check(Array.isArray(edges), 'edges: expected array');
  check(Array.isArray(bands), 'bands: expected array');
  const ids = new Set();
  nodes.forEach((n,i) => {
    const path = `nodes[${i}]`;
    for (const key of ['id','label','kind']) text(n?.[key], `${path}.${key}`);
    check(!ids.has(n.id), `${path}.id: duplicate ${n.id}`);
    ids.add(n.id);
    check(Object.values(palette).every(p => Object.hasOwn(p.kind,n.kind)), `${path}.kind: unknown ${n.kind}`);
    check(type === 'lifecycle' || !['start','success','failure'].includes(n.kind), `${path}.kind: ${n.kind} requires lifecycle`);
    if ('sub' in n) text(n.sub,`${path}.sub`);
  });
  edges.forEach((e,i) => {
    const path = `edges[${i}]`;
    for (const key of ['from','to']) {
      text(e?.[key], `${path}.${key}`);
      check(ids.has(e[key]), `${path}.${key}: unknown node ${e[key]}`);
    }
    if ('label' in e) text(e.label, `${path}.label`);
    if ('variant' in e) check(['dashed','emphasis'].includes(e.variant), `${path}.variant: expected dashed or emphasis`);
  });
  bands.forEach((b,i) => {
    text(b?.label,`bands[${i}].label`);
    check(Array.isArray(b.layers) && b.layers.length === 2 && b.layers.every(v => Number.isInteger(v) && v >= 0),
          `bands[${i}].layers: expected two nonnegative integers`);
  });
}
function escapeHTML(s = '') {
  return s.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
}
function render(graph) {
  check(graph && typeof graph === 'object' && !Array.isArray(graph), 'GRAPH: expected object');
  const palette = asset('palette.js');
  // Only bundled assets are executed. GRAPH is passed as data, never evaluated.
  const context = {};
  runInNewContext(palette,context);
  validate(graph,context.PALETTE);
  const name = layouts.get(graph.type);
  const layout = `layout${name}`;
  const plugins = name === 'Machine' ? ['layered','machine'] : [name.toLowerCase()];
  const source = plugins.map(p => asset(`layout-${p}.js`)).join('\n');
  runInNewContext(source,context);
  const geo = context[layout](graph);
  check(geo && Number.isFinite(geo.width) && Number.isFinite(geo.height) && geo.width > 0 && geo.height > 0,
        'Layout returned invalid canvas dimensions');
  check(Array.isArray(geo.nodes) && geo.nodes.length === graph.nodes.length &&
        Array.isArray(geo.edges) && geo.edges.length === graph.edges.length, 'Layout dropped nodes or edges');
  for (const [i, node] of geo.nodes.entries()) {
    for (const key of ['x', 'y', 'w', 'h', 'cx', 'cy']) check(Number.isFinite(node[key]), `nodes[${i}]: invalid ${key}`);
    check(node.x >= 0 && node.y >= 0 && node.w > 0 && node.h > 0 &&
          node.x + node.w <= geo.width && node.y + node.h <= geo.height, `nodes[${i}]: outside canvas`);
  }
  for (const [i, edge] of geo.edges.entries()) {
    check(Array.isArray(edge.points) && edge.points.length >= 2, `edges[${i}]: expected a path`);
    for (const point of edge.points) {
      check(Array.isArray(point) && point.length === 2 && point.every(Number.isFinite) &&
            point[0] >= 0 && point[1] >= 0 && point[0] <= geo.width && point[1] <= geo.height,
            `edges[${i}]: path outside canvas`);
    }
  }
  const kinds = [...new Set(graph.nodes.map(n => n.kind))];
  const en = graph.lang?.startsWith('en');
  const slots = {
    title:escapeHTML(graph.title), subtitle:escapeHTML(graph.subtitle), footer:escapeHTML(graph.footer),
    lang:escapeHTML(graph.lang || 'zh'), theme:en ? 'Theme' : '主题', fit:en ? 'Fit' : '适配',
    hidden:graph.static ? 'style="display:none"' : '',
    legend:kinds.length < 3 ? '' : kinds.map(k => `<span data-kind="${k}">● ${k}</span>`).join(''),
    css:asset('styles.css'), assets:[palette,asset('runtime.js'),source].join('\n'), layout,
    graph:JSON.stringify(JSON.stringify(graph)).replaceAll('<','\\u003c'),
  };
  return asset('template.html').replace(/\{\{(\w+)\}\}/g, (_,key) => slots[key]);
}

try {
  const [input, output] = process.argv.slice(2);
  check(process.argv.length === 4 && input && output, 'Usage: node render.mjs GRAPH.json OUTPUT.html');
  const inputPath = resolve(input), outputPath = resolve(output);
  check(inputPath !== outputPath, 'Input and output must be different files');
  const inputStat = statSync(inputPath);
  let outputStat;
  try {
    outputStat = statSync(outputPath);
  } catch (error) {
    if (error.code !== 'ENOENT') throw error;
  }
  if (outputStat) {
    check(inputStat.dev !== outputStat.dev || inputStat.ino !== outputStat.ino,
          'Input and output must not alias the same file');
  }
  const graph = JSON.parse(readFileSync(inputPath,'utf8'));
  const html = render(graph);
  writeFileSync(outputPath,html);
  console.log(`${resolve(output)}: ${graph.type}, ${graph.nodes.length} nodes, ${graph.edges.length} edges`);
} catch (error) {
  console.error(`diagram-html: ${error.message}`);
  process.exitCode = 1;
}
