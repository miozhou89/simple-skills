# unsafe 纪律、RAII 与共享状态并发

## 适用场景

编写或评审 `unsafe` 代码、封装持有非内存资源的类型与 `Drop`、用互斥锁保护多字段状态、处理跨线程数据借用与死锁风险。

## unsafe 纪律

- 建议「避免写 `unsafe`」指的是避免亲手写裸指针和 `unsafe` 块，不是拒绝底层含 `unsafe` 的标准库安全抽象（`Box`/`Vec`/`Arc`/`Mutex` 内部都有专家维护的 `unsafe`）。很多底层需求标准库已有安全封装，别手写裸指针重造：
  - 一次初始化全局值/惰性全局配置：用 `std::sync::OnceLock`（1.70+）和 `std::sync::LazyLock`（1.80+），普通 std 项目不需要为此引入 `once_cell` crate。
  - 定宽整数与字节互转：用 `u32::from_be_bytes`/`to_le_bytes` 等（1.32+ 稳定）；批量流式读写或更复杂布局再考虑 `byteorder`。
  - 移动/交换/替换借用位置上的值：`std::mem::take`/`swap`/`replace` 与 `Option::take`/`replace`。
- 非写不可时执行以下纪律：
  - 把 `unsafe` 收敛进单一模块的安全包装层，对外暴露安全接口（或把函数本身标为 `unsafe fn` 并明确写出 `# Safety` 调用契约）。
  - `unsafe {}` 块缩到最小必要范围，紧邻上方写 `// SAFETY:` 注释说明依赖的前提与不变量（哪些条件保证指针有效、对齐、不重叠别名）。Clippy 的 `clippy::undocumented_unsafe_blocks` 可强制检查注释，但它属 `restriction` 组默认 `allow`，启用后才生效。
  - 公开 `pub unsafe fn`（含 `pub unsafe extern "C" fn`）在文档注释中写 `# Safety` 段，否则默认 `warn` 的 `clippy::missing_safety_doc` 会在 `cargo clippy -- -Dwarnings` 下报错（1.101 实测）。
  - 2024 edition（Rust 1.85+）默认开启 `warn(unsafe_op_in_unsafe_fn)`：`unsafe fn` 体内只让调用方承担前置条件，函数体本身默认是 safe 上下文，解引用裸指针、调用 `unsafe fn` 等操作仍须显式包在 `unsafe {}` 块内（旧 edition 建议手动开启该 lint）。`unsafe` 不放宽别名与有效性规则：把 `&T` 转成裸指针后写出违背 `&T` 不可变假设的修改仍是 UB，无论是否在 `unsafe` 块内。
  - 为 `unsafe` 路径补边界与并发测试；可配合 Miri（需 nightly 工具链组件 `rustup component add miri`，运行 `cargo +nightly miri test`）发现特定类别的 UB。Miri 只能覆盖被测试执行到的路径与部分 UB 类别，不能替代测试和人工审计。

## RAII 与 `Drop`

- 持有必须释放的非内存资源（FFI 句柄、自定义锁、文件锁、外部连接）时实现 `Drop`，在构造函数获取资源、在 `drop(&mut self)` 中配对释放，保证「对象存活即可访问资源，对象析构必释放资源」。局部变量即使提前 `return` 或在错误分支离开作用域也会析构。
- `Drop` 没有返回值，释放可能失败且调用方关心失败原因时，额外提供显式 `close`/`release` 方法返回 `Result` 并把错误交还调用方，`Drop` 作为兜底释放。
- 不能手动调用 `x.drop()`（E0040）；需要提前释放某值时调用标准库自由函数 `drop(x)`（按值移入并在函数末尾析构）或把它放进更内层的 `{}` 块。标准 `Mutex` 的守卫 `MutexGuard` 离开作用域自动解锁，需要精确控制持锁范围就用内层块或辅助方法限定临界区。文件锁优先使用标准库 `std::fs::File::lock`（1.89+ 稳定，提供 `lock`/`try_lock`/`lock_shared`/`unlock`，锁在文件句柄关闭或 `unlock` 时释放）。

## 共享状态并发

- safe Rust 防止数据竞争（两个线程无同步访问同一内存且至少一方写），**不防死锁，也不防逻辑上的交错不一致**。`unsafe` 和 FFI 仍可能引入数据竞争，跨 FFI 时 Rust 侧 `&T` 只读假设可能被 C 侧写入破坏（FFI 共享数据按不可控处理）。
- 跨线程借用局部数据优先 `std::thread::scope`（1.63+）：作用域内 `ScopedThread` 可以直接借用栈上引用（如局部切片的可变/不可变引用），不要求闭包 `'static`，不需要 `Arc`；只有跨线程长期持有所有权、生命周期超出单个作用域时才用 `Arc`。
- 必须用 `Mutex` 保护共享数据时：
  - 把受保护数据放进锁保护的 struct 内（方法收 `&self` 通过内部可变性修改），不要写 C 风格的「数据字段 + 独立锁字段靠调用者自觉加锁」。`Send` 表示值可跨线程转移所有权，`Sync` 表示引用可跨线程共享；`Rc`、`Cell`、`RefCell` 非 `Sync` 不能跨线程共享，多线程用 `Arc` + `Mutex`/`RwLock`。
  - **跨结构必须一致的多份数据放进同一个 `Mutex<整体状态>`**：锁反转的典型成因是多线程以相反顺序获取两把锁（A→B 对 B→A）；为消除锁反转把锁拆细后，又会出现线程交错导致跨结构不一致（例如用户已不在 `players` 里，却刚被加进 `games`）。单个锁同时覆盖相互关联的字段才能根除这两类问题。
  - 避免持锁调用外部传入的闭包、回调或执行可能阻塞的长 I/O（回调内部可能再次获取锁）；避免把 `MutexGuard` 直接返回给不受控的外部调用者；若不得不多锁并存且顺序固定，写死并记录唯一的锁获取顺序，但这是最后手段而非首选设计。
  - `lock()` 返回 `LockResult`：持锁线程 panic 会中毒锁（poison）。库代码避免无说明地 `.lock().unwrap()` 扩散 panic——若锁保护的不变量仍可信可 `.lock().unwrap_or_else(|e| e.into_inner())`，若不变量可能已损坏则返回错误或选择终止；始终结合业务恢复语义选择，并保持团队内一致。
  - 死锁难以靠普通测试稳定复现：优先写不依赖复杂加锁顺序的简单并发结构；必要时用 ThreadSanitizer（nightly `-Zsanitizer=thread`）或 `parking_lot` 的 deadlock 检测能力辅助排查。

## 代码模式

```rust
use std::sync::{LazyLock, Mutex, OnceLock};

static CONFIG_NAME: OnceLock<String> = OnceLock::new();
static DEFAULT_LIMIT: LazyLock<usize> = LazyLock::new(|| 128);

pub fn config_name() -> &'static str {
    CONFIG_NAME.get_or_init(|| "demo".to_string())
}

pub fn default_limit() -> usize {
    *DEFAULT_LIMIT
}

struct Registry {
    names: Vec<String>,
}

pub struct Server {
    registry: Mutex<Registry>,
}

impl Default for Server {
    fn default() -> Self {
        Self {
            registry: Mutex::new(Registry { names: Vec::new() }),
        }
    }
}

impl Server {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn register(&self, name: &str) {
        let mut reg = self.registry.lock().unwrap_or_else(|e| e.into_inner());
        if !reg.names.iter().any(|n| n == name) {
            reg.names.push(name.to_string());
        }
    }

    pub fn count(&self) -> usize {
        self.registry.lock().unwrap_or_else(|e| e.into_inner()).names.len()
    }
}

pub fn parallel_sum(values: &[i32]) -> i32 {
    let mid = values.len() / 2;
    let (left, right) = values.split_at(mid);
    let mut left_sum = 0;
    let mut right_sum = 0;
    // scope 允许工作线程直接借用栈上的引用，无需 Arc，函数返回前保证线程全部结束。
    std::thread::scope(|s| {
        s.spawn(|| {
            left_sum = left.iter().sum();
        });
        right_sum = right.iter().sum();
    });
    left_sum + right_sum
}

/// 从原始指针读取一个 u32。
///
/// # Safety
/// `p` 必须非空、对齐且指向已初始化的有效 `u32`，并且在读取期间没有其他线程并发写它。
pub unsafe fn read_u32(p: *const u32) -> u32 {
    // SAFETY: 调用方保证 p 非空且指向有效可读的 u32；只读一个 u32 后不再使用该指针。
    unsafe { p.read() }
}

fn main() {
    assert_eq!(config_name(), "demo");
    assert_eq!(config_name(), "demo");
    assert_eq!(default_limit(), 128);

    let server = Server::new();
    std::thread::scope(|s| {
        for _ in 0..4 {
            s.spawn(|| server.register("alice"));
        }
    });
    server.register("bob");
    assert_eq!(server.count(), 2);

    assert_eq!(parallel_sum(&[1, 2, 3, 4, 5]), 15);
    let n = 99u32;
    assert_eq!(unsafe { read_u32(&n) }, 99);
}
```

## 权衡提醒

- 内层 `{}` 缩短持锁时间能减少争用，但只有多个字段不需要原子一致更新时才安全；持锁粒度、并发吞吐与一致性三者冲突时先保证正确性，再以基准测量调整结构（如分片锁），不要为了微优化把 `Mutex` 拆碎引入新竞态。
