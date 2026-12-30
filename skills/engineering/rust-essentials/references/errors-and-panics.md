# 错误类型与 panic 边界

## 适用场景

设计 `Result<T, E>` 的 `E`、组合多种子库错误、在库/应用/`no_std` 之间选择错误方案，或评审库代码中的 `panic!`/`unwrap`/`catch_unwind` 使用边界。

## 核心规则

- 错误类型实现 `Error` trait（前置约束 `Debug + Display`）。`core::error::Error` 自 **Rust 1.81** 起稳定，与 `std::error::Error` 是同一个 trait，`no_std` 代码可直接实现它，不需要再怀疑 `core` 版本是否可用（仅 MSRV < 1.81 的旧项目需条件处理）。覆盖 `source()` 返回嵌套子错误（默认返回 `None`），无子错误时不返回 `Some`。
- 不要把 `String` 或 `type MyError = String` 当错误类型：`String` 没实现 `Error`，且 `Error` 与 `String` 都是外部定义，孤儿规则（E0117）禁止给 `String` 实现 `Error`，类型别名也不产生新类型。极简单场景用包 `String` 的 newtype 并实现 `Display` + `Error` 即可，但要注意转成 `String` 会丢失原始错误类型与错误链。
- 库公共 API 若调用方需要按错误类别分支处理，用具体 `enum` 保存原始子错误值（如 `Io(std::io::Error)`），为每个子错误实现 `From<子错误> for 错误enum`，让本库和用户代码的 `?` 都能自动转换而不写满 `.map_err(...)`，同时替受孤儿规则限制的下游用户补上 `From`。手写 `Display`/`Error`/`From` 样板多时用 `thiserror` 派生：它只生成 impl，公开 API 不暴露 `thiserror` 类型。
- 应用程序做错误聚合与向上展示优先 `anyhow::Error`（基于 trait 对象擦除并保留上下文链与回溯）。库公共 API 避免直接返回 `anyhow::Error` 或 `Box<dyn Error>` 把类型擦除强加给下游；把底层错误用 `map_err(|e| e.to_string())` 压成字符串同样会切断 `source()` 错误链。
- 不要给包装 `Box<dyn Error>` 的错误类型写泛型 `impl<E: Error + 'static> From<E> for MyError`：它会与标准库自反实现 `impl<T> From<T> for T` 冲突，报 `E0119`（本地 Rust 1.101 实测冲突在 `From<MyError>`）。需要类型擦除时用 `anyhow`，或给枚举变体写非泛型的具体 `From` 实现。
- panic 使用边界：库中可预见的外部输入错误返回 `Result`；错误传播的终点（可控的 `main`）、内部不变量破坏或极罕见损坏状态可用 `panic!`/`expect`（在 `# Panics` 文档中写明）。评审隐性 panic 不要只搜 `panic!`，还要看 `unwrap`/`expect`/`unreachable!`、切片 `v[i]` 越界、`x / y` 除零。
- `catch_unwind` 不用作业务异常恢复：它受项目 `panic` 配置和平台 unwind 支持限制（如默认配置的 `wasm32-unknown-unknown` 和 WASI 为 `panic=abort`，`catch_unwind` 捕获不到），且若 panic 发生在修改数据结构中途，捕获后内部不变量可能已损坏。`catch_unwind` 的正当用途是边界保护——例如在导出给 C 的函数内部把 panic 转成错误码，防止进程直接 abort（见 `ffi-and-bindgen.md`）。

## 代码模式

库错误枚举（不用 `thiserror` 的零依赖写法；有依赖时可用 `thiserror` 生成同样结构）：

```rust
use std::error::Error;
use std::fmt;

#[derive(Debug)]
pub enum ParseLineError {
    Int(std::num::ParseIntError),
    EmptyLine,
}

impl fmt::Display for ParseLineError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Int(e) => write!(f, "invalid integer: {e}"),
            Self::EmptyLine => write!(f, "expected non-empty line"),
        }
    }
}

impl Error for ParseLineError {
    fn source(&self) -> Option<&(dyn Error + 'static)> {
        match self {
            Self::Int(e) => Some(e),
            Self::EmptyLine => None,
        }
    }
}

impl From<std::num::ParseIntError> for ParseLineError {
    fn from(e: std::num::ParseIntError) -> Self {
        Self::Int(e)
    }
}

pub fn parse_first_int(input: &str) -> Result<i32, ParseLineError> {
    let first = input.lines().next().ok_or(ParseLineError::EmptyLine)?;
    // `?` 自动调用 From<ParseIntError> 把子错误转成 ParseLineError。
    Ok(first.trim().parse::<i32>()?)
}

fn main() {
    assert_eq!(parse_first_int(" 42 \n99").unwrap(), 42);
    assert!(matches!(parse_first_int(""), Err(ParseLineError::EmptyLine)));

    let err = parse_first_int("abc").unwrap_err();
    assert!(err.source().is_some());
    assert!(format!("{err}").contains("invalid integer"));
}
```

在边界入口拦截 panic 转成返回值，避免 panic 越出调用边界：

```rust
use std::panic::{catch_unwind, AssertUnwindSafe};

pub fn guarded_divide(a: i64, b: i64) -> Option<i64> {
    // 默认 panic=unwind 配置下，除零或 i64::MIN / -1 溢出 panic 会被 catch_unwind 捕获。
    catch_unwind(AssertUnwindSafe(|| a / b)).ok()
}

fn main() {
    assert_eq!(guarded_divide(10, 2), Some(5));
    assert_eq!(guarded_divide(1, 0), None);
    assert_eq!(guarded_divide(i64::MIN, -1), None);
}
```

## 边界与例外

- 库代码能否安全捕获 panic 继续复用对象取决于不变量是否在 unwind 前被破坏；能用返回 `Result` 解决的错误不要依赖 unwind 控制流。若 `Cargo.toml` 配了 `panic = "abort"`，`catch_unwind` 完全不会执行捕获分支。
- `no_std` + `alloc` 环境中 `thiserror`（2.x 支持 `no_std`）能否使用取决于其当前 feature 配置，引入前核对项目 MSRV 与 feature；零依赖手写 `Display` + `core::error::Error` 永远可用。
