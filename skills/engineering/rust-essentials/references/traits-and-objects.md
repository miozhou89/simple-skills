# Trait、泛型与 trait 对象

## 适用场景

在泛型 `<T: Trait>`、`impl Trait` 与 `&dyn Trait`/`Box<dyn Trait>` 之间选型，处理对象安全报错（E0038），设计 trait 约束与对象安全边界，判断标准 trait 的派生契约，或想用 `Any` 做运行时类型判断。

## 核心规则

- 默认优先泛型（静态单态化、直接调用，可叠加 `Debug + Draw` 多个约束和泛型方法）；需要异构集合（如 `Vec<Box<dyn Shape>>`）、运行时动态加载插件或实测代码体积/编译时间膨胀时选 trait 对象。两者性能差异多数情况不显著，以测量为准。
- 参数写 `impl Trait` 等价于匿名泛型参数，调用方无法写 `foo::<T>(x)` 指定具体类型参数；需要调用方显式 turbofish 或用多个参数共享同一个类型参数 `T`（如 `fn pair<T: Draw>(a: T, b: T)`）时写具名 `<T: ...>`。
- `trait Shape: Draw` 表示「实现 `Shape` 的类型也实现 `Draw`」，不是面向对象继承。`&dyn Shape` 可以直接当作 `&dyn Draw` 使用：trait 向上转型自 **Rust 1.86** 起稳定（实测 `let dr: &dyn Draw = sh;` 在稳定版直接编译通过，无需任何 feature gate），不存在「不能恢复 `&dyn Draw`」的限制。
- 对象安全（dyn compatibility）判断：方法不能带泛型类型参数（除 `where Self: Sized` 的情况外不能引入无法建 vtable 的方法），除接收者 `self` 变体外返回类型和参数类型不能引用 `Self`——返回 `Box<Self>` 不加约束同样不满足对象安全（Rust 1.101 实测仍报 E0038）。给返回 `Self` 的方法加 `where Self: Sized` 后 trait 可作为 `dyn Trait` 使用，但该方法不能在 `dyn Trait` 上调用。`Fn`/`FnMut`/`FnOnce` 不能手动为自定义类型实现（`fn_traits`/`rust-call` ABI 未稳定，1.101 实测 E0658），用闭包、函数指针或包装方法适配。`async fn` in trait 自 Rust 1.75 起稳定可用，但返回位置匿名 `impl Future` 的 trait 默认不能直接做 trait 对象（需自行 boxed 或用返回 `Pin<Box<dyn Future>>` 的方式擦除，必要时说明开销）。
- `#[derive]` 要核对语义契约而非见类型全加：
  - `PartialEq`/`Eq`：`Eq` 要求自反性，含 `f32`/`f64` 的类型不能派生 `Eq`（`NaN != NaN`）。`HashMap`/`HashSet` 键需要 `Eq + Hash`。
  - 手写 `PartialEq` 时同步检查 `Hash` 是否一致（「`x == y` 则哈希相同」）：派生 `Hash` 却手写 `PartialEq` 会触发默认 `deny` 的 `clippy::derived_hash_with_manual_eq`。含不影响相等性的缓存字段时手写 `PartialEq` 忽略缓存，或派生后在包装层处理。手写 `PartialEq` 不要顺手重写默认就够用的 `ne`。
  - `Ord`/`PartialOrd`：`PartialOrd::partial_cmp` 返回 `Option<Ordering>`，`Ord::cmp` 返回 `Ordering`；两者结果要与 `eq` 自洽（派生 `Ord` 却手写不一致的 `PartialOrd` 触发默认 `deny` 的 `clippy::derive_ord_xor_partial_ord`）。`derive` 按字段声明顺序（枚举按变体声明顺序）字典序比较，排序优先级不同就手写 `cmp` 或调整字段顺序。
  - `Copy`/`Clone`：只给按位复制合法且廉价的小类型派生 `Copy`；实现 `Copy` 会把赋值和传参从移动改成隐式复制。给持锁守卫、独占句柄或需簿记的对象派生 `Clone` 前先确认语义合理；`Copy` 类型调用 `.clone()` 会触发默认告警 `clippy::clone_on_copy`。
  - `Debug`/`Display`：面向调试默认派生 `Debug`（含密码等敏感字段注意脱敏，可手写 `fmt`）；`Debug` 输出格式可能随 Rust 版本变化，需要被其他程序解析的输出用 `Display` 或明确的序列化格式。
- 不要把 `std::any::Any`/`TypeId` 当反射或 trait 查询机制：`Any` 只适用于 `'static` 类型，只能 `is::<T>()`/`downcast_ref::<T>()`/`downcast_mut::<T>()` 恢复**编译期指定的具体类型**，无法查询对象实现了哪些 trait 或把 `dyn Any` 转成 `&dyn Draw`。优先用 trait、泛型约束和 `derive` 宏在编译期解决；确需异构值容器再做向下转型时用 `dyn Any` 并在文档说明。`std::any::type_name::<T>()` 只供诊断，内容可能变且不保证唯一，不要解析字符串做逻辑分支；`TypeId` 用于类型标识比较即可。

## 代码模式

```rust
trait Draw {
    fn area(&self) -> i64;
}

trait Shape: Draw {
    fn describe(&self) -> String {
        format!("area = {}", self.area())
    }
}

struct Circle {
    r: i64,
}

impl Draw for Circle {
    fn area(&self) -> i64 {
        3 * self.r * self.r
    }
}

impl Shape for Circle {}

trait Stamp: Draw {
    fn make_copy(&self) -> Self
    where
        Self: Sized;
}

impl Stamp for Circle {
    fn make_copy(&self) -> Self {
        Circle { r: self.r }
    }
}

fn area_of<T: Draw>(d: &T) -> i64 {
    d.area()
}

fn area_of_dyn(d: &dyn Draw) -> i64 {
    d.area()
}

trait Alpha {
    fn tag(&self) -> &'static str {
        "alpha"
    }
}

trait Beta {
    fn tag(&self) -> &'static str {
        "beta"
    }
}

struct Both;
impl Alpha for Both {}
impl Beta for Both {}

fn main() {
    let c = Circle { r: 2 };
    assert_eq!(area_of(&c), 12);
    assert_eq!(area_of::<Circle>(&c), 12);

    // 子 trait 对象直接向上转型为父 trait 对象（Rust 1.86+ 稳定）。
    let sh: &dyn Shape = &c;
    let dr: &dyn Draw = sh;
    assert_eq!(area_of_dyn(dr), 12);
    assert_eq!(sh.describe(), "area = 12");

    // 带 Self: Sized 的方法在 dyn Trait 上不可调用，具体类型可正常调用。
    let stamp: &dyn Stamp = &c;
    assert_eq!(stamp.area(), 12);
    let c2 = c.make_copy();
    assert_eq!(c2.r, 2);

    // 两个 trait 同名方法冲突时用 UFCS 显式指定（Solid 上不存在固有 tag 时）。
    let b = Both;
    assert_eq!(Alpha::tag(&b), "alpha");
    assert_eq!(<Both as Beta>::tag(&b), "beta");
}
```

## 边界与例外

- 给已发布的公共 trait 新增带默认实现的方法通常不会迫使实现者改代码，但若实现者同时实现了另一个带同名方法的 trait，调用点可能出现 E0034 方法歧义（版本号演进判断见 `semver-and-public-api.md`）。类型自身的固有方法优先于 trait 方法被调用；要显式调用 trait 版本写 `<T as Trait>::method()`。
- 标记 trait（无方法，如自定义能力承诺）只能保证实现者声明过实现，编译器无法验证承诺本身的运行时性质；能在方法签名里表达的约束优先写进方法签名。
