# FFI 边界控制与 `bindgen`

## 适用场景

Rust 调用 C 库或把 Rust 函数导出给 C、处理跨边界结构体布局与字符串/指针/所有权传递、防止 panic 越出边界、用 `bindgen` 自动生成 C 绑定并做安全封装。

## FFI 核心规则

- 先看项目 `Cargo.toml` 的 `edition`，默认按现代语法写（MSRV ≥ 1.82 的项目 2024/2021 edition 都能编译）：
  - 外部 C 函数声明用 **`unsafe extern "C" { ... }`**（Rust 1.82 稳定）。在 **2024 edition**（自 Rust 1.85 起 `cargo new` 默认）中，不带 `unsafe` 的 `extern "C" { ... }` 直接报硬错误 `extern blocks must be unsafe`（本地 Rust 1.101 实测）。
  - 导出符号用 **`#[unsafe(no_mangle)]`**，不要写裸 `#[no_mangle]`（2024 edition 报硬错误 `unsafe attribute used without unsafe`）。`#[unsafe(...)]` 属性包装自 Rust 1.82 稳定。`#[link(name = "...")]` 属性本身不是 unsafe 属性，直接放在 `unsafe extern` 块上方即可（已实测编译通过）。
  - `unsafe extern` 声明的外部函数默认仍是 `unsafe fn`，调用处仍需 `unsafe {}` 块；`unsafe {}` 只满足语法检查，不保证被调 C 函数的实际输入安全。
- ABI 布局与整数：
  - 跨边界传递的结构体加 `#[repr(C)]` 保证 C 兼容字段布局；普通 Rust struct 字段顺序可能被编译器重排。两侧 C 头文件与 Rust 字段定义靠生成工具或测试保持一致，不能只靠注释提醒（长期必失步）。
  - 跨边界整数优先 `<stdint.h>` 的定宽类型（Rust 侧 `u8`/`u16`/`u32`/`u64`），双方大小确定。现有 C 代码用 `int`/`long`/`size_t` 时，用 `std::os::raw`（`no_std` 用 `core::ffi`）里的 `c_int`/`c_long` 等对应类型并匹配 C 平台宽度，不要假设 C `int` 在所有平台都是同一宽度。
- 字符串与指针：
  - Rust `String`/`&str` 是已知长度的 UTF-8 序列，内部可能含 `\0` 且末尾不带 `\0`，不能直接当 C `char*` 传。拥有值用 `CString`，借用 C 字符串用 `CStr`（`CStr::as_ptr()` 传给 `const char*`）。调用期间保证原缓冲区一直存活；除非 C API 契约明确接管/复制，不要让 C 长期保存指向临时缓冲区的指针。
  - 向 C 传只读字面量优先用 C 字符串字面量 **`c"..."`**（Rust 1.77+ 稳定，类型为 `&'static CStr`，零分配且编译期保证无内嵌 NUL 与末尾 NUL）。现代 Clippy 默认告警 `clippy::manual_c_str_literals` 会直接建议把手写 `CStr::from_bytes_with_nul(b"...\0")` 改成 `c"..."`（1.101 实测触发）。
  - C 侧参数是非 `const` 的 `char*`（C 会改写内容）时不能传 `CStr::as_ptr()`（指向不可变内存且改写违反 Rust 别名规则），应传 `CString::into_raw` 交出的可写缓冲区或专用可写数组，并配对回收。
- 内存所有权与分配配对：首要原则是**哪一侧分配，就在哪一侧释放**。
  - Rust `Box` 分配的内存交出去给 C 用 `Box::into_raw`，回到 Rust 侧释放用 `unsafe { Box::from_raw(p) }`（先检查 `p` 非空）。不要把 C `malloc` 的指针交给 `Box::from_raw` 用 Rust 分配器释放（分配器/布局不匹配即 UB），C 侧 `malloc` 的对象用配对的 C 释放函数释放。
  - 用 RAII 结构体包装 C 分配的对象/句柄：私有字段持有非空指针不变量，构造函数检查返回指针 `is_null()` 并把失败转成 `Result`，`Drop` 中调用 C 的释放函数，对外暴露带校验的语义化方法或 `as_ptr()` 供底层调用，不要对外裸暴露不受控的 `&mut` 内部 C 结构体。
- 导出符号命名与 ABI 失步：带 `#[unsafe(no_mangle)]` 的函数不做 Rust 名称重整，导出符号名进入全局链接命名空间，容易与其他 C 库冲突——导出符号统一加库名前缀（如 `mylib_process`）。C 链接器一般只核对符号名不核对函数签名：C 头文件与手写 Rust `extern` 声明参数/返回类型不一致时编译链接可能都不报错，直接生成运行期错误行为，非最简单绑定用 `bindgen` 从 C 头文件生成。
- panic 与跨语言 unwind（本地已用真实 C 调用方实测）：
  - **Rust panic 越过普通 `extern "C"` 边界不会变成普通 UB 随机崩溃，而是触发运行时 non-unwinding 终止进程（abort）**。本地实测 C 程序调用一个未加 `catch_unwind` 的 `#[unsafe(no_mangle)] pub extern "C" fn` 触发 `panic!` 后，子进程以信号 6（SIGABRT）终止，stderr 输出 `thread caused non-unwinding panic. aborting.`。
  - 因此导出给 C 的入口函数应防止 panic 越界：内部业务逻辑包在 `std::panic::catch_unwind` 中（闭包含非 `UnwindSafe` 引用时用 `AssertUnwindSafe` 包装并确认数据不变量），把 `Err` 或内部失败映射为 C 约定的错误码/哨兵返回值，同时处理好空指针（`p.as_ref()` 返回 `Option`，`None` 直接返回错误码）。注意若 Cargo profile 配了 `panic = "abort"`，`catch_unwind` 无法捕获，业务代码本身仍应避免 panic 路径。外层返回错误码而不要对 C 隐藏「每次错误都 abort 进程」。
  - 若确实需要跨语言 unwind（如 C++ 异常穿过 Rust 栈帧或 Rust panic 展开进支持 unwind 的宿主），边界 ABI 必须用显式带 `-unwind` 后缀的 `extern "C-unwind"`（自 Rust 1.71 起稳定）。外国异常（如 C++ throw）进入非 `unwind` ABI 边界是未定义行为（Nomicon 明确区分）。`panic = "abort"` 配置下任何 ABI 的 panic 都立即终止进程。
- 导出函数解引用裸指针参数时的 Rust 签名与 lint：为了让 `cargo clippy --all-targets -- -Dwarnings` 通过，需要解引用指针参数的公开导出函数在 Rust 侧写成 **`pub unsafe extern "C" fn`**（C ABI 调用约定不变，C 代码照常直接调用），并满足两个默认开启的 Clippy 规则（本地 1.101 实测）：
  - `pub extern "C" fn`（不带 `unsafe`）在函数体内解引用裸指针参数会触发 **默认 `deny` 的 `clippy::not_unsafe_ptr_arg_deref`**；标为 `pub unsafe extern "C" fn` 后通过。
  - 所有 `pub unsafe fn`（含 `pub unsafe extern "C" fn`）必须写 **`# Safety` 文档段**，否则触发默认 `warn` 的 `clippy::missing_safety_doc`。
  - 函数体内部仍按 `unsafe_op_in_unsafe_fn`（2024 edition 默认 warn）把解引用等操作包在显式 `unsafe {}` 块内，空指针检查用 `p.as_ref()`/`p.as_mut()` 放在 `unsafe` 里并把 `Option` 分支显式处理掉。
- 链接配置与路径：库名固定且在默认搜索路径时写 `#[link(name = "mylib")] unsafe extern "C" { ... }`；需要探测系统库路径/版本时用 `build.rs` 输出 `println!("cargo:rustc-link-lib=...")` 和 `println!("cargo:rustc-link-search=native=...")`，对输入 C 源/头文件声明 `cargo:rerun-if-changed=...`，产物路径通过 `env::var("OUT_DIR")` 获取——不要硬编码 `target/debug/...` 子目录结构（Cargo 1.100 调整了中间构建产物目录布局，例如 `build/<包名>/<哈希>/out`）。交叉编译时 `cc`/`ar`/头文件与库都必须使用目标平台的工具链，不能拿宿主 `.a` 去链接目标平台。
  代码中若示范完整自包含可运行例子，优先用系统 `libc` 自带的函数（如 `malloc`/`free`/`strlen`，Unix 平台 `rustc` 默认链接 libc 无需外部虚构库文件）或真实编译进项目的 C 静态库，避免给读者留一个链接不到的虚构 `libxxx.a`。

## 可运行的 FFI 代码模式（基于系统 libc，已本地编译运行并过 Clippy `-Dwarnings`）

下面示例完整演示：2024 edition `unsafe extern "C"` 声明、`#[repr(C)]` 结构体、C 分配 C 释放的 RAII 包装、`c"..."` 字面量、以及导出给 C 的安全封装入口：

```rust
use std::panic::{AssertUnwindSafe, catch_unwind};

#[repr(C)]
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct PacketHeader {
    pub kind: u8,
    pub length: u32,
}

// 使用 libc 的 malloc/free，不需要任何第三方 .a 文件（Unix 默认链接 libc）。
unsafe extern "C" {
    fn malloc(size: usize) -> *mut core::ffi::c_void;
    fn free(ptr: *mut core::ffi::c_void);
    fn strlen(s: *const core::ffi::c_char) -> usize;
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct WrapError(&'static str);

/// 包装由 C malloc 分配的一段字节缓冲区：同一侧（C）分配与释放。
pub struct CBuffer {
    ptr: *mut u8,
    len: usize,
}

impl Drop for CBuffer {
    fn drop(&mut self) {
        // SAFETY: ptr 来自 malloc 且非空，由本结构体唯一拥有，drop 只释放一次。
        unsafe { free(self.ptr as *mut core::ffi::c_void) };
    }
}

impl CBuffer {
    pub fn new_filled(len: usize, value: u8) -> Result<Self, WrapError> {
        // SAFETY: malloc 对任意 size 合法；对返回指针先检查空值再使用。
        let raw = unsafe { malloc(len) } as *mut u8;
        if raw.is_null() {
            return Err(WrapError("malloc failed"));
        }
        // SAFETY: raw 来自 malloc(len) 且非空，长度为 len，初始化为同一值。
        unsafe { core::ptr::write_bytes(raw, value, len) };
        Ok(Self { ptr: raw, len })
    }

    pub fn as_ptr(&self) -> *const u8 {
        self.ptr
    }

    pub fn len(&self) -> usize {
        self.len
    }

    pub fn is_empty(&self) -> bool {
        self.len == 0
    }
}

/// 导出给 C 调用：接受 CBuffer 指针（这里用 u8 指针 + 长度演示切片视图与判空）。
///
/// # Safety
/// `ptr` 为 NULL（此时忽略 `len` 返回 0）或指向至少 `len` 个可读字节的有效缓冲区。
#[unsafe(no_mangle)]
pub unsafe extern "C" fn mylib_sum_bytes(ptr: *const u8, len: usize) -> u32 {
    let result = catch_unwind(AssertUnwindSafe(|| {
        if ptr.is_null() {
            return 0;
        }
        // SAFETY: 调用方按 Safety 契约保证 ptr 有效可读 len 个字节；非空已判断。
        let slice = unsafe { core::slice::from_raw_parts(ptr, len) };
        slice.iter().map(|&b| u32::from(b)).sum()
    }));
    result.unwrap_or(0)
}

pub fn c_greeting_len() -> usize {
    // c"..." 字面量类型为 &'static CStr，零分配且以 NUL 结尾。
    unsafe { strlen(c"hello ffi".as_ptr()) }
}

fn main() {
    let buf = CBuffer::new_filled(4, 3).expect("allocate");
    assert_eq!(buf.len(), 4);
    assert_eq!(buf.as_ptr(), buf.ptr as *const u8);

    let sum = unsafe { mylib_sum_bytes(buf.as_ptr(), buf.len()) };
    assert_eq!(sum, 12);
    assert_eq!(unsafe { mylib_sum_bytes(core::ptr::null(), 4) }, 0);
    assert_eq!(c_greeting_len(), 9);

    // 演示 Rust 侧 Box::into_raw / Box::from_raw 的同侧配对：
    let raw = Box::into_raw(Box::new(PacketHeader { kind: 7, length: 12 }));
    assert_eq!(raw as usize % core::mem::align_of::<PacketHeader>(), 0);
    let back = unsafe { Box::from_raw(raw) };
    assert_eq!(back.kind, 7);
}
```

## `bindgen` 使用要点（按当前 bindgen 官方文档核对）

- 非最简单的 FFI 声明用 `bindgen` 从 C 头文件自动生成，不手写易失步声明。C++ 互操作优先考虑 `cxx`（`bindgen` 只能有限处理 C++ 结构；`cxx` 从桥接声明同时生成 Rust 与 C++ 两侧代码，集成更紧但仍非完整 C++ 支持）。
- 前置环境依赖（别漏掉，否则本地/CI 一跑就失败）：
  - 系统必须已安装 **Clang/libclang ≥ 9**（官方 User Guide 要求），例如 Debian/Ubuntu 装 `libclang-dev`，Fedora 装 `clang-devel`，macOS 用 `brew install llvm`（必要时设 `LIBCLANG_PATH`），Windows 装 LLVM 并配置 `LIBCLANG_PATH`。
  - 命令行 `bindgen` 可执行文件通过 **`cargo install bindgen-cli`** 安装（官方 Command Line Usage 文档现行写法；库 crate 名仍是 `bindgen`）。`cargo install bindgen` 不等于安装官方 CLI 的方式，写安装说明时写 `bindgen-cli`。
- 集成方式两种按项目取舍：
  - **常规推荐（`build.rs` 生成进 `OUT_DIR`）**：在 `-sys` crate 的 `Cargo.toml` 加 `[build-dependencies] bindgen`（版本写当前项目兼容版本，编写时为 `0.7x`），在 `build.rs` 里用 `bindgen::Builder` 生成并写到 `OUT_DIR/bindings.rs`，在 `src/lib.rs` 用 `include!(concat!(env!("OUT_DIR"), "/bindings.rs"));` 引入（上面可配套 `#![allow(non_upper_case_globals)]`、`#![allow(non_camel_case_types)]`、`#![allow(non_snake_case)]` 于 include 所在模块以容忍 C 命名）。同时声明链接指令（如 `println!("cargo:rustc-link-lib=...");`）。该流程下生成物在 `OUT_DIR` 不入库，下游使用者需要本机有 libclang。
  - **提交生成代码进版本库（免下游装 libclang）**：用 `bindgen` CLI 固定输出文件路径并在源码里 `include!("bindings.rs");`，每次升级头文件后手工重跑提交；CI 中重新生成并 `git diff --exit-code` 比对，但要把 `bindgen-cli` 版本、`libclang` 版本和生成参数都固定下来，否则不同环境 `libclang` 宏展开差异或格式差异会导致比对永远抖动。
- `Builder` 关键 API（已对照 docs.rs 当前 `bindgen` 版本 rustdoc 核对签名存在）：
  - `.header("wrapper.h")` 指定输入头文件（项目用一个小 `wrapper.h` 集中 `#include` 需要的公开 C 头，比每次传一长串系统头更可维护，也便于头文件搜索路径用 `.clang_arg("-I...")` 统一配置）。
  - `.allowlist_function(...)` / `.allowlist_type(...)` 限定大型库只生成需要的 API 子集（CLI 对应 `--allowlist-function`/`--allowlist-type`，支持正则匹配；注意官方文档说明 allowlist **默认会递归**拉入被引用类型/函数，需要严格收窄范围时配合 `allowlist_recursively`）。
  - `.parse_callbacks(Box::new(bindgen::CargoCallbacks::new()))`：官方 `build.rs` 模板推荐写法，`CargoCallbacks` 会为包含的头文件自动发出 `cargo:rerun-if-changed`，头文件变动时自动重新生成。
  - `.layout_tests` 默认开启（`layout_tests(true)`），生成代码自带检查 struct 大小与字段偏移的 `#[test]`——**不要照抄精简示例加 `--no-layout-tests` 或 `.layout_tests(false)` 关掉它**，那是保障 `#[repr(C)]` 映射与 C 头文件一致的关键自动防线。
  - `.generate()` 返回 `Result<Bindings, BindgenError>`，处理结果后 `.write_to_file(out_path)` 写入 `OUT_DIR`。生成的 `extern` 块按目标 edition/工具链设置使用 `unsafe extern "C"`（若手写额外 FFI 声明则统一写 `unsafe extern "C"`）。
- 分层结构：`-sys` crate 只放原始 FFI 绑定、链接指令与生成代码（对外调用天然全是 `unsafe`），上层同名去 `-sys` 的包装 crate 依赖它并提供 `RAII` + `Result` 的安全 API（如前面 `CBuffer` 示例的模式），业务代码只依赖安全包装层。

## `build.rs` 模板（API 已对照 bindgen 官方文档与最新 rustdoc 核对）

```rust
use std::env;
use std::path::PathBuf;

fn main() {
    // 按项目需要声明原生库链接方式；仅在探测得到路径时输出 search。
    println!("cargo:rustc-link-lib=mylib");

    let bindings = bindgen::Builder::default()
        .header("wrapper.h")
        .allowlist_function("mylib_.*")
        .allowlist_type("MyLibItem")
        .parse_callbacks(Box::new(bindgen::CargoCallbacks::new()))
        .generate()
        .expect("unable to generate bindings");

    let out_path = PathBuf::from(env::var("OUT_DIR").expect("OUT_DIR set by Cargo"));
    bindings
        .write_to_file(out_path.join("bindings.rs"))
        .expect("failed to write bindings.rs");
}
```

`[build-dependencies]` 与 `src/lib.rs` 引入方式：

```toml
[build-dependencies]
bindgen = "0.73"
```

在 `src/lib.rs`（或 `-sys` 绑定的专用模块顶部）中写入：

```text
#![allow(non_upper_case_globals)]
#![allow(non_camel_case_types)]
#![allow(non_snake_case)]

include!(concat!(env!("OUT_DIR"), "/bindings.rs"));
```

## 边界与提醒

- FFI 让 C 代码复用成为可能，但边界另一侧 C 代码不受 Rust 借用检查器约束：C 可能保留指针造成悬垂（use-after-free）、修改 Rust 标记不可变的数据、忽略 Rust `Mutex` 直接并发读写、或双重释放。安全包装只能收敛并隔离 `unsafe`，不能恢复跨 C 侧的全部内存安全保证。FFI 句柄跨线程共享时还要确认 C 库本身线程安全，不能因为 Rust 包装是 `Send`/`Sync` 就假定底层 C 状态安全。
- 若 C 函数返回错误码 + 输出参数指针（如 `int foo(..., out_t *out)`），Rust 包装时先检查返回码 `!= 0` 直接返回 `Err`，绝不在 C 报告失败时假定输出参数已被初始化就读出来用（未初始化内存读出来是 UB）；需要容纳未初始化内存时用 `MaybeUninit<T>` 并理解初始化保证。
