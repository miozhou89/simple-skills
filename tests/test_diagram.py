import copy
import json
import subprocess
import tempfile
import unittest
from pathlib import Path


SKILL = Path(__file__).resolve().parents[1] / 'skills' / 'engineering' / 'diagram-html'
RENDER = SKILL / 'scripts' / 'render.mjs'


def graph(kind):
    if kind == 'sequence':
        return {
            'type': kind, 'title': '消息',
            'nodes': [{'id': 'a', 'label': '甲', 'kind': 'external'},
                      {'id': 'b', 'label': '乙', 'kind': 'backend'}],
            'edges': [{'from': 'a', 'to': 'b', 'label': '请求'},
                      {'from': 'b', 'to': 'a', 'variant': 'dashed'}],
        }
    if kind == 'lifecycle':
        return {
            'type': kind, 'title': '状态',
            'nodes': [{'id': 'a', 'label': '开始', 'kind': 'start'},
                      {'id': 'b', 'label': '完成', 'kind': 'success'}],
            'edges': [{'from': 'a', 'to': 'b', 'label': '完成'},
                      {'from': 'b', 'to': 'b', 'label': '保持'}],
        }
    return {
        'type': kind, 'title': '流程 <安全>', 'subtitle': '离线渲染',
        'nodes': [{'id': key, 'label': key, 'kind': value} for key, value in
                  [('a', 'frontend'), ('b', 'backend'), ('c', 'backend'), ('d', 'database')]],
        'edges': [{'from': 'a', 'to': 'b'}, {'from': 'a', 'to': 'c'},
                  {'from': 'b', 'to': 'd', 'label': '写入'}, {'from': 'c', 'to': 'd'}],
        'bands': [{'label': '服务', 'layers': [0, 1]}],
    }


class DiagramTests(unittest.TestCase):
    def render(self, data, directory):
        source = Path(directory) / 'graph.json'
        output = Path(directory) / 'graph.html'
        source.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        result = subprocess.run(['node', str(RENDER), str(source), str(output)],
                                capture_output=True, text=True)
        return result, output

    def test_three_layouts_render_offline(self):
        with tempfile.TemporaryDirectory() as temp:
            for kind in ('architecture', 'sequence', 'lifecycle'):
                with self.subTest(kind=kind):
                    result, output = self.render(graph(kind), temp)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    html = output.read_text(encoding='utf-8')
                    self.assertIn(f'{len(graph(kind)["nodes"])} nodes', result.stdout)
                    self.assertIn(f'{len(graph(kind)["edges"])} edges', result.stdout)
                    self.assertNotIn('<script src=', html)
                    self.assertNotIn('http://', html.replace('http://www.w3.org/2000/svg', ''))
                    self.assertNotIn('https://', html)
                    self.assertNotIn('{{', html)
                    if kind == 'architecture':
                        self.assertIn('流程 &lt;安全&gt;', html)

    def test_geometry_is_finite_and_within_canvas(self):
        script = r'''
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
const root = process.argv[2];
const input = JSON.parse(process.argv[3]);
const context = {};
const read = name => readFileSync(`${root}/assets/${name}`, 'utf8');
const files = input.type === 'lifecycle' ? ['layout-layered.js', 'layout-machine.js'] :
  [input.type === 'sequence' ? 'layout-timeline.js' : 'layout-layered.js'];
runInNewContext(files.map(read).join('\n'), context);
const layout = input.type === 'sequence' ? context.layoutTimeline :
  input.type === 'lifecycle' ? context.layoutMachine : context.layoutLayered;
const geo = layout(input);
if (geo.nodes.length !== input.nodes.length || geo.edges.length !== input.edges.length) throw Error('dropped data');
for (const n of geo.nodes) {
  if (![n.x,n.y,n.w,n.h,n.cx,n.cy].every(Number.isFinite)) throw Error('nonfinite node');
  if (n.x < 0 || n.y < 0 || n.x+n.w > geo.width || n.y+n.h > geo.height) throw Error('node outside canvas');
}
for (const e of geo.edges) for (const p of e.points) {
  if (!p.every(Number.isFinite) || p[0] < 0 || p[1] < 0 || p[0] > geo.width || p[1] > geo.height) throw Error('edge outside canvas');
}
'''
        for kind in ('architecture', 'workflow', 'dataflow', 'sequence', 'lifecycle'):
            with self.subTest(kind=kind):
                result = subprocess.run(['node', '--input-type=module', '-', str(SKILL), json.dumps(graph(kind))],
                                        input=script, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_input_cannot_be_overwritten_through_file_aliases(self):
        import os
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'graph.json'
            original = json.dumps(graph('architecture'), ensure_ascii=False)
            source.write_text(original, encoding='utf-8')
            for alias_type in ('symlink', 'hardlink'):
                with self.subTest(alias_type=alias_type):
                    output = Path(temp) / f'{alias_type}.html'
                    if alias_type == 'symlink':
                        output.symlink_to(source)
                    else:
                        os.link(source, output)
                    result = subprocess.run(['node', str(RENDER), str(source), str(output)],
                                            capture_output=True, text=True)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(source.read_text(encoding='utf-8'), original)
                    self.assertEqual(output.read_text(encoding='utf-8'), original)

    def test_invalid_data_and_layout_fail_without_output(self):
        invalid = []
        duplicate = graph('architecture')
        duplicate['nodes'][1]['id'] = 'a'
        invalid.append(duplicate)
        unknown = graph('architecture')
        unknown['edges'][0]['to'] = 'missing'
        invalid.append(unknown)
        bad_kind = graph('sequence')
        bad_kind['nodes'][0]['kind'] = 'start'
        invalid.append(bad_kind)
        span = graph('architecture')
        span['nodes'] = [{'id': key, 'label': key, 'kind': 'neutral'} for key in 'abcd']
        span['edges'] = [{'from': 'a', 'to': 'b'}, {'from': 'b', 'to': 'c'},
                         {'from': 'c', 'to': 'd'}, {'from': 'a', 'to': 'd'}]
        span['bands'] = []
        invalid.append(span)
        machine_overfull = graph('lifecycle')
        machine_overfull['nodes'] = [{'id': f'n{index}', 'label': str(index), 'kind': 'neutral'}
                                     for index in range(7)]
        machine_overfull['edges'] = []
        invalid.append(machine_overfull)
        with tempfile.TemporaryDirectory() as temp:
            for index, data in enumerate(invalid):
                with self.subTest(index=index):
                    result, output = self.render(data, temp)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertTrue(result.stderr.startswith('diagram-html:'))
                    self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
