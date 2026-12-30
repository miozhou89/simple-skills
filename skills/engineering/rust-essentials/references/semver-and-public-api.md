# 语义化版本、公共 API 面与依赖重导出

## 适用场景

给 crate 定版本号与依赖版本区间、判断某项 API 改动是否 breaking change、设计模块可见性与导入方式，或处理公共签名暴露第三方 crate 类型导致的多版本冲突。

## 核心规则

- 按 SemVer 定版本：不兼容变更升主版本，向后兼容的新功能升次版本，向后兼容的修复升补丁版本。已发布的版本内容不可修改（crates.io 拒绝重复版本号，问题修复发新补丁版本，不移动已发布 Git tag）。`0.y.z` 视为未稳定 API：Cargo 以最左非零段为兼容边界（`0.2.x`→`0.3.0` 和 `0.0.4`→`0.0.5` 都可视为不兼容）。不要因为怕升 1.0 长期停在 `0.x` 而丢掉三级版本表达能力。
- Cargo 依赖版本写法默认用 caret 简写：`"1.4.3"` 与 `"^1.4.3"` 等价（接受 `>=1.4.3, <2.0.0`），`"1.4"` 同理（接受 `>=1.4, <2.0.0`）；`"~1.2.3"` 只允许补丁号变化；`"=1.2.3"` 精确锁死单个版本（缩小与依赖图中其他 crate 的版本重叠、挡住安全补丁，慎用）；`"1.2.*"` 限定次版本系列；`"*"` 允许任意版本（包括未来主版本），crates.io 拒绝发布带 `"*"` 依赖的包，避免使用。
- 对外可见性默认最小化：不写 `pub` 为默认（本模块及子模块可见），crate 内跨模块共享用 `pub(crate)`，确属对外契约才写 `pub`。用私有子模块加 `pub use` 重导出对外类型，隐藏内部模块目录结构；公开 `struct` 的字段仍需单独写 `pub` 才可见（`pub enum` 变体及字段、`pub trait` 方法跟随类型公开）。公开字段优先改私有并暴露必要方法，保留以后换内部实现的自由。私有项改公有通常兼容，但新增公开名可能与调用方的通配符导入或其他 trait 方法撞名，「完全不影响任何用户」的说法不成立。遇到私有函数 `dead_code` 警告时优先删除或使用它，不要为了消警告顺手加 `pub` 把内部细节变成公共承诺。
- 导入策略：对外部 crate 写显式具名 `use`，避免 `use somecrate::*`。通配符导入会把上游次版本新增的同名 trait 引入作用域，若其方法与本地已有方法同名就会触发 E0034 方法歧义（普通同名类型定义则本地类型优先，不一定报错）。明确例外：`#[cfg(test)]` 模块里的 `use super::*;`、自己控制的模块集中重导出 `pub use thing::*;`、crate 专门提供的 `prelude::*`。不要为了让通配符导入「安全」而去把依赖版本用 `=` 锁死，那会放弃次版本更新。
- `#[non_exhaustive]` 保留演进空间：标记在 `enum` 上表示下游 `match` 必须带 `_` 兜底分支，标记在 `struct` 上表示下游不能用结构体字面量构造或不可穷尽解构。该标记只约束**下游 crate**：在定义它的本 crate 内 `match` 仍须列出全部变体，此时写 `_` 会触发 `unreachable_patterns` 警告（1.101 实测）。
- 下列改动通常属于破坏性变更（1.x 下需升主版本，或按 `0.y.z` 规则升相应非零段）：
  - 删除/重命名公开类型、函数、字段、变体，修改公开函数或方法的参数与返回类型。
  - 给非 `non_exhaustive` 的 `enum` 新增变体（破坏下游穷尽 `match`）。
  - 给 `struct` 新增字段（破坏下游不带 `..` 的结构体字面量初始化；用 `..base` 更新语法的构造点不受影响）。
  - 新给已公开的 `enum` 或 `struct` 补加 `non_exhaustive`（本身破坏现有下游 `match`/字面量构造，应在初次发布需要演进空间时就加好）。
  - 把 `trait` 从对象安全改为非对象安全（破坏已有 `&dyn Trait` 使用）。
  - 给 `trait` 增加 blanket 实现（`impl<T: ...> Trait for T`），可能与下游已有的具体 `impl Trait` 冲突（E0119）。
  - 给已发布 `trait` 新增默认实现方法：对实现者编译通常兼容（不要求补写方法），但若实现者其他 trait 已有同名方法，调用点可能出现 E0034 歧义——发布前检查高频方法名，必要时给出消歧写法 `<T as Trait>::m()` 或 UFCS。
- 许可证变更、增删默认启用 feature 集合（`default`）、提高最低支持 Rust 版本（MSRV）没有统一的 SemVer 强制归类，crate 应在文档声明自己的版本政策。建议在 `[package]` 写明 `rust-version`：Cargo 1.78+ 生成 lockfile 和 1.79+ 的 `cargo add` 已考虑 `rust-version`，Rust 1.84+ 的 resolver v3（2024 edition 默认）把 `resolver.incompatible-rust-versions` 默认设为 `fallback`，解析依赖时优先选不高于项目 Rust 版本要求的依赖版本。CI 应配独立的 MSRV 工具链构建任务。
- 用工具减少人工漏判：发布前用 `cargo-semver-checks` 对比两个版本公开 API 的机械兼容性（第三方子命令，需单独安装，仓库 CI 里同样要先装工具）；它不能覆盖许可证、MSRV 和运行时行为变化。需要破坏变更时走「先在小版本发布新 API 并把旧 API 标 `#[deprecated]` 附迁移说明，再在主版本移除旧 API」的过渡流程，避免把长期可用的 API 无预警删除。
- 公共 API 暴露其他 crate 的类型或 trait（如函数签名含第三方类型、泛型约束要求第三方 trait）时，考虑在库根 `pub use` 重导出该依赖 crate（`pub use some_dep;`）或关键类型/trait，让调用方直接通过你的 crate 拿到与内部完全一致的依赖版本和构造函数：
  - Cargo 允许同一 crate 的不同不兼容版本同时进入依赖图，编译器把它们视为不同的 crate 类型；调用方把自己依赖的另一个主版本（甚至同一版本不同来源，如 `path` 与 registry 同名包）的实例传给你的函数，会出现「类型明明实现了该 trait 却报 `E0277`」的困惑。重导出能让调用方不再拿错版本。
  - 代价是该依赖成为**公共依赖**：它的主版本升级迫使你的 crate 也升主版本（破坏 SemVer 兼容）。只把调用方确实需要直接构造/使用的依赖放进公共签名；内部实现细节用的依赖留在函数体内部，不向签名泄漏。
  - 若调用方已被多版本困住且库作者无法立刻改，让调用方在直接依赖声明中写与库兼容的版本要求；仅当确实需要在自己的代码中同时操作两个版本时，才用 Cargo 依赖 `package` 重命名（如 `dep_old = { package = "foo", version = "1" }`、`dep_new = { package = "foo", version = "2" }`）在同一 crate 里以两个别名分别引入——不需要为此另建中间包装 crate。

## 代码模式

模块路径收敛、私有字段与 `non_exhaustive` 下游匹配：

```rust
mod imp {
    #[derive(Debug)]
    pub struct Config {
        pub port: u16,
        pub(crate) retries: u8,
    }

    impl Config {
        pub fn new(port: u16) -> Self {
            Self { port, retries: 3 }
        }

        pub fn retries(&self) -> u8 {
            self.retries
        }
    }
}

// 对外只暴露重导出路径，隐藏 imp 模块内部结构。
pub use imp::Config;

#[non_exhaustive]
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Status {
    Ready,
    Busy,
}

pub fn status_label(s: Status) -> &'static str {
    // 本 crate 内匹配 non_exhaustive 枚举仍须穷举全部变体，不写 `_`（否则触发 unreachable_patterns）。
    match s {
        Status::Ready => "ready",
        Status::Busy => "busy",
    }
}

fn main() {
    let cfg = Config::new(8080);
    assert_eq!(cfg.port, 8080);
    assert_eq!(cfg.retries(), 3);
    assert_eq!(status_label(Status::Ready), "ready");
}
```

依赖重命名的 `Cargo.toml` 写法（同时引入同一 crate 的两个不兼容主版本到同一 crate 内）：

```toml
[dependencies]
foo_v1 = { package = "foo", version = "1" }
foo_v2 = { package = "foo", version = "2" }
```
