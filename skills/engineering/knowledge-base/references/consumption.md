# 消费知识库

消费的目标不是「把整个 bundle 读进上下文」，而是**按需、可追溯、带信任判断**地把相关概念取出来。知识库的目录树、`index.md`、frontmatter 和链接图就是为渐进披露准备的。

## 1. 读取顺序

未指定 bundle 时按 SKILL.md 的默认路径约定：项目 `<repo>/docs/knowledge/` → 全局 `~/.agents/knowledge/`；项目存在时不合并全局。命令中用 `-` 占位，或先跑 `knowledge.py where` 确认实际路径。

```
根 index.md（先看有什么）
  → list / search（按 type、tag、query 缩小）
    → show（只读命中的 concept）
      → graph / backlinks（沿关系扩展）
        → 受证计算按需执行
```

不要跳过前两步直接 `cat` 全库。一个 200 篇 concept 的 bundle 全量读入既贵又会稀释上下文。

### 命令行入口

```bash
kb="python3 <skill-dir>/scripts/knowledge.py"

$kb list knowledge
$kb list knowledge --type "BigQuery Table" --tag finance --trust human-reviewed
$kb search knowledge "revenue" -n 5
$kb show knowledge computations/revenue-ytd
$kb show knowledge computations/revenue-ytd --json
$kb graph knowledge --format json
```

`show` 默认输出原始 markdown，适合直接读；`--json` 附带解析后的 frontmatter、trust、stale、出链和 backlinks，适合程序化决策。

## 2. 检索策略

从宽到窄，避免一次命中太多：

1. **结构过滤**：`--type`、`--tag`、`--status`、`--trust`、`--stale`。
2. **关键词**：`search` 匹配 id、title、tags、description、正文；标题和标签权重更高。
3. **读全文**：只对少量候选 `show`。
4. **扩展**：用 `show --json` 的 `links` / `backlinks` 找上下游概念。
5. **兜底**：没有 `index.md` 不影响消费；`list` 直接扫描 frontmatter。

检索时保留 concept id（相对路径去掉 `.md`），回答中引用它，让用户能回到原文。

## 3. 信任与新鲜度门

每个 concept 在消费时至少判断三件事：

| 信号 | 取值 | 消费动作 |
| --- | --- | --- |
| `status` | `deprecated` | 不作为当前事实；只用于历史、链接或迁移说明 |
| `stale_after` | 已过（`now >= stale_after`） | 明示「已过期」，建议重新验证；关键结论不要直接采用 |
| `trust` | `unverified` | 视为未确认；优先找其他来源 |
| `trust` | `machine-confirmed` | 机器可复现，但没人签核；适合低风险事实 |
| `trust` | `human-reviewed` | 最高建议等级；关键结论优先，但仍要给出处 |

Trust tier 由 `verified` 推导，不由 consumer 自定：

- 无 `verified` → `unverified`
- 只有 `process:` / agent actor → `machine-confirmed`
- 任意 `human:<id>` → `human-reviewed`

另看 `sources` 的客观信号：

- `author`：来源是否来自权威团队/系统。
- `usage_count` + `usage_window`：来源是否活跃、被广泛使用。只读作趋势和数量级，不做跨类型精确排名。
- `last_modified`：来源本身是否近期变化；与 `generated.at`（concept 写入时间）不同。

不要合成一个「可信分数」。本格式故意不存分数，因为分数主观、不可移植、会过期。

## 4. 回答时的证据纪律

- 区分三种陈述：
  1. **文档写了**：concept 正文的 claim；
  2. **来源支持**：`sources` 指向的材料，最好能跟随；
  3. **有人验证过**：`verified` 里有 `human:` 事件。
- 引用 concept id，必要时给文件路径和来源 URL。
- 发现 `deprecated` 或过期时，主动说明并寻找替代 concept。
- 多篇 concept 冲突时，先比较 trust tier 和 `generated.at`/`stale_after`，再比较来源权威性；不要静默挑一个。
- 坏链接不是错误；可能表示知识尚未写完。不要为了「修好」它而编造目标文档。

## 5. 受证计算（Attested Computation）

### 5.1 为什么不能直接相信正文数字

受证计算把「值的定义」和「值的产生方式」分开：

- `verified` 确认**定义**仍符合 policy（文档级、慢速、存进 bundle）。
- attestation 确认**这一次运行**确实按 sanctioned computation 产生值（每次调用、运行时、不存进 bundle）。

正文里的数字可能来自上一次运行、Agent 的即兴查询，或错误的参数。只有 attester 通过的 receipt 才能当结果。

### 5.2 六步协议

1. **Discover**
   - 通过 `type: Attested Computation`、`index.md` 或使用它的 `Metric`/`Table` concept 的链接找到计算。
2. **Load**
   - 从 frontmatter 读 `runtime`、`parameters`、`executor`、`attester`。
   - 从 `# Computation` 围栏或 `computation:` 路径读计算内容。
   - 如果 `now >= stale_after`，先标记过期；仍可运行，但结果要带警告。
3. **Parameterize**
   - `parameters` 省略或为 `[]` 时是合法的无参计算，跳过绑定。有参时只为声明的参数提供匹配类型的值，补齐必填项。
   - **不得**改写计算、替换表、增加过滤条件或改参数含义。Agent 的权限边界就是参数值。
4. **Execute**
   - 按 `executor.resource` 的说明运行，返回 `executor.receipt` 声明的字段。
   - 典型 receipt：`job_id`、`executed_sql` / `compiled_sql`、`result`。
5. **Attest**
   - 运行 `attester.resource` 指向的确定性代码（无 LLM）。
   - 它至少检查两件事：
     - **Provenance**：receipt 里实际执行的 artifact，等于 sanctioned computation 绑定声明参数后的结果；
     - **Fidelity**：准备展示的值，等于 receipt 的权威结果（按 job id 重读，而不是相信 Agent 文本）。
   - 比较应发生在展开/编译后的 artifact 上，这样改写查询、换计算文件、篡改依赖都会失败。
6. **Gate**
   - attestation 失败 → **拒绝展示该值**，说明原因，不要降级成「大概对」。
   - `stale_after` 已过 → 警告或拒绝，取决于任务风险；至少显式标注。
   - 成功 → 展示 verdict（例如 job log 链接、attester 版本），让用户能复核。

### 5.3 读取示例

```bash
$kb show knowledge computations/revenue-ytd --json
```

关注字段：

```json
{
  "type": "Attested Computation",
  "runtime": "bigquery",
  "status": "stable",
  "trust": "human-reviewed",
  "stale": false,
  "frontmatter": {
    "parameters": [{"name": "year", "type": "integer", "required": true}],
    "executor": {"resource": "skills/run-on-bq.md", "receipt": ["job_id", "executed_sql", "result"]},
    "attester": {"resource": "attesters/sql_equality.py"}
  },
  "body": "# Computation\n\n```sql\n..."
}
```

### 5.4 失败模式

| 现象 | 处理 |
| --- | --- |
| 缺少 `runtime` | 无法确定运行方式；不要运行，先修 concept |
| 计算需要未声明的参数 | 暂停并核对契约，不自行补写参数 |
| `attester` 不存在 | 不能确认 provenance/fidelity；不要把值当受证结果 |
| receipt 缺少声明字段 | attestation 无法完成；视为失败 |
| executed SQL 与 sanctioned computation 不一致 | **拒绝**该值 |
| 展示值与 receipt 结果不一致 | **拒绝**该值 |
| `stale_after` 已过但 attester 通过 | 值可复现，但定义可能过期；警告并建议重新验证 |
| 计算概念 `deprecated` | 不作为当前口径；找替代计算 |

## 6. 上下文打包建议

当要把知识库内容交给另一个模型/搜索索引时：

- **第一层**：只给 id、type、title、description、tags、status、trust、stale。这通常足够做路由。
- **第二层**：给命中的 concept 全文，以及它的 `sources` / 链接目标 id。
- **第三层**：按需展开链接目标；不要递归整张图。
- 预算有限时，优先保留：定义、口径、约束、示例；省略长表格的重复行和与问题无关的历史。
- 始终保留 `status`、`trust`、`stale` 和 concept id，否则下游无法做同样的门控。

## 7. 只读纪律

消费默认只读：

- 不要为了「让检索更顺」而改 concept、`index.md` 或 `log.md`。
- 需要修复时，先向用户说明问题，再进入创建/校验模式。
- 运行受证计算可能调用外部系统；执行前确认凭据、成本和用户授权。
