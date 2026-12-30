---
name: rust-essentials
description: 指导 Rust 代码的编写、重构、排查编译报错、格式化与评审。
---

# Rust 编码、重构与评审

## 定位与前提

本技能提供 Rust 代码编写、重构、编译报错排查与评审中非显而易见的决策规则，参考细节放在 `references/` 下按需读取。遵循以下前提：

- **以项目配置与工具链实际输出为准**：先查 `Cargo.toml` 的 `edition`（Rust 1.85 起 `cargo new` 默认为 2024 edition）、`rust-version`（MSRV）、现有依赖与 feature。代码是否编译、测试是否通过、Clippy/rustfmt 是否满意以实际运行 `cargo`/`rustc`/`clippy` 结果为准，不凭文档示例或记忆声称通过。
- **规则服务于正确性与可维护性**：条目有例外，结合项目库/应用定位与 MSRV 判断；不为套模板引入用户未要求的新依赖，优先复用 `Cargo.toml` 已有 crate。
- **格式交给 `cargo fmt`**：以项目 `rustfmt.toml`、`style_edition` 和 `cargo fmt` 输出为准，不手工模仿排版规则，也不在评审中拿排版偏好阻塞合并（纯排版任务直接运行 `cargo fmt`）。

## 执行流程

1. **查代码与报错事实**：读相关 `.rs`、`Cargo.toml`、模块导出（`lib.rs`/`mod.rs`）与调用方，弄清是公共库还是应用/二进制、API 边界在哪里；有报错先读完整诊断（`error[E...]`、生命周期/借用标注、`help` 和 notes），区分编译器硬约束与风格 lint。
2. **按需读取 1～2 篇参考文件**：根据下方场景表选最相关的 1～2 篇读取，必要时再按文件内交叉引用补充 1 篇，不要一次全读。基础 Rust 语法或编译器诊断已直接给出改法的问题直接处理，不为小事加载一堆参考文件。
3. **落地修改并说明取舍**：保持既有语义，最小改动解决问题；对类型不变量、错误分层、`From`/`?`、生命周期、feature 并集、锁粒度、`unsafe`/FFI 边界等关键取舍简要写明理由与例外条件。
4. **运行最小验证并如实报告**：环境有 `cargo` 时按改动范围运行相关验证（如 `cargo check`、针对性 `cargo test` 与文档测试、`cargo clippy --all-targets -- -Dwarnings`、`cargo fmt --check`；`no_std`/feature 改动加 `--no-default-features` 或无 `std` target `cargo check`）。环境无工具链或某项未运行时明确写「未运行编译/测试验证」，绝不声称已通过。
5. **评审任务按影响排序报告**：内存安全/UB 与数据竞争 → 死锁与意外 panic → API 破坏与公共依赖泄漏 → 错误处理与类型设计 → 惯用法与工具链。每条写清文件与行号、触发条件与后果机制、具体改法，没有实质问题不凑数，不把测试模块里的 `unwrap`/`use super::*` 或合规的安全抽象包装（`Box`/`Arc`/`Mutex` 等内部含 `unsafe`）当错误误报。

## 场景路由

路径相对于本文件目录。只按当前任务需要加载对应参考文件。

| 任务 / 触发信号 | 参考文件 |
| --- | --- |
| 数值转换与 `as` 截断、`From`/`TryFrom`/`Into` 实现与泛型入参约束、单位或 ID 用 newtype 区分、多可选字段构造入口与 `Default` | [types-and-conversions.md](references/types-and-conversions.md) |
| 设计 `Result` 的错误类型、`String` 错误与孤儿规则、`From` 冲突 E0119、`thiserror`/`anyhow` 选型、错误链 `source()`、库代码 `panic` 边界与 `catch_unwind` | [errors-and-panics.md](references/errors-and-panics.md) |
| 泛型 `impl Trait` 还是 `dyn Trait`、trait 向上转型、对象安全（E0038、`Self` 返回值、`where Self: Sized`）、`derive` 与 `Eq`/`Hash`/`Ord`/`Copy` 契约、`Any`/`TypeId` 滥用 | [traits-and-objects.md](references/traits-and-objects.md) |
| 返回引用生命周期标注（E0106/E0597）、临时值与借用重叠（E0716/E0502）、`RefCell` 守卫 E0515、参数该收 `&T`/`AsRef`/`Borrow` 还是 `Cow`、结构体持有引用与 `.clone()`、多重索引与自引用结构体 | [borrow-and-lifetimes.md](references/borrow-and-lifetimes.md) |
| 编写/评审 `unsafe` 块与 SAFETY 注释、`unsafe_op_in_unsafe_fn`、`OnceLock`/`LazyLock` 替代手写全局初始化、`Drop`/RAII 资源释放与 `drop(x)`、文件锁、跨线程 `E0373` 与 `thread::scope`、锁反转与多字段锁一致性、`Send`/`Sync` | [unsafe-raii-concurrency.md](references/unsafe-raii-concurrency.md) |
| 发布 crate 定 SemVer 与 `0.y.z`、依赖版本区间（`^`/`~`/`=`/`*`）、`non_exhaustive`、破坏变更判断与 `#[deprecated]` 迁移、`pub`/`pub(crate)` 可见性收敛、通配符导入取舍、公共 API 暴露依赖类型导致 E0277 与 `pub use` 重导出、同 crate 多版本 `package` 重命名 | [semver-and-public-api.md](references/semver-and-public-api.md) |
| `Cargo.lock` 提交与打包策略、依赖多版本 `cargo tree` 排查、未使用依赖检查（内置 `unused_dependencies`/`cargo-udeps`）与 `cargo-deny`、供应链 `build.rs` 编译期风险、Cargo feature 并集与可累加性、`default-features = false` 失效、公共字段/trait 方法 feature 门控、`dep:` 与弱 feature、自定义 `cfg` 与 `unexpected_cfgs`/`check-cfg` | [cargo-deps-and-features.md](references/cargo-deps-and-features.md) |
| 该写函数/泛型还是 `macro_rules!`/过程宏、宏重复求值、卫生性、`return`/`?` 隐藏控制流、宏作用域顺序与 `#[macro_export]` 路径、`format_args!` 转发；写 `///`/`//!` 文档、`# Errors`/`# Panics`/`# Safety` 段落、内部文档链接失效、rustdoc 与 crates.io 首页来源 | [macros-and-docs.md](references/macros-and-docs.md) |
| 单测/集成/文档测试组合与 `unwrap`/`use super::*` 豁免、`#[should_panic]`、`examples/` 运行方式（`cargo test --examples` 不执行 `main`）、`criterion` 基准与 `black_box`、`cargo-fuzz`、Clippy 告警处理与 lint 分组/改名废弃、工具选型（Miri/`cargo-semver-checks`/`cargo llvm-cov` 等）与 CI 门禁搭建 | [testing-tools-and-ci.md](references/testing-tools-and-ci.md) |
| 让库 crate 兼容 `#![no_std]`、`core`/`alloc`/`std` 模块替换与 `extern crate alloc`、`no_std` 下 `Error`/`Arc` 可用性、正向 `std`/`alloc` feature、无 `std` 目标交叉编译 CI、有限堆 `try_reserve` 与可错/自定义分配器 | [no-std.md](references/no-std.md) |
| Rust 调 C 或导出给 C：`unsafe extern "C"` 与 `#[unsafe(no_mangle)]`、`#[repr(C)]` 与定宽整数、`CString`/`CStr`/`c"..."`、`Box::into_raw`/`from_raw` 与 malloc/free 配对、RAII FFI 包装、FFI panic abort 与 `catch_unwind`/`extern "C-unwind"`、`bindgen` 与 `bindgen-cli`/`libclang` 环境依赖、`build.rs` 生成绑定与 `-sys` 分层 | [ffi-and-bindgen.md](references/ffi-and-bindgen.md) |

