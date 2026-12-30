# `no_std` 兼容库设计

## 适用场景

让 Rust 库 crate 能在嵌入式固件、引导程序或内核等无完整标准库环境复用；处理 `#![no_std]` 下 `Vec`/`Box`/`Error`/`Arc` 找不到的问题；为 `std`/`alloc` 能力设计可累加 feature 并用 CI 验证。

## 核心规则（均经本地 Rust 1.101 交叉编译验证）

- 分清三层可用模块：`core` 永远可用且不分配（`Option`/`Result`、迭代器、切片、`core::error::Error` 等）；`alloc` 提供堆容器与智能指针（`alloc::boxed::Box`、`alloc::vec::Vec`、`alloc::string::String`、`alloc::format!`、`alloc::collections::BTreeMap`/`BTreeSet`、`alloc::rc::Rc`）；`std` 提供 OS 服务（文件/网络/进程/线程、`std::sync::Mutex`、`HashMap`/`HashSet` 默认随机种子）。`core`/`alloc` 里的类型与 `std` 里对应类型是同一个定义，`std` 只是重导出，替换路径不改变类型身份。
- `#![no_std]` 只移除 `std` prelude，编译器仍然自动注入 **`core` prelude**（`Option`/`Some`/`None`/`Result`/`Ok`/`Err`、`Clone`/`Copy`/`Drop`、`Iterator`/`IntoIterator` 及 `str` 方法等无需手动 `use`——在 `thumbv6m-none-eabi` 上纯 `core` 代码已实测编译通过）。只有 `alloc` 和显式跨层路径才需要写 `use alloc::...`。
- 使用 `alloc` 必须在 crate 根声明 `extern crate alloc;`：即使在 2024 edition 下也必须写（本地实测省略报 `E0433: cannot find module or crate 'alloc'`），按需用 `#[cfg(feature = "alloc")] extern crate alloc;` 门控。
- `alloc` 环境的真实缺口不要凭经验猜：
  - 没有 `HashMap`/`HashSet`：标准哈希容器默认 `RandomState` 需要 OS 提供随机种子防碰撞 DoS，`alloc` 不假设有 OS。键有全序且能接受 `O(log n)` 时迁到 `BTreeMap`/`BTreeSet`；确需哈希表用 `hashbrown`（配自定义无 OS 哈希器）或 `HashMap` 的 `std` feature。
  - 没有 `alloc::sync`（也就没有 `Arc`）：`Arc` 所在的 `alloc::sync` 模块要求目标具备指针宽度 CAS 原子能力（`#[cfg(target_has_atomic = "ptr")]`）。在无原子目标如 `thumbv6m-none-eabi`（ARMv6-M 无 LDREX/STREX 原子指令）上交叉编译 `use alloc::sync::Arc` 实测报 `E0432: unresolved import 'alloc::sync'`，编译器注明 `alloc::sync` is configured out（gated behind `ptr` feature）。这类目标上跨所有权共享用单线程 `Rc`，并发共享需要平台临界区方案（如 `critical-section` crate 或关中断临界区），同步原语可选支持该目标原子能力的 `spin` 等 crate（先核对目标原子宽度）。
  - 查目标实际原子能力不要猜 `rustc --print cfg --target <triple>` 之外的印象：运行 `rustc --print cfg --target thumbv6m-none-eabi | grep '^target_has_atomic='` 可以看到无输出，而 x86_64 有 `8`/`16`/`32`/`64`/`ptr`。
- 用**正向可累加 feature** 隔离 `std` 和 `alloc`：`default = ["std"]`、`std = ["alloc"]`、`alloc = []`，crate 根写 `#![cfg_attr(not(feature = "std"), no_std)]`。不要定义负向 `no_std`/`no_alloc` feature（违背 feature 并集可累加性，见 `cargo-deps-and-features.md`）。同时检查所有依赖：rustc 在默认 host 目标下编译不会因为你 `#![no_std]` 就替你把「依赖链里某个库链接了 `std`」报成错误，必须到无 `std` 目标上交叉编译才能暴露。
- 交叉验证只需 `cargo check`（不链接可执行文件，不需要目标链接器或 QEMU 运行环境）：用 rustup 环境先 `rustup target add <target>` 安装目标 `core`/`alloc` 组件（默认只装宿主目标），再跑 `cargo check --target <target>`。宿主目标下分别验证 default、`--no-default-features`、`--no-default-features --features alloc`，再到无 `std` 目标验证 `--no-default-features` 与 `--features alloc`。
- `Error` 与 `no_std`：`core::error::Error` 自 Rust 1.81 起稳定，在纯 `core` 和 `no_std`+`alloc` 下都能直接实现（本地在 `thumbv6m-none-eabi` 交叉编译实测通过），MSRV ≥ 1.81 时直接用它即可。判断某个 API 在 `no_std` 下是否可用直接看官方文档页的稳定版本标记，不用查看源码跳转路径来猜测。
- 有限堆与可错分配：
  - 稳定版可错分配主力是 `try_reserve`/`try_reserve_exact`：先 `try_reserve_exact(n)?` 成功预留容量，再循环 `push` 不再触发分配。`Box::try_new` 在 Rust 1.101 稳定版上仍是 nightly（本地实测报 `E0658` `allocator_ext`），`Vec` 也没有稳定的 `try_push` 方法。
  - 需要自定义/固定堆分配器时，Rust 1.100 起已稳定自定义分配器接口 `core::alloc::Allocator`（`std::alloc::Allocator` 同源）及 `Box::new_in`、`Vec::new_in`/`Vec::with_capacity_in`（本地在 `no_std` 的 `thumbv6m-none-eabi` 上用 `alloc::alloc::Global` 实测 `Box::new_in`/`Vec::new_in` 交叉编译通过），仍非稳定的有 fallible `try_new` 系列要区分清楚。
  - 分配失败默认不是普通可恢复 panic：链接 `std` 时 `std::alloc::handle_alloc_error` 默认行为是打印消息后 **abort 进程（不 unwind）**（官方 `handle_alloc_error` 文档确认，`catch_unwind` 捕获不到），`no_std` 下由分配错误处理实现决定。因此 `try_reserve` 返回的 `Result` 才是有限堆环境里可编程处理的恢复路径，别依赖捕获 OOM panic 恢复运行。

## 代码模式

以下代码块已在本地分别用 `rustc` 按「host 开 `std`」「host 只开 `alloc`（`no_std`）」「`thumbv6m-none-eabi` 只开 `alloc`（`no_std`）」三种配置编译验证：

```rust
#![cfg_attr(not(feature = "std"), no_std)]

#[cfg(feature = "alloc")]
extern crate alloc;

use core::fmt;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct BufferError;

impl fmt::Display for BufferError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str("buffer allocation failed")
    }
}

// Rust 1.81+：core::error::Error 在 no_std 下稳定可用。
impl core::error::Error for BufferError {}

pub fn first_or_default(values: &[u32], default: u32) -> u32 {
    // core prelude 已自动导入 Option，无需 use core::option::Option。
    values.first().copied().unwrap_or(default)
}

#[cfg(feature = "alloc")]
pub fn build_filled(count: usize, value: u32) -> Result<alloc::vec::Vec<u32>, BufferError> {
    let mut v = alloc::vec::Vec::new();
    // 先可错预留，后续 push 在预留容量内不再分配。
    v.try_reserve_exact(count).map_err(|_| BufferError)?;
    v.resize(count, value);
    Ok(v)
}
```

配套 `Cargo.toml` feature 声明：

```toml
[features]
default = ["std"]
std = ["alloc"]
alloc = []
```

对应的 CI/本地验证命令（`cargo check` 交叉检查不需要目标链接器）：

```sh
cargo check
cargo check --no-default-features
cargo check --no-default-features --features alloc
rustup target add thumbv6m-none-eabi
cargo check --target thumbv6m-none-eabi --no-default-features
cargo check --target thumbv6m-none-eabi --no-default-features --features alloc
```

## 边界说明

- 本文聚焦让**库 crate** 兼容 `no_std`；构建独立 `no_std` 可执行文件（固件/引导程序）还涉及链接脚本、入口符号、panic handler 与 `#[alloc_error_handler]`/全局分配器配置，超出库改造范围，应参考嵌入式专用文档（如 The Embedonomicon）和具体 HAL 板级支持包（BSP）。
