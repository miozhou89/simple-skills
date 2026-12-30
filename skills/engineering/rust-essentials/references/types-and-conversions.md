# 类型转换与构造入口

## 适用场景

设计领域值的 `From`/`TryFrom` 转换、泛型入参的转换约束、整数窄化与 `as` 取舍、用 newtype 区分同底层类型的领域量，或为字段较多的结构体设计默认值与构造入口。

## 核心规则

- 转换保证成功时只实现 `From<T>`，不要手写 `Into<U>`：标准库提供泛型实现 `impl<T, U: From<T>> Into<U> for T`，实现 `From` 会自动获得 `Into`，手写 `Into` 会触发默认告警 `clippy::from_over_into`。
- 转换可能失败时实现 `TryFrom<T>` 并指定 `Error` 类型，返回 `Result` 把失败处理交给调用方，不在转换内部 `.unwrap()`。不要对已有无损 `From` 的类型改用 `try_from`/`try_into`，否则触发默认告警 `clippy::unnecessary_fallible_conversions`（Clippy 1.101 实测触发）。
- 函数入参希望同时接受「目标类型本身」和「可转成目标类型的源类型」时，泛型约束写 `Into<U>`（参数写 `impl Into<U>` 或 `<T: Into<U>>`）：标准库自反实现 `impl<T> From<T> for T` 使 `T: Into<T>` 恒成立。注意参数位置 `impl Into<U>` 是匿名泛型参数，调用方不能写 `func::<Src>(x)` 指定类型参数，需要显式 turbofish 时用具名泛型 `<T: Into<U>>`。
- 整数转换优先用 `From`（无损扩宽）和 `TryFrom`（可能失败的窄化），不要图短用 `as` 做窄化或有符号转换：`as` 会静默截断或回绕。Clippy 的 `cast_possible_truncation`/`cast_sign_loss` 等 `cast_*` 检查属 `pedantic`/`restriction` 组默认关闭，`as_conversions`（检查一切 `as`）也默认关闭；确需严格禁用裸 `as` 时在项目 lint 配置中开启对应项并评估误报，不要默认全开。
- 区分同底层类型的不同单位或语义用单字段元组结构体（newtype），不要用 `pub type X = T` 类型别名替代：`type` 别名不创建新类型，编译器仍允许混用。需要给外部类型实现外部 trait（孤儿规则报 E0117）时也可用本地 newtype 包装。单位换算封装进 `From` 实现，避免散落各调用点。只有需要与内部类型保持相同内存/ABI 表示（如 FFI 传参）时才加 `#[repr(transparent)]`。
- 包装外部类型为序列化目的服务且使用 `serde` 时，先看 `serde` 的 remote derive（`#[serde(remote = "...")]`）能否直接解决，再决定是否手写 newtype 包装和全部转发方法。
- 构造入口取舍：字段都有合理默认值且多为可选时，用 `#[derive(Default)]` 配合 `..Default::default()` 结构体更新语法；必填字段没有合理默认值时把必填项放进 `new(必填...)` 参数，可选字段提供链式 setter。写少量 setter 不需要为此新增 builder crate，项目 `Cargo.toml` 已有 builder 依赖或样板量很大时再考虑复用/引入。

## 代码模式

```rust
use std::fmt;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Port(u16);

impl From<u16> for Port {
    fn from(v: u16) -> Self {
        Self(v)
    }
}

impl fmt::Display for Port {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}", self.0)
    }
}

pub fn is_well_known_port(p: impl Into<Port>) -> bool {
    p.into().0 < 1024
}

pub fn narrow_port(v: u32) -> Result<Port, std::num::TryFromIntError> {
    // 窄化可能失败，用 try_from 显式暴露失败，不用 `as u16` 静默截断。
    Ok(Port(u16::try_from(v)?))
}

fn main() {
    // 同时接受 Port 实例和 u16 源值（也接受无后缀整数字面量，由唯一 From 实现推断）。
    assert!(is_well_known_port(Port(443)));
    assert!(is_well_known_port(80u16));
    assert!(!is_well_known_port(8080u16));

    assert_eq!(narrow_port(8080).unwrap().to_string(), "8080");
    assert!(narrow_port(70_000).is_err());
}
```

## 边界与误报提醒

- 泛型入参写 `Into<U>` 虽然灵活，但函数签名会变成泛型（无法不指定泛型参数直接取函数指针给特定实例，除非强制实例化）；简单内部函数直接收具体类型更清晰。
- 用 `enum` 区分布尔语义还是 newtype 包 `bool`：长期保持二值语义时用 newtype（如 `DoubleSided(pub bool)`）即可；未来可能出现两种以上状态时用带变体的 `enum`（如 `Both`/`Single`），避免新增枚举变体破坏下游穷尽 `match`（见 `semver-and-public-api.md`）。
