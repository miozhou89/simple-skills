# 宏的取舍与公共接口文档

## 适用场景

判断一段重复代码该用函数、泛型还是宏实现；排查 `macro_rules!` 作用域、卫生性、重复求值或隐藏控制流问题；撰写和维护公共 API 的 rustdoc 文档注释。

## 宏的取舍与常见陷阱

- 选型顺序：普通函数（同一类型的不同值）→ 带 trait 约束的泛型（同一行为的不同类型）→ 声明宏 `macro_rules!`（结构性重复、标识符/类型/模式语法生成）→ 过程宏（属性/派生或声明宏难以表达的复杂代码生成）。宏在调用处展开，错误信息定位、IDE 跳转、`rustfmt` 格式化和代码体积都比普通代码差，只在没有更简单的手段保持代码一致时才写。
- 现成宏/派生库优先：给枚举生成字符串/数值互转先看 `strum`、`num_enum` 等现成 crate；`Debug`/`Clone`/`Serialize`/`Error` 用标准 `derive` 或对应生态派生宏（如 `thiserror`），不要为每个结构体自写生成新类型的过程宏（过程宏必须放在独立的 `proc-macro` crate 中，并增加 `syn`/`quote`/`proc-macro2` 编译依赖；能通过声明宏模式匹配解决的语法先别上过程宏）。
- 卫生性（hygiene）：声明宏内部定义的局部变量有独立语法上下文，不会意外遮蔽调用方的同名变量；反过来宏体里直接写 `x` 也**不会**捕获调用方作用域里的 `x`（找不到定义会报 E0425）——需要操作外部值时通过宏参数传入（如 `$x:ident` 接收变量名、`$x:expr` 接收表达式）。
- 防止实参重复求值：宏参数是语法片段而非函数实参值，若 `$e` 在宏体中出现多次，传入带副作用的表达式（如 `$e` 为 `{ n += 1; n }` 或函数调用）会被执行多次。需要在宏内多次使用时，在展开块内先绑定一次 `let v = $e;` 再使用 `v`（借助卫生性不会与外部 `v` 冲突）。宏参数本身不会因调用而自动按函数规则移动（如 `$x` 展开为 `x.field` 可能直接原地修改或移动字段），显式标注需要引用时的调用形式（如 `my_macro!(&list)`）比宏内偷偷取引用更不易误导调用者。
- 不隐藏非局部控制流：避免在宏展开体里藏裸 `return`、`break`、`continue` 或 `?` 让调用者误以为只是普通表达式。需要报告失败时让宏返回 `Result`/`Option` 或错误枚举值，由调用方自己写 `macro_call!(...)?`，控制流一眼可见。同时避免在宏内隐式包引用/解引用改变类型推断直觉。
- 作用域与导出路径：
  - 同一模块内直接用名字调用 `macro_rules!` 遵循**文本顺序**（定义点之后的代码才能用）。把 `#[macro_use]` 模块随意移到文件后面可能改变宏可见性导致编译失败，格式化或整理文件顶部声明时不要自动挪动 `#[macro_use]` 模块位置。
  - `#[macro_export]` 会把宏导出到当前 **crate 根**路径，而不是定义所在的模块路径（定义在 `mod sub` 里，外部路径也是 `crate::name!`）。用 `use crate::name;` 导入后调用，或直接写 `crate::name!(...)` 路径调用更明确；用 `use` 路径导入的宏按路径解析，不受模块内文本定义顺序限制。
- 格式化/日志类宏直接转发 `format_args!`，复用标准格式串语法与编译期类型检查，不要发明自己的 `{name}` 格式解析规则。调试宏展开安装并运行 `cargo expand`（第三方子命令需 `cargo install cargo-expand`），它能展示宏展开后的完整代码和属性宏结果。

## 宏代码模式

```rust
macro_rules! square_once {
    ($e:expr) => {{
        // 只求值一次；宏内的 v 因卫生性不会与外部同名 v 冲突。
        let v = $e;
        v * v
    }};
}

#[derive(Debug, PartialEq, Eq)]
pub struct CheckError(pub &'static str);

macro_rules! ensure {
    ($cond:expr, $msg:literal) => {
        if $cond {
            Ok(())
        } else {
            Err(CheckError($msg))
        }
    };
}

macro_rules! my_log {
    ($($arg:tt)*) => {
        // 转发给标准 format_args!，保持与 format!/println! 一致的格式规则。
        eprintln!("[log {}] {}", line!(), format_args!($($arg)*));
    };
}

pub fn validate_positive(n: i32) -> Result<(), CheckError> {
    // 宏返回 Result，错误传播 ? 由调用处显式写出。
    ensure!(n > 0, "n must be positive")?;
    Ok(())
}

fn main() {
    let mut n = 1;
    let squared = square_once!({
        n += 1;
        n
    });
    assert_eq!((n, squared), (2, 4));

    assert_eq!(validate_positive(5), Ok(()));
    assert_eq!(validate_positive(0), Err(CheckError("n must be positive")));

    my_log!("initialized");
    my_log!("count = {}", 3);
}
```

## 公共接口文档规则

- 用 `///` 给公共类型、函数、trait 等写条目文档，用 `//!` 写 crate 根或模块的顶层概述（`//!` 只放在文件或模块块的最开头、所有条目之前）。面向外部使用者的公共接口值得写文档，但内容必须比签名本身多信息：
  - 写代码看不出的契约：前置条件、单位与取值范围、不变量、复杂度或行为边界、可能引起意外的副作用与等价关系；引用相关类型/条目用 `` [`SomeType`] `` intra-doc 链接（生成超链接），行内代码标识符和片段用反引号。
  - 按风险补标准段落：用法不直观时写 `# Examples`（用复数标题符合 rustdoc 惯例；`///` 中代码块默认作为 doctest 随 `cargo test` 编译运行，注意 doctest 默认在外部 crate 上下文执行只能调公共 API）；可能 panic 时写 `# Panics` 触发条件；返回 `Result` 时写 `# Errors` 列出返回 `Err` 的条件；`pub unsafe fn` 必须写 `# Safety` 调用方安全要求（默认 `warn` 的 `clippy::missing_safety_doc` 会检查）。
  - **不要**复述签名能直接读出的信息（如「`a`：不可变引用」「返回一个 `bool`」）——这类注释在签名重构（如改为通过 `&mut` 原地输出）后不会编译报错，容易静默过期误导用户。也不要描述远端某个调用方文件（如 `hits.rs`）怎么调本函数，写本函数自身「做什么、为什么这样约束」。
- 链接与检查工具：
  - 失效的 intra-doc link 默认触发 `rustdoc::broken_intra_doc_links` 警告（`warn` by default，`cargo doc` 退出码仍为 0）。CI 中要让它拦截合并，用 `RUSTDOCFLAGS="-Dwarnings" cargo doc --workspace --no-deps` 把 rustdoc 警告升级为失败，不必在库源码顶层加 `#![deny(broken_intra_doc_links)]`。写完后可用 `cargo doc --no-deps` 生成并抽查（不要在无显示环境的 CI/agent 命令里依赖 `--open` 弹浏览器）。
  - `#![warn(missing_docs)]` 按需开启：强制为每个公开项写注释容易逼出低质量填充句，只在你团队能坚持写好注释的库上开启。改公共 API 签名时顺手同步文档示例和 `# Examples`/`# Panics`/`# Errors`。
  - 发布站点内容来源不同：`docs.rs` 顶层页来自 `cargo doc` 的 crate 根文档（`src/lib.rs` 的 `//!` 和文档注释），`crates.io` 包首页默认展示仓库 `README.md`（可被 `Cargo.toml` 的 `readme` 字段指定）——只写一边不会自动同步到另一边，保持两处定位区分（`//!` 写给准备使用的开发者 API 用法，`README.md` 帮选型者判断要不要引入）。
