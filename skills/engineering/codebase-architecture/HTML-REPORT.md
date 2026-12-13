# 可分享的离线架构报告

仅在用户需要独立可分享报告时生成。默认写到系统临时目录（`$TMPDIR`，未设时用 `/tmp`；Windows 用 `%TEMP%`），文件名 `architecture-review-<timestamp>.html`，避免覆盖已有文件。返回绝对路径，不自动打开或上传。不能写文件时说明限制并在对话中交付结构化报告。

## 单文件骨架

仅用内联 CSS、静态 HTML 和内联 SVG，不请求网络资源，不依赖脚本、外部字体或相邻文件。将项目内容按文本转义，去掉敏感信息和本机绝对路径。按报告语言设置 `lang`，替换占位符，重复候选卡片并分配唯一锚点。

```html
<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>架构审查 — {{项目}}</title>
  <style>
    body { margin:auto; max-width:64rem; padding:2rem; font:1rem/1.6 system-ui; color:#172033; background:#fafaf9; overflow-wrap:anywhere }
    article, aside, figure { margin:1rem 0; background:white; padding:1rem; border:1px solid #cbd5e1; border-radius:.6rem }
    .pair { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,18rem),1fr)); gap:1rem }
    .module { display:inline-block; border:1px solid; padding:.4rem }
    .seam { border-left:2px dashed; padding-left:.5rem }
    .deep { background:#172033; color:white; font-weight:bold }
    .leak { color:#b91c1c }
    .strong { color:#047857 } .worth, .adr { color:#92400e } .speculative { color:#475569 }
    svg { max-width:100%; height:auto }
  </style>
</head>
<body>
  <header><h1>{{项目}} · {{日期}}</h1><p>{{范围、取证依据、遗漏}}</p>
    <p>实框：模块；虚线：接缝；红箭头：规则泄漏；深色框：深模块。</p></header>
  <main>
    <article id="candidate-1">
      <h2>{{深化目标}}</h2>
      <strong class="strong">Strong</strong> · {{依赖类别}} · <code>{{相对路径与符号}}</code>
      <div class="pair">
        <figure><figcaption>当前</figcaption><span class="module">调用方</span> <span class="leak">→ 定价规则泄漏 →</span> <span class="module">订单</span></figure>
        <figure><figcaption>建议</figcaption>调用方 → <span class="seam"><span class="module deep">订单（含定价）</span></span></figure>
      </div>
      <p>{{问题与证据}} → {{变化}}</p>
      <ul><li>{{调用方少知道什么}}</li><li>{{在哪里修改、如何测试}}</li></ul>
      <p>{{代价与风险}}</p><p class="adr">{{冲突的 ADR 与重审理由，如有}}</p>
    </article>
    <aside>首选：<a href="#candidate-1">{{候选项}}</a> — {{理由}}</aside>
  </main>
</body>
</html>
```

## 图表和验收

- 每项对照当前与建议，替换示例内容。徽章按证据用 `Strong`（strong）、`Worth exploring`（worth）、`Speculative`（speculative）。依赖标签见 [深化](DEEPENING.md)。用[词汇表](VOCABULARY.md)点名收益，例如「定价规则从三个调用方收回到订单模块」，避免只说「更好维护」。无可靠候选时删除示例卡和推荐链接，说明证据缺口。
- 调用或依赖流用带文字标签的内联 SVG 箭头，序列图标出往返次数；分层问题用堆叠横条对比多个薄层与合并后的职责；深浅可用两个矩形示意接口和隐藏行为；调用树可用嵌套框展示哪些调用转为内部细节。用图注解释含义，不单靠颜色传达信息。
- 交付前检查离线可读、锚点有效、窄屏可换行、图文一致、无外部资源和占位符。无法实际预览时说明仅检查了源码。
