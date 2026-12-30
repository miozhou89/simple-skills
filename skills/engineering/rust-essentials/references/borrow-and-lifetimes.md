# 借用、生命周期与数据所有权

## 适用场景

函数返回借用引用的生命周期标注、临时值与 `RefCell` 守卫生命周期报错（E0716/E0515）、只读借用与拥有值参数类型选择，或为消除 `.clone()` 而评估结构体生命周期参数与自引用设计。

## 核心规则

- 生命周期标注描述引用存活范围的包含关系，不改变值的 drop 时机。NLL 让引用在最后一次使用后结束借用，但变量的析构仍在离开作用域时发生。省略规则在「一个输入生命周期映射到所有输出」和「`&self` 映射到输出」失效时（典型是多输入函数返回引用）必须显式写出生命周期名。
- 多输入返回引用时，**只在返回值确实可能借自任一输入**时才共用 `'a`。如果返回值只借自其中一个参数，把其他参数的生命周期省略（或单独命名），不要盲目照抄编译器 `help` 把所有引用参数改成同一个 `'a`——那会把返回值绑到最短输入的生命周期上，导致原本合法的调用报 E0597。标注生命周期名时避免引入只出现一次的 `'b`，否则触发默认告警 `clippy::needless_lifetimes`（1.101 实测）。
- 局部借用冲突先做最小重构，再考虑改类型：用 `let` 绑定把临时值寿命延长到块末尾（解决 E0716）、加内层 `{ ... }` 缩短借用重叠、拆中间变量定位 E0515 来源。反复给相似代码套人为 `{}` 块说明这段逻辑应抽成独立函数。从 `&mut Option<T>` 取出旧值用 `opt.take()`、`opt.replace(v)` 或 `std::mem::replace`，不要先 `*opt` 移动再赋值（E0507）。频繁手动搬移非 `Copy` 值时也可看 `std::mem::take`（要求 `T: Default`）。
- `RefCell` 把借用冲突检查移到运行时：已有活跃 `borrow()` 时调用 `borrow_mut()` 会 `panic!`（可用 `try_borrow`/`try_borrow_mut` 显式处理 `Result`）。`Ref<T>`/`RefMut<T>` 守卫本身有生命周期，闭包或 `.map(|r| r.borrow())` 里返回 `r.deref()` 会让引用比守卫活得久报 E0515；用 `match` 把守卫绑定在分支局部变量中，在分支内取 `&T` 传给消费函数。
- 只读参数与智能指针转换 trait 的选择：
  - 只需读连续序列/文本用 `&[T]`/`&str`，不要收 `&Vec<T>`/`&String`（无谓限制调用方传切片）。
  - 同一参数要兼容多种借用形式用 `AsRef<T>`（显式调用 `.as_ref()`，可实现多个目标）或 `Borrow<T>`（`HashMap`/`BTreeMap` 按键查询用 `Borrow` 保持键哈希/比较语义，如 `map.get("key")` 查 `String` 键）。`Deref`/`DerefMut` 只给真正的智能指针语义类型用，不要拿它当普通业务 struct 的隐式转换通道。
  - 偶尔需要修改/构造新值、其余情况只读借用时用 `Cow<'_, T>`（写时克隆）；`ToOwned` 转换引用为拥有副本总是复制，不需要统一拥有类型时优先 `Borrow`/`AsRef` 零拷贝。
  - `Rc`/`Arc` 共享不可变或内部可变数据时注意嵌套顺序：`Rc<RefCell<Vec<T>>>` 整个容器可整体替换/增删，`Rc<Vec<RefCell<T>>>` 容器结构固定而单个槽位可独立修改，修改粒度不同。
- 长生命周期结构体优先拥有数据（`Vec`/`String`）或持有 `Rc`/`Arc`，不要为消除 `.clone()` 让长期存活的服务结构体持有调用方缓冲区的 `'a` 引用（循环复用缓冲区立刻冲突 E0502/E0597）。先用基准测试（`criterion`）证明复制确为性能瓶颈，再改借用切片或 `Cow`。
- 多重索引与自引用结构体：
  - 同时按多个键查同一份数据时，`usize` 下标是「伪指针」：`Vec::remove` 后后续元素前移，未同步更新的索引表会拿错元素；外部调用方缓存的旧下标也会失效。对一致性和可修改性要求高时宁可存智能指针句柄并同步维护映射键，或只用一个主存储加不可变键映射。凡是维护两份容器，删除一边就必须同步另一边（漏删映射键会留下已删除对象的残留）。
  - 自引用结构体（内部引用指向自身另一字段）无法安全表达，因为 Rust 值默认可移动，移动后内部指针指向旧地址。简单切片位置用 `Range<usize>` 偏移替代内部引用（便宜但内容修改后仍需自行保证偏移有效）；`async` 或确需固定地址的场景理解 `Pin` 保证值不被移动的语义并阅读官方 `Pin` 文档，局部固定值用 `std::pin::pin!`（1.68+），业务自引用结构体优先用成熟封装 crate（如 `ouroboros`，引入前检查维护状态）而不是手写自引用裸指针。

## 代码模式

以下示例覆盖「返回值只借自一个输入」、`Cow` 写时克隆与 `RefCell` 守卫保活：

```rust
use std::borrow::Cow;
use std::cell::RefCell;
use std::ops::Deref;
use std::rc::Rc;

pub fn find<'a>(haystack: &'a [u8], needle: &[u8]) -> Option<&'a [u8]> {
    if needle.is_empty() {
        return None;
    }
    haystack.windows(needle.len()).find(|w| *w == needle)
}

pub fn collapse_spaces(s: &str) -> Cow<'_, str> {
    if !s.contains("  ") {
        return Cow::Borrowed(s);
    }
    let mut out = String::with_capacity(s.len());
    let mut prev_space = false;
    for ch in s.chars() {
        if ch == ' ' && prev_space {
            continue;
        }
        prev_space = ch == ' ';
        out.push(ch);
    }
    Cow::Owned(out)
}

pub struct Item(i32);

fn consume(v: Option<&Item>, out: &mut Vec<i32>) {
    if let Some(item) = v {
        out.push(item.0);
    }
}

pub fn inspect(x: &Option<Rc<RefCell<Item>>>, out: &mut Vec<i32>) {
    // match 分支变量 r 把 Ref 守卫存活到分支结束，分支内传给 consume 安全有效。
    match x.as_ref().map(|r| r.borrow()) {
        None => consume(None, out),
        Some(r) => consume(Some(r.deref()), out),
    }
}

fn main() {
    // needle 在内层块结束即被释放，found 在外层仍可使用。
    let found;
    {
        let needle = b"lo".to_vec();
        found = find(b"hello world", &needle);
    }
    assert_eq!(found, Some(&b"lo"[..]));

    let clean = String::from("a b");
    assert!(matches!(collapse_spaces(&clean), Cow::Borrowed(_)));
    let dirty = String::from("a  b");
    let collapsed = collapse_spaces(&dirty);
    assert!(matches!(collapsed, Cow::Owned(_)));
    assert_eq!(&*collapsed, "a b");

    let cell = Some(Rc::new(RefCell::new(Item(7))));
    let mut seen = Vec::new();
    inspect(&cell, &mut seen);
    inspect(&None, &mut seen);
    assert_eq!(seen, vec![7]);
}
```

## 边界提醒

- 把 `let` 绑定临时值延长寿命只解决语句分号提前 drop 的问题；若返回值要求 `'static`，`let` 绑定也无能为力，应拥有数据或调整返回签名。`const` 引用提升到 `'static` 要求类型无 `Drop` 析构且提升规则允许，且 `const` 在不同位置可能有多份拷贝、不保证地址唯一，需要固定地址用 `static`。
- 用 `HashMap<K, usize>` 存下标间接层可以避免数据多副本，但插入删除时必须同步重排或改键；对性能敏感索引结构可用稳定槽位 ID（`generational` 索引思路）或现成 arena crate，按需评估依赖成本。
