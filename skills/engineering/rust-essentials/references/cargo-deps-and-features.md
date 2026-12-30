# Cargo 依赖图、features 与条件编译

## 适用场景

配置依赖版本与 `Cargo.lock` 策略、排查依赖多版本与 feature 意外开启、设计 crate 的 `[features]` 或写 `#[cfg]`/`cfg` 条件编译。

## 依赖与 `Cargo.lock`

- 版本范围写适度宽松的兼容区间（如 `"1"`、`"1.4"`、`"1.4.23"`），用 `Cargo.lock` 固定实际构建版本，而不是在 `Cargo.toml` 里用 `=` 锁死（`=` 与 `"*"` 的问题见 `semver-and-public-api.md`）。同一语义兼容范围内 Cargo 只选一个版本，不兼容的主版本（`0.y` 的最左非零段）可以共存多份，构建时会多编译代码并可能引发公共类型错位。
- `Cargo.lock` 的现行事实与策略：
  - `.crate` 发布包现在**总是包含 `Cargo.lock`**（官方 `cargo package` 文档明确 `Cargo.lock is always included`，除非加 `--exclude-lockfile`）；从 Rust 1.100 起 `cargo install` 默认使用包内 lockfile。不要再写「库发布时不带 `Cargo.lock`」。
  - 是否把仓库的 `Cargo.lock` 提交进版本库：二进制/应用应提交以保证可重复构建；库按当前 Cargo FAQ 口径是「`cargo new` 默认跟踪，是否提交取决于项目需求」（提交有利于 CI 稳定与 `git bisect` 复现，不提交则 CI 每次解析最新兼容依赖）。无论是否提交，对下游库消费者的依赖解析起作用的只有 `Cargo.toml` 的版本范围，不是库自己的 `Cargo.lock`。
  - 凡提交 `Cargo.lock` 就要有定期升级机制（如 Dependabot/Renovate 或手动 `cargo update`），否则锁定会把含安全修复的版本挡在外面。库的 CI 应额外包含一步先 `cargo update`（或在不复用 `Cargo.lock` 的干净环境跑 `cargo test`）构建最新兼容依赖，及早暴露上游传递依赖违反 SemVer 的问题。
- 排查依赖与审计工具（常用 `cargo` 子命令本身模型都会，按需查非显然项）：
  - `cargo tree` 常用参数：`--duplicates`（`-d`）列出有多个版本的包；`--invert <spec>`（`-i`）反向查是谁依赖了某个包（如查哪个依赖拉进了旧版 `rand`）；`--edges features`（`-e features`）显示依赖 feature 是如何被各位置激活的（排查 feature 意外并集的首选命令，配合 `-i <包名>` 查特定依赖的激活链）。
  - 未使用依赖（`Cargo.toml` 声明了但代码没用）：
    - Cargo **1.100+** 内置 `[lints.cargo]` 表的 `unused_dependencies`（对应 lint 名 `cargo::unused_dependencies`，属 `style` 组默认 `warn`，可在 `[lints.cargo]` 下写 `unused_dependencies = "deny"` 升为错误；已实测 1.101 对未使用的本地依赖报 `error: unused dependency`）。局限（官方文档）：不检查 `dev-dependencies`，只有当前选中的 target 集合覆盖到对应依赖表时才检查（如 `cargo check` 查 `[dependencies]` 与 `[build-dependencies]`，`--all-targets` 仍不查 `dev-dependencies`），纯为开启传递 feature 而声明的依赖可能误报。
    - 第三方 `cargo-udeps` 运行时需要 **nightly 工具链**（`cargo +nightly udeps`），且默认 CI 镜像未预装，放进 CI 必须先配置对应 nightly toolchain 并安装二进制（或用可靠安装 action）。`cargo-deny` 同理需单独安装，用于检查许可证、安全公告（advisories）与多版本策略。
- 依赖图的非代码边界：
  - **供应链代码执行发生在编译期**：拉入一个 crate 后，它的 `build.rs` 和过程宏在你本地 `cargo check` 或 CI 构建时就以当前用户权限执行任意代码（可读写环境变量令牌、连外网或植入二进制）。引入依赖前评估必要性与维护活跃度，不要盲目加只有几行功能的工具 crate；对高风险构建用最小权限 CI token 与受限网络环境。
  - **原生库 `links` 唯一性**：若两个版本的 crate 声明了相同的 `Cargo.toml` `links` 键（用于链接同名 C 库），Cargo 会在解析阶段直接报 `Only one package in the dependency graph may specify the same links value` 冲突——因为同一份原生库/符号集不能被链接两份。排查「同一 crate 多版本能共存但链接失败」时先用 `cargo tree` 找 `links` 冲突和 C 符号冲突来源。

## Cargo features 与 `cfg`

- **牢记 feature 并集（feature unification）**：构建图中针对同一个 crate 从不同位置开启的所有 feature 最终取**并集**一起编译，没有任何机制能强制「只有我这里指定的 feature 生效」。
  - 本地写 `default-features = false` 只是你自己不要求 default；只要依赖图中另一个包仍依赖它且没关 default，`default` 照样开启（已本地实测：依赖 `dep_a` 对 `base` 设了 `default-features = false`，但另一依赖 `dep_b` 用默认设置引入 `base` 并开启额外 feature，最终 `base` 同时收到 `default` 和额外 feature）。用 `cargo tree -e features` 定位来源。
- **feature 必须可累加（additive）**：feature 应当是开启后叠加更多能力的增量，开启两个 feature 不应互相矛盾或关闭代码。
  - 不要设计负向 feature（如 `no_std`、`no_alloc` 用来关闭默认功能）：两个下游分别启用了它和没启用它时无法在同一依赖图共存（合并后的 feature 集满足一方却破坏了另一方依赖的代码）。
  - 支持 `no_std`/`std` 切换时用正向 `std`/`alloc` feature（通常 `default = ["std"]`、`std = ["alloc"]`），配合 `#![cfg_attr(not(feature = "std"), no_std)]`（具体写法见 `no-std.md`）。
  - 不要用「禁止调用者同时开两个互斥 feature」的文档约定当防线：上游两个无关依赖各自开了其中一个，feature 并集就会同时打开它们。
- **避免在公共 API 边界做不稳定的 feature 门控**：
  - 避免给 `pub struct` 的公共字段加 `#[cfg(feature = "...")]`：Cargo 只在被编译的那个 crate 内知道该 crate 的 feature 集合，下游 crate 自己的 `#[cfg(feature = "...")]` 检查的是**下游自己的 feature**，不是被依赖库的 feature。一旦第三方依赖悄悄为上游库并集开启了 `schema`，下游按自己本地 feature 写结构体字面量就会因多出字段而编译失败。
  - 避免给供外部实现的公共 `trait` 的必需方法加 feature 门控（外部实现者无法确定本地要不要实现它）。带默认实现且带 `where` 约束的扩展方法门控风险较小，但门控方法也会改变公共 API 面，保持默认方法签名稳定、让 feature 只追加新模块/新方法而非删除已有成员更安全。
- **可选依赖与 feature 命名**：
  - `optional = true` 的依赖默认会创建一个同名隐式 feature；在 `[features]` 任意位置用 `"dep:<crate>"` 引用它（或它已被 `dep:` 显式引用）后，隐式同名 feature 即被禁用，你可以用独立的 feature 名做语义映射。
  - 只想在可选依赖**已被别人启用**时顺带开启它的某个 feature，用弱依赖 feature 语法 `"pkg?/feat"`（Rust 1.60+）：它不会单独激活可选依赖 `pkg`。相比把 feature 名硬绑到依赖 crate 名，用 `dep:` 和 `pkg?/feat` 能让你的 feature 命名保持干净语义，减少与依赖 crate 名的耦合。
- **`cfg` 条件编译细节**：
  - `cfg` 名值对不是互斥开关：同一个名字可以有多个值同时成立（例如 `target_has_atomic` 在支持的原子宽度下同时满足 `"8"`/`"16"`/`"32"`/`"64"`/`"ptr"`），多个看似互斥的 `#[cfg(name = "a")]` 和 `#[cfg(name = "b")]` 分支可能同时被编译。查目标平台实际内置 cfg 用 `rustc --print cfg --target <triple>`。
  - 自定义 `cfg` 名/值必须声明给 `check-cfg`：Cargo 1.80+ 默认启用 `unexpected_cfgs` 检查（本地 1.101 实测未声明的自定义 `cfg` 名直接报默认 `warn` 的 `unexpected cfg condition name`）。在 `Cargo.toml` 的 `[lints.rust]` 配 `check-cfg`，或在 `build.rs` 输出 `println!("cargo::rustc-check-cfg=cfg(...)");`。优先用 Cargo feature 而不是裸 `RUSTFLAGS=--cfg ...` 传业务开关（`RUSTFLAGS` 变化会使整个依赖图缓存失效重编，且同样要声明 check-cfg）。
  - 多分支目标条件编译（替代嵌套 `#[cfg]`/`#[cfg_attr]` 链）可使用 Rust **1.95.0** 起稳定的 `cfg_select!` 宏（已实测稳定编译）；跨编译用 `cfg!(target_os = ...)` 只读取编译目标 cfg，不是运行宿主平台 cfg。

## 示例配置

可选依赖 `serde` 与正向 feature 组合（`tomllib` 可解析）：

```toml
[features]
default = ["std"]
std = ["alloc", "serde?/std"]
alloc = ["serde?/alloc"]
serde-derive = ["dep:serde", "serde/derive"]

[dependencies]
serde = { version = "1", optional = true, default-features = false }
```

自定义 `cfg` 的 `check-cfg` 声明写法（写入后本地实测 `unexpected_cfgs` 警告消失）：

```toml
[lints.rust]
unexpected_cfgs = { level = "warn", check-cfg = ['cfg(my_custom_cfg, values("on", "off"))'] }

[lints.cargo]
unused_dependencies = "deny"
```

feature 测试矩阵跑有代表性的组合即可：默认 feature、`--no-default-features`、（有 `alloc` 时）`--no-default-features --features alloc`、`--all-features`；不要字面上要求 CI 穷举 `2^N` 全组合（会随 feature 数指数爆炸）。
