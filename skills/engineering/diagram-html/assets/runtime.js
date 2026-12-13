var DiagramLite = (function () {
  'use strict';
  function clip(value, size, max) {
    const chars = Array.from(value);
    let width = 0;
    for (let i = 0; i < chars.length; i++) {
      width += (/[\u1100-\u115f\u2e80-\ua4cf\uac00-\ud7a3\uf900-\ufaff\ufe30-\ufe6f\uff00-\uff60\uffe0-\uffe6]/.test(chars[i]) ? 2 : 1) * size * .6;
      if (width > max) return chars.slice(0, Math.max(0,i-1)).join('') + '…';
    }
    return value;
  }
  function esc(s) {
    return String(s).replace(/[&<>"]/g, c => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;'})[c]);
  }
  function svgText(g, p, title) {
    const out = [`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${g.width} ${g.height}" width="${g.width}" height="${g.height}" role="img" aria-label="${esc(title)}" font-family="ui-monospace,monospace">
      <defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0 L10 5 L0 10 z" fill="${p.line}"/></marker></defs>
      <g id="cam"><rect width="${g.width}" height="${g.height}" fill="${p.bg}"/>`];
    for (const b of g.bands) {
      out.push(`<g data-band="1"><rect x="${b.x}" y="${b.y}" width="${b.w}" height="${b.h}" rx="10" fill="${p.band}" stroke="${p.bandLine}" stroke-dasharray="4 4"/>
        <text x="${b.x+12}" y="${b.y+18}" font-size="10" letter-spacing="1" fill="${p.muted}">${esc(b.label.toUpperCase())}</text></g>`);
    }
    for (const l of g.lifelines || []) {
      out.push(`<line x1="${l.x}" y1="${l.y1}" x2="${l.x}" y2="${l.y2}" stroke="${p.bandLine}" stroke-width="1" stroke-dasharray="3 4"/>`);
    }
    g.edges.forEach((e,i) => {
      const dash = e.variant === 'dashed' ? ' stroke-dasharray="5 4"' : '';
      const path = e.points.map(pt => pt.join(' ')).join(' L ');
      out.push(`<g data-edge="${i}" data-from="${esc(e.from)}" data-to="${esc(e.to)}">
        <path d="M ${path}" fill="none" stroke="${p.line}" stroke-width="${e.variant === 'emphasis' ? 2.4 : 1.6}" stroke-linejoin="round"${dash} marker-end="url(#ah)"/>`);
      if (e.label) {
        const j = Math.floor(e.points.length/2), a = e.points[j-1], b = e.points[j];
        const x = Math.max(66, Math.min(g.width-66, (a[0]+b[0])/2));
        out.push(`<text x="${x}" y="${(a[1]+b[1])/2-5}" font-size="10" text-anchor="middle" fill="${p.muted}" stroke="${p.bg}" stroke-width="3" paint-order="stroke">${esc(clip(e.label,10,130))}</text>`);
      }
      out.push('</g>');
    });
    for (const n of g.nodes) {
      const c = p.kind[n.kind];
      out.push(`<g data-node="${esc(n.id)}"><title>${esc(n.label + (n.sub ? ' — ' + n.sub : ''))}</title>
        <rect x="${n.x}" y="${n.y}" width="${n.w}" height="${n.h}" rx="8" fill="${c}" fill-opacity="0.10" stroke="${c}" stroke-width="1.5"/>
        <text x="${n.cx}" y="${n.cy + (n.sub ? -2 : 4)}" font-size="13" text-anchor="middle" fill="${p.ink}">${esc(clip(n.label,13,n.w-16))}</text>`);
      if (n.sub) out.push(`<text x="${n.cx}" y="${n.cy+15}" font-size="10" text-anchor="middle" fill="${p.muted}">${esc(clip(n.sub,10,n.w-16))}</text>`);
      out.push('</g>');
    }
    return out.join('') + '</g></svg>';
  }

  function boot(graph, layout, opts = {}) {
    const stage = document.querySelector(opts.mount || '#stage');
    const geo = layout(graph);
    let theme, selected = null, k = 1, tx = 0, ty = 0;
    function focus(id) {
      selected = selected === id ? null : id;
      const lit = new Set([selected]);
      stage.querySelector('svg').classList.toggle('has-focus', !!selected);
      stage.querySelectorAll('[data-edge]').forEach(g => {
        const {from,to} = g.dataset;
        const match = from === selected || to === selected;
        if (match) { lit.add(from); lit.add(to); }
        g.classList.toggle('is-lit', match);
      });
      stage.querySelectorAll('[data-node]').forEach(g => g.classList.toggle('is-lit', lit.has(g.dataset.node)));
    }
    function cam() {
      stage.querySelector('#cam').setAttribute('transform', `translate(${tx} ${ty}) scale(${k})`);
    }
    // The outer viewBox already fits the viewport; transforms use diagram units.
    function fit() { k = 1; tx = ty = 0; cam(); }
    function toUser(e) {
      return new DOMPoint(e.clientX,e.clientY).matrixTransform(stage.querySelector('svg').getScreenCTM().inverse());
    }
    function zoom(f, at = {x:geo.width/2, y:geo.height/2}) {
      const k2 = Math.max(.25, Math.min(4,k*f));
      tx = at.x - (at.x-tx)*k2/k;
      ty = at.y - (at.y-ty)*k2/k;
      k = k2; cam();
    }
    function paint() {
      stage.innerHTML = svgText(geo, PALETTE[theme], graph.title);
      document.querySelectorAll('[data-kind]').forEach(el => el.style.color = PALETTE[theme].kind[el.dataset.kind]);
      selected = null; fit();
    }
    function setTheme(t) {
      theme = t;
      document.documentElement.setAttribute('data-theme', t);
      paint();
    }
    function exportSvg() {
      const blob = new Blob([svgText(geo,PALETTE[theme],graph.title)], {type:'image/svg+xml'});
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = graph.title.replace(/[^\w\u4e00-\u9fa5-]+/g,'-').toLowerCase() + '.svg';
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 4000);
    }
    setTheme(opts.theme || (window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark'));
    stage.addEventListener('wheel', e => {
      e.preventDefault();
      zoom(e.deltaY < 0 ? 1.12 : 1/1.12, toUser(e));
    }, {passive:false});
    let drag = null;
    stage.addEventListener('pointerdown', e => {
      drag = {start:toUser(e), x:tx, y:ty, node:e.target.closest('[data-node]')};
      stage.classList.add('dragging');
      stage.setPointerCapture(e.pointerId);
    });
    stage.addEventListener('pointermove', e => {
      if (!drag) return;
      const p = toUser(e);
      tx = drag.x + p.x - drag.start.x; ty = drag.y + p.y - drag.start.y;
      cam();
    });
    stage.addEventListener('pointerup', () => {
      if (drag && Math.hypot(tx-drag.x,ty-drag.y) < 2) focus(drag.node ? drag.node.dataset.node : null);
    });
    stage.addEventListener('lostpointercapture', () => { drag = null; stage.classList.remove('dragging'); });
    document.addEventListener('keydown', e => {
      if (e.key === '0') fit();
      if (e.key === 'Escape') focus(null);
    });
    return {fit,zoom,export:exportSvg,theme:setTheme,focus,repaint:paint};
  }
  return {boot};
})();
