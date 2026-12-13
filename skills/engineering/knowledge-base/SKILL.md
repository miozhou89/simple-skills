---
name: knowledge-base
description: 当用户要求创建、整理、校验、索引或查询 Markdown + YAML frontmatter 知识库（knowledge bundle），或在该库中核查来源、信任层级、过期状态或受证计算时使用。一般文档编辑、查表和指标解释不触发。
---

# 知识库

知识库格式 v0.2：目录树中每个 `.md` 是一个 concept，YAML frontmatter 放可查询元数据，正文放知识；`index.md` 做渐进披露，`log.md` 记变更。

所有确定性操作走 `<skill-dir>/scripts/knowledge.py`（本 SKILL.md 所在目录），脚本不调用 LLM；依赖 Python 3.9+ 与 PyYAML，完整参数见 `--help`。跨模式时按 创建 → 校验 → 消费，不要跳过校验。

## 默认知识库路径

用户未指定 bundle 时按此解析：

- 项目级：`<repo>/docs/knowledge/`，`<repo>` 是最近的包含 `.git` 的祖先目录。
- 全局级：`~/.agents/knowledge/`。

读取：项目级存在就用项目级，否则用全局级；两级都存在也不合并，项目级胜出。`init` 也优先使用已存在的默认库；两级都不存在时才在仓库内创建项目库、仓库外创建全局库。已有全局库时若要新建项目库，在仓库根显式执行 `knowledge.py init ./docs/knowledge`。写入已有库（`new`/`log`）：按读取规则选库，两级都不存在时先 `init`。一次操作只用一个库，并明确告知实际路径。

命令中用 `-` 代替 `BUNDLE` 即按此规则解析（如 `knowledge.py list -`、`knowledge.py show - computations/revenue-ytd`）。`knowledge.py where [--json]` 输出解析结果；两级都不存在时退出 1。`init` 省略路径或传 `-` 时按写入规则创建默认库。不要在其他命令里自动创建知识库。

## 创建

初始化只写根 `index.md`（含 `format_version`）与 `log.md`，不建 concept：

```bash
python3 <skill-dir>/scripts/knowledge.py init --name "团队知识库"          # 默认路径
python3 <skill-dir>/scripts/knowledge.py init ./knowledge --name "团队知识库"  # 显式路径
```

新增 concept：

```bash
python3 <skill-dir>/scripts/knowledge.py new ./knowledge tables/orders \
  --type "BigQuery Table" --title "Customer Orders" \
  --description "One row per completed customer order." --tags sales,orders
```

也可直接写文件；写前读 `references/format.md`，不要凭记忆拼字段。`type: Attested Computation` 会自动套计算模板，必须提供 `--runtime`。无参计算合法，省略 `--param`；有参时每个参数传一次 `--param name:type[:required]`，例如 `--param year:integer --param region:string:optional`。

### 写文档的硬规则

- **`type` 必填且非空**。`title`、`description`、`tags` 建议填；`description` 保持一句话，会被 index 和检索复用；概念绑定具体资产时填 `resource`。
- **正文结构化**：`# Schema`、`# Examples`、`# Computation` 是约定标题，没有必需的正文小节。
- **来源放 `sources`**（每项 `resource` 必填），逐条归因用脚注 `[^source-id]`，label 必须是某个 `sources[].id`。禁止 v0.1 的正文 `# Citations`。
- **内部链接**优先 bundle 根相对路径（`/tables/orders.md`），也可用相对路径。坏链接允许存在（可能只是尚未写的知识），校验只提示。
- **时间**必须 ISO 8601 且带时区，如 `2026-06-30T14:00:00Z`；`stale_after` 是绝对时刻，不是 TTL。
- **actor**：`generated.by` / `verified[].by` 用 `<producer>/<version>`、`human:<id>` 或 `process:<id>`；`human:` 前缀决定 trust tier，手写或人工确认的内容必须用它。
- **生命周期**：`status` 取 `draft | stable | deprecated`，缺省 `stable`。
- **受证计算是独立 concept**：`runtime` 必填，按需声明 `parameters`（无参可省略或写 `[]`），建议声明 `executor`、`attester`；计算放正文 `# Computation` 围栏或 `computation:` 文件。Agent 只能填参数值，禁止改写 computation；正文数字只有 attester 通过后才能作为结果。
- **禁止编造** `resource`、`sources`、时间或 `verified`。不知道就留空、标 `status: draft`，或用真实来源。

写完执行：

```bash
python3 <skill-dir>/scripts/knowledge.py validate ./knowledge
python3 <skill-dir>/scripts/knowledge.py index ./knowledge --write
python3 <skill-dir>/scripts/knowledge.py log ./knowledge --kind Creation --message "Created ..."
```

`index` 默认只预览，`--write` 才落盘。

## 校验

```bash
python3 <skill-dir>/scripts/knowledge.py validate ./knowledge   # --json / --strict / --now
```

- 退出码：`0` 无 conformance error；`1` 有 error，或 `--strict` 下有 warning；`2` 命令失败。
- **error** 只对应格式规范 §11 硬性符合性：frontmatter 无法解析（含 `index.md`/`log.md`）、`type` 缺失或为空。必须修。
- **warning** 是 SHOULD 与写作质量问题：推荐字段、时间格式、`sources` 形状、坏链接、缺 index、计算契约不完整。逐条判断；禁止为消除 warning 编造内容。
- 宽容是规范要求：可选字段缺失、未知 `type`/key、坏链接、缺 `index.md` 都不是 error，consumer 不得因此拒绝 bundle。
- `index --check` 在索引漂移时退出 1，可用于 CI。

## 消费

默认只读；除非用户要求，不要修改 bundle。

1. 先读根 `index.md` 或 `list`，不要把全库塞进上下文。

   ```bash
   python3 <skill-dir>/scripts/knowledge.py list ./knowledge --tag finance --trust human-reviewed
   ```

2. 用 `search` 缩小范围（匹配 id、title、tags、description、正文）；`--type` / `--tag` / `--status` / `--stale` / `--trust` 过滤。

   ```bash
   python3 <skill-dir>/scripts/knowledge.py search ./knowledge "revenue"
   ```

3. 用 `show` 读全文；默认输出原文，`--json` 附带 frontmatter、trust、stale、出链与 backlinks。

   ```bash
   python3 <skill-dir>/scripts/knowledge.py show ./knowledge computations/revenue-ytd --json
   ```

4. 用 `graph --format json` 看有向边和未解析链接；用 `show --json` 的 `backlinks` 找引用者。

5. 过决策门，禁止静默使用：
   - `status: deprecated` 只用于历史/链接，不作为当前事实。
   - `stale_after` 已过：明示过期并建议重新验证，不当作最新事实。
   - trust tier：`unverified` < `machine-confirmed` < `human-reviewed`；关键结论优先 human-reviewed，并给出依据。
   - `sources` 的 `author`、`usage_count`、`last_modified` 是客观信号；不要合成「可信分数」。
   - 回答时给 concept id 与来源；区分「文档这么写」与「有人验证过」。

6. 受证计算按 `references/consumption.md` 的六步执行。禁止直接相信正文数字，也禁止用改写过的查询替代 sanctioned computation。

## 参考文件

- `references/format.md` — 字段表、结构、路径/链接、index/log、受证计算、符合性、v0.1 兼容。写文档或改 schema 前读。
- `references/consumption.md` — 渐进读取、检索、信任/新鲜度门、受证计算协议、JSON 形状。做 Agent/RAG 集成时读。
- 当前 v0.2 是初始约定，格式细节与字段表见 `references/format.md`；后续可独立演进。

## 常见错误

- 来源写成正文 `# Citations` → 移到 `sources`，用脚注按 id 归因。
- `stale_after` 写成日期 → 必须带时区的完整时刻。
- 伪造 `human:` 验证 → trust tier 会算错；按 actor 约定写。
- 手改生成的 `index.md` → 改 concept 的 `title`/`description` 后重新生成。
- 消费时全量读入 → 先用 `list`/`search` 缩小，再 `show`。
- 把 `deprecated` 或已过期概念当成当前事实 → 显式标注并寻找替代。
