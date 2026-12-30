# 测试、Clippy 与 CI 验证

## 适用场景

设计测试组合、写基准或模糊测试、配置 Clippy 与 lint 豁免、搭建或修复 Rust CI 质量门禁。

## 测试组合与边界

- 按验证目标选测试位置：单元测试放在源码内 `#[cfg(test)] mod tests`（可访问私有项），验证内部逻辑与边界；集成测试放 `tests/`（只能调用包的公共 API），验证外部使用者视角的契约；文档测试写在 `///` 代码块里，随 `cargo test` 编译运行，保证公共 API 示例不腐化。测试文件较多时可把单元测试拆到独立 `tests.rs` 并用 `#[cfg(test)] mod tests;` 引入。
- 测试代码的明确豁免（评审不要误报）：单元测试和集成测试中允许 `unwrap()`/`expect()`/`assert!`/`assert_eq!`/`panic!`，失败时快速暴露问题比构造复杂 `Result` 处理更有用；`#[cfg(test)]` 模块内允许 `use super::*;` 减少导入样板；`#[should_panic]` 只用于验证「输入违反契约就该 panic」的行为（不要把普通业务失败用 `#[should_panic]` 掩盖）。修改缺陷时先写一个能复现问题的失败测试，再改实现确认变绿。
- 不要测试类型系统已经保证的事（如「这个 enum 不会取到变体以外的值」）；为依赖库写测试只针对**你代码实际依赖的特定行为约定**，不替依赖库做全量功能测试。
- `examples/` 示例代码会被用户复制照抄：`main` 返回 `Result<(), Box<dyn std::error::Error>>`（或具体错误类型）并用 `?` 传播错误，避免满篇 `unwrap()`。验证示例时注意 Cargo 行为差异（官方 `cargo test` 文档确认）：
  - 默认 `cargo test` 已经把 `examples/` 编译一遍「to ensure they compile」，能抓住示例 API 漂移。
  - `cargo test --examples`（或 `cargo test --example <name>`）是按测试目标运行示例：默认用 libtest harness **替换掉示例的 `main` 函数**（除非在 manifest 中为该示例配置 `harness = false`），跑的是示例内可能存在的 `#[test]` 而不是 `main` 的演示流程。CI 要真正执行示例主流程验证其行为，用 `cargo run --example <name>`（并在示例里用断言或明确输出校验结果）。
- 基准与性能验证：只为有明确性能需求的热点写并定期运行基准。内置 `#[bench]`/`test::Bencher` 在 Rust 1.101 稳定版上仍是 nightly 实验特性（本地实测报 `E0658` `test` feature 不稳定），稳定版项目用 `criterion`（当前 0.8.x）配合 `std::hint::black_box` 包裹输入防编译器常量折叠/预计算。跑基准关注与自身基线的对比，共享 CI 机器负载噪声大，严肃性能回归追踪放专用环境或外部历史跟踪系统，Godbolt 可用于人工核对生成的汇编。
- 模糊测试：解析不可信输入（网络包、文件格式、反序列化字节流）优先评估 `cargo-fuzz`（基于 libFuzzer，运行需要 nightly 工具链 `cargo +nightly fuzz run <target>`，支持平台有限；入口函数把 `&[u8]` 喂给被测接口）。模糊测试耗时与结果不确定，放定时任务或限定时长的单独 job 跑，保存触发新路径的语料库和崩溃样本，不要塞进每次提交同步门禁卡死合并。
- feature 与平台覆盖：跑代表性组合即可（默认 feature、`--no-default-features`、`--all-features`、按 `cfg(target_os = ...)` 有差异处理的目标平台），不要字面要求 CI 跑完所有 `2^N` feature 组合。也不要为了缩小发布到 crates.io 的 `.crate` 包体积去排除测试或把测试外移出仓库（包内源码测试有助于下游审计和 `cargo package` 自检，体积成本极小）。

## Clippy 使用原则

- 本地和 CI 常规跑 `cargo clippy --all-targets --all-features -- -Dwarnings`（`-Dwarnings` 连写形式在各种 shell/脚本/CI 传参方式下都最稳；`--all-targets` 把测试、示例、bench 目标也纳入检查）。先把警告清零并接入 CI 门禁，新出现的告警才能及时暴露。
- 处理告警顺序：先看该 lint 的官方说明（Clippy 输出自带 rust-lang.github.io 链接）确认它检查什么、有无已知误报与适用 MSRV 条件；代码确有更惯用/准确的写法就直接改代码；确属特定函数/模块不适用时用局部 `#[allow(clippy::具体lint)]`（或在项上说明原因后 `#[allow(...)]`）豁免，避免在 crate 根写 `#![allow(clippy::...)]` 把未来新增代码一起豁免。
- 分清 lint 分组默认级别，别当「Clippy 默认都会查」：
  - 默认开启：`correctness`（默认 `deny`）、`suspicious`/`style`/`complexity`/`perf`（默认 `warn`）。
  - 默认关闭（`allow`）：`pedantic`、`restriction`、`nursery`、`cargo` 组。很多常见规则名如 `unwrap_used`、`expect_used`、`panic`、`wildcard_imports`、`fn_params_excessive_bools`、`missing_panics_doc`、`undocumented_unsafe_blocks`、`cast_*` 系列都在默认关闭组里——跑一遍 `cargo clippy` 没报警不代表项目没有这些问题，也不代表该把 `restriction`/`pedantic` 全组打开（全开会制造大量噪音，例如测试里的 `unwrap` 全部告警）。只在团队明确需要且能容忍特定规则的子模块/目标局部开启。
- 不要把静态「lint 名 → 规则」大表当权威清单维护：Clippy 随版本改名、废弃甚至移除 lint。本地 Clippy 1.101 实测：旧名 `clippy::unwrap_or_else_default` 触发 `warning: lint clippy::unwrap_or_else_default has been renamed to clippy::unwrap_or_default`（`renamed_and_removed_lints` 默认 `warn`），`clippy::from_iter_instead_of_collect` 已提示 `has been removed: lint has proved problematic`；另外 `clippy::ok_expect` 只检查 `.ok().expect(...)` 且只对 MSRV < 1.82 触发。拿到告警以当前 `cargo clippy` 输出文本为准修改，不凭记忆写 `#[allow]` 名字。

## 工具选型要点（按需取用，不背工具清单）

- 日常基础命令（`cargo build`/`check`/`test`/`run`/`doc`/`tree`/`metadata`）直接用即可；`cargo check` 只做编译检查不产出可执行文件，验证运行时行为必须实际构建运行。
- 专项工具各管一段，按需安装第三方子命令（CI 里同样要先安装或用可信安装 action，不能假设 runner 自带）：
  - 宏展开排查：`cargo expand`（装 `cargo-expand`）。
  - API SemVer 兼容性机械检查：`cargo-semver-checks`（公共库发布前配合人工判断 MSRV/行为/许可证边界）。
  - 依赖许可证/安全公告/多版本策略：`cargo-deny`；依赖树定位用内置 `cargo tree`（无需安装）。
  - 覆盖率：`cargo llvm-cov`（基于 LLVM source-based coverage，跨平台支持较好）或 `cargo-tarpaulin`（注意其操作系统/架构支持范围，别把只支持特定平台的工具硬塞到 Windows/macOS CI job 里）。覆盖率数字用来看未覆盖分支盲区，不把高百分比本身当测试质量证明。
  - `unsafe` UB 动态检查：Miri（`cargo +nightly miri test`，需 `rustup component add miri --toolchain nightly`）；严格 Provenance/别名模型违规类问题它能抓到不少，但仍有覆盖边界。
  - 形式化/更强保证工具（如 Kani 等）只针对确有高正确性保证需求的模块按需评估，不作为一般业务 crate 默认流程。
- 工具非一次性使用的接进 CI 自动跑；运行快且低误报的适合本地/pre-commit 或 IDE，慢速或含误报的运行放在合并后或定期 CI 任务，避免拖慢每次保存反馈导致开发者绕过检查。

## CI 最小可执行门禁

以下是常规 Rust 库/工作空间的核心门禁命令（第三方工具命令另行安装后再加）：

```sh
cargo fmt --all -- --check
cargo clippy --all-targets --all-features -- -Dwarnings
cargo test --workspace
cargo test --workspace --all-features
RUSTDOCFLAGS="-Dwarnings" cargo doc --workspace --no-deps
```

按项目情况追加的条件项：

- 有可选 feature 的库：加跑 `cargo check --workspace --no-default-features`（以及 `alloc`/`std` 等关键组合），交叉目标 `no_std` 库先 `rustup target add <target>` 再 `cargo check --target <target>`。
- 声明了 MSRV 的 crate：加一个固定到该 MSRV 版本工具链的 CI job 跑 `cargo check`/`cargo test`（注意旧工具链读取新 lockfile 格式版本的兼容问题，MSRV job 可先用兼容锁文件或单独的解析流程验证）。
- 库 crate 验证下游依赖解析：加一个不依赖提交版 `Cargo.lock` 的 job（如先 `cargo update` 再 `cargo test`）确认最新兼容依赖仍能编译测试通过。
- 跨平台代码（含 `#[cfg(target_os = ...)]`）：交叉 `cargo check --target ...` 验证能编译，有条件时在对应平台 runner 实际运行测试（交叉编译通过不等于在目标平台运行正确）。

CI 工具链与运行纪律（3 条即可）：

- 工具链固定与更新的平衡：`rust-toolchain.toml` 写具体版本（如 `1.85`）或带日期 `nightly-YYYY-MM-DD` 可保证构建可重复、把升级隔离成独立变更；主 CI 跟 `stable` 加独立 MSRV job 则更早发现新编译器/lint 问题。按项目发布策略选其一并写明，不搞「永远只用浮动 `stable` 且禁止 lockfile」或「永远钉死永不升级工具链」两种极端。nightly 专属 feature 项目固定到具体日期 `nightly-YYYY-MM-DD`。
- 持续确定性：flaky 测试优先查根因修复（并发时序、共享临时文件、环境依赖），长期无法修复的隔离到非阻塞定期 job 并跟踪 issue；门禁一旦红了就修根因，避免长期容忍「这个 job 失败是正常的」导致新回归被噪音淹没（合并门禁保持必需状态，不滥用 `continue-on-error`）。
- 公共仓库 CI 安全：新外部贡献者的 PR 触发的 job 不应拿到写权限 `GITHUB_TOKEN`、部署密钥或云凭据；第三方 action/脚本优先钉到 commit SHA 或固定版本，最小化 job 权限（默认 `contents: read`）；别在不可信 PR 代码上跑带 secret 的 `pull_request_target` 工作流。
