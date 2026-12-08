# Architecture Design：关闭行为与系统托盘

## 1. 交付单元标识

- `request_id`: `tray-close-behavior`（请求级交付单元，`module_flow=null`）
- 上游：`spec/spec.md`（已框架审批）、`spec/clarifications.md`、`artifacts/prd-snapshot.md`
- 本阶段范围：只做代码结构设计，不改任何业务行为、字段语义、文案、验收标准

## 2. Architecture Objective

用一个最小的跨语言边界承载「关闭行为」这一个业务状态：Rust 壳持有唯一权威值并拦截窗口关闭，Vue 设置页只做呈现与写入。设计必须让关闭事件零 IO 阻塞、设置失败可回滚、结构上不引入第二个权威源。

## 3. Architecture Scope and Triggers

触发进入本阶段的信号（spec §17）：

- 跨进程/跨语言协作：Vue → IPC → Rust 事件循环。
- 新增持久化：`settings.json` 的读写归属。
- 状态所有权：关闭事件在 Rust 同步读取状态，必须唯一权威。
- 新增文件：Rust 特性模块 + 前端 IPC 适配模块。
- 事件回调与 builder 组合根改动：存在副作用编排点。

## 4. Upstream Inputs and Assumptions

- `spec.md` §15.2/§15.3/§15.4/§15.5：关闭分支、托盘、持久化、命令契约。
- 代码事实：
  - Tauri `2.12.7`；`tauri::Builder::on_window_event<F: Fn(&Window<R>, &WindowEvent) + Send + Sync + 'static>`（`app.rs:2197`）。
  - `tauri::WindowEvent::CloseRequested { api, .. }` + `CloseRequestApi::prevent_close()`（`app.rs:103`）。
  - `AppHandle::exit(i32)` 触发 `RunEvent::ExitRequested` 与 `RunEvent::Exit`（`app.rs` 文档），因此既有 `stop_engine` 生效。
  - `TrayIconBuilder::with_id` / `.icon` / `.tooltip` / `.build(app)`；`TrayIconEvent::DoubleClick` 存在且标注 **Windows only**。
  - `AppHandle::default_window_icon() -> Option<&Image>` 来自 `bundle.icon`（`tauri.conf.json` 已配置 `icon.ico`）。
  - `Cargo.lock` 已含 `tray-icon 0.25.1`；只需在 `Cargo.toml` 启用 `tray-icon` feature。
- 假设：`main` 窗口标签为 `main`（`tauri.conf.json` 未显式声明 `label`，Tauri 默认 `main`）。执行期若 `get_webview_window("main")` 返回 `None`，按 §E8 记录日志降级。

## 5. Scaffold Alignment and Bootstrap Boundaries

不适用：既有工程内新增功能，无脚手架选择。

## 6. Expert Architecture Decision Records

### ADR-1 Rust 代码归属：新增 `window.rs` 特性模块

- 问题：`lib.rs` 已 1519 行且混杂引擎/运行时/项目/对话框；新增托盘 + 关闭事件 + 设置持久化约 180 行，放 `lib.rs` 会进一步稀释「关闭行为」这一能力的可发现性，并让单测无处安放。
- 选择：新建 `src-tauri/src/window.rs`，作为「窗口关闭行为与系统托盘」能力 owner；`lib.rs` 只作为组合根（`mod window;` + 4 处接线）。
- 备选：全部写进 `lib.rs`（改动文件更少，但能力边界消失、`lib.rs` 继续膨胀）；新建 `settings.rs` + `tray.rs` 两个模块（过度切分，本能力只有一个消费者，两个模块会产生 3 个公开符号来回跳转）。
- 最小充分性：一个模块、一个文件，正好对应一个业务能力。
- 依赖方向：`lib.rs` → `window.rs`（组合根依赖特性模块），无反向。
- 状态 owner：`window.rs` 内 `CloseBehaviorState`。
- 副作用 owner：`window.rs` 内文件读写与窗口动作；引擎停止仍归 `lib.rs` 的 `RunEvent::Exit`。
- 扩展缝：新增关闭行为取值只需改 `window.rs` 枚举与 UI 选项，`lib.rs` 接线不变。
- 迁移/清理义务：无历史路径；若未来托盘逻辑迁移到独立 crate，`window.rs` 是唯一边界。
- 验证证据：`cargo check` 无循环依赖；`cargo test` 覆盖模块内单测。

### ADR-2 状态所有权：Rust `Mutex<CloseBehavior>` 为唯一权威

- 问题：关闭事件必须在事件循环内同步取值；前端必须能读能写；不能出现前端 localStorage 与 Rust 双源。
- 选择：`CloseBehaviorState(Mutex<CloseBehavior>)`，通过 `app.manage()` 注册；`get_close_behavior` 读锁，`set_close_behavior` 先落盘再写锁。
- 备选：`AtomicU8`（无需处理中毒，但需 u8↔enum 转换，可读性差）；前端 Pinia store 做权威（关闭事件读不到，直接违反 G11）。
- 锁中毒策略：读路径 `lock()` 失败回落默认值并 `eprintln!`；写路径失败返回 `Err`（不允许静默写入内存）。
- 依赖方向：命令层 → 状态；事件回调 → 状态；无跨层反向。
- 验证证据：`cargo test` 覆盖默认值回落；代码审查确认无第二写入点。

### ADR-3 持久化：`app_config_dir/settings.json`，容错读 + 先写后提交

- 问题：设置需跨重启；文件可能缺失/损坏/不可写；不能阻塞启动；不能与引擎数据目录混放。
- 选择：路径 `app.path().app_config_dir()?.join("settings.json")`；读取容错返回默认值；写入 `fs::create_dir_all(parent)` + `fs::write`，失败返回 `Err(String)`；命令层先写文件、成功后再更新内存。
- 备选：写入前加临时文件做原子替换（Windows 下 `rename` 覆盖需先删除，增加失败面；单字段小文件用 `fs::write` 即可，损坏可由容错读兜底）；存 `app_data_dir`（与引擎数据同目录语义，本意是避免混放，但见下方实测修正）。
- 实测修正（验证阶段）：Tauri 2 在 Windows 上 `app_config_dir` 与 `app_data_dir` **解析为同一目录** `%APPDATA%\com.voicesmith.desktop`，因此「选择 `app_config_dir` 即可与引擎数据分离」的前提不成立。实际结果是 `settings.json` 与 `voice_smith.db` / `models/` 同目录。该差异不影响行为：`settings.json` 是独立文件名，不与引擎数据冲突，删除后回落默认；因此不改代码，仅把 spec §28.2 与本 ADR 的表述修正为「独立文件」，不再声称目录分离。
- 回滚面：写失败时内存值不变，前端会重新拉取并回滚显示（spec §16）。
- 清理义务：无临时文件、无兼容路径。
- 验证证据：单测覆盖缺失/损坏/往返/目录自动创建。

### ADR-4 关闭事件：统一 `prevent_close` 后再分支

- 问题：需要两种关闭语义，且不能让窗口停在「被拦下但没隐藏」的状态。
- 选择：
  ```text
  CloseRequested => api.prevent_close();
                   match state.current() {
                     MinimizeToTray => window.hide()（失败则记录日志，窗口保持可见可重试）
                     Quit           => app_handle.exit(0)
                   }
  ```
- 备选：`Quit` 分支不拦、直接放行让 Tauri 自然退出（依赖「最后一个窗口关闭 → 退出」的隐式语义，与托盘图标存在与否的交互不可验证）；先分支再拦（隐藏分支需要重复拦，易漏）。
- 副作用 owner：`exit(0)` 负责退出，`RunEvent::Exit` 负责停引擎——与既有实现一致，不新增第二个停引擎路径。
- 幂等性：`hide()` 与 `exit()` 均幂等；重复 `CloseRequested` 无额外副作用。
- 验证证据：代码审查 + 人工 AC2/AC3/AC5。

### ADR-5 托盘：`setup` 内创建一次，只订阅 `DoubleClick`

- 问题：需要托盘的恢复手势，但不得引入菜单/单击行为；图标来源必须可靠。
- 选择：`setup` 中 `create_tray(app)`；`TrayIconBuilder::with_id("main-tray")` + `default_window_icon()` + `tooltip("VoiceSmith")`；事件回调只匹配 `TrayIconEvent::DoubleClick`，其余忽略；`show → unminimize → set_focus` 每步失败记录日志。
- 备选：懒加载（首次隐藏时创建托盘）——需要额外状态且双击时机仍依赖图标已存在，收益为零；设置菜单——D3 明确禁止。
- 失败降级：无默认图标或 `build` 失败 → `eprintln!` 后继续启动（E8）。
- 生命周期：托盘在应用生命周期内常驻，不销毁、不重建。
- 验证证据：`cargo check`；人工 AC2。

### ADR-6 前端边界：`src/lib/settings.ts` 作为唯一 IPC 适配层

- 问题：Vue 组件不应直接拼命令名、不应重复 `isTauri` 环境判断与动态 import 样板。
- 选择：新建 `src/lib/settings.ts`，导出 `CloseBehavior` 类型、`DEFAULT_CLOSE_BEHAVIOR`、`getCloseBehavior()`、`setCloseBehavior(value)`；内部复用 `src/lib/engine.ts` 已导出的 `isTauri()`。
- 备选：在 `Settings.vue` 内联 invoke（破坏仓库「IPC 封装在 `src/lib/*.ts`」惯例）；把 `isTauri` 复制一份到 `settings.ts`（同一环境判断出现两处，属偶然重复且必然同改）。
- 依赖方向：`Settings.vue` → `lib/settings.ts` → `lib/engine.ts`（仅 `isTauri`）→ Tauri API。同层横向依赖，无环。
- 公开 API：4 个导出（类型、常量、2 个函数），全部有唯一消费者。
- 验证证据：`pnpm build`（`vue-tsc --noEmit`）通过。

### ADR-7 保存串行化与失败回滚归属组件

- 问题：连续切换时并发写可能乱序，导致最终持久化值不是用户最后的选择（spec §16 / E6）。
- 选择：`Settings.vue` 内维护一个 Promise 链 `saveQueue`，每次切换把 `persistCloseBehavior(requested)` 追加到链尾；`persistCloseBehavior` 内部 `try/catch`，失败时展示错误并调用 `getCloseBehavior()` 重新同步 UI（不引入本地「上一值」副本）。
- 备选：比较递增 token 忽略旧响应（无法阻止「旧写入后到达」的乱序，只能屏蔽 UI 展示）；把队列放进 `settings.ts`（该模块应是纯 IPC 适配，不应持有交互排序策略）。
- 状态：排队是交互顺序，归组件；权威值仍归 Rust。
- 验证证据：代码审查确认串行链 + 失败重同步路径；人工 AC7/AC8。

### ADR-8 不新增 Pinia store / 不新增全局状态

- 问题：是否需要 store 承载设置值。
- 选择：不需要。唯一消费者是设置页，值生命周期与页面一致；`getCloseBehavior()` 每次挂载拉取。
- 理由：引入 store 会制造第二缓存源，与「Rust 唯一权威」冲突。

### ADR-9 capability 权限保持不变（待执行期验证）

- 判断：Tauri 2 的应用自定义命令通过 `generate_handler!` 注册，不需要 `capabilities` 条目；本次不新增插件。
- 执行期若 `pnpm tauri dev` 报命令未授权，再补最小 `core:` 权限并在 `execution/changelog.md` 记录原因；不得顺手放开整包权限。

## 7. Business Capability and Ownership Map

| 业务能力 / 关注点 | Owner | 禁止 owner |
|---|---|---|
| 关闭行为取值定义与序列化 | `window.rs::CloseBehavior` | Vue、`settings.ts` |
| 关闭行为持久化 | `window.rs::{load,save}_close_behavior` | 组件、`lib/*` |
| 关闭事件决策与执行 | `window.rs::handle_window_event` | 组件、引擎模块 |
| 系统托盘与恢复手势 | `window.rs::{create_tray,show_main_window}` | 组件 |
| IPC 适配与类型出口 | `src/lib/settings.ts` | 组件内联 invoke |
| 设置控件呈现、载入态、错误态、保存顺序 | `Settings.vue` | `settings.ts`（应保持无状态） |
| 应用退出后停引擎 | `lib.rs` 既有 `RunEvent::Exit` | `window.rs`（不得复制停引擎逻辑） |
| 设置控件文案 | `spec.md` §14 指定 | 组件即兴改写 |

## 8. Module Boundary Design

```text
src-tauri/
  src/lib.rs          # 组合根：builder 链、manage、invoke_handler、setup 接线、RunEvent::Exit
  src/window.rs       # 新：CloseBehavior 类型、状态、持久化、关闭事件、托盘
src/
  views/Settings.vue  # 设置卡：载入、单选、保存队列、错误态
  lib/settings.ts     # 新：CloseBehavior 类型 + 两个 IPC 函数
  lib/engine.ts       # 既有：仅复用 isTauri（不改动）
```

边界规则：

- `window.rs` 不引用 `lib.rs` 的私有项（引擎、运行时、项目相关函数一律不依赖）。
- `lib.rs` 只通过 `window::` 的 5 个入口使用该模块（`CloseBehaviorState`、`restore_close_behavior`、`create_tray`、`handle_window_event`、两个命令）。
- `Settings.vue` 不出现命令字符串 `get_close_behavior` / `set_close_behavior`（只经 `settings.ts`）。

## 9. File and Directory Structure

| 文件 | 变更类型 | 内容 |
|---|---|---|
| `src-tauri/Cargo.toml` | 修改 1 行 | `tauri = { version = "2", features = ["tray-icon"] }` |
| `src-tauri/src/lib.rs` | 修改 | `mod window;`、`.manage(...)`、`.on_window_event(...)`、2 个命令注册、`setup` 内 2 次调用 |
| `src-tauri/src/window.rs` | 新增 | 常量、枚举、状态、持久化、事件、托盘、单测 |
| `src/lib/settings.ts` | 新增 | 类型、默认值、2 个 IPC 函数 |
| `src/views/Settings.vue` | 修改 | 新 card + 载入/保存逻辑 + 本地错误文案函数 |
| `PRD.md` | 修改 1 行 | §11.2 关闭行为表述对齐 |

不改动：`src-tauri/tauri.conf.json`、`capabilities/default.json`（见 ADR-9）、`src/App.vue`、`src/router.ts`、`src/stores/*`、`sidecar/*`、`styles.css`。

## 10. Code Relationship and Dependency Direction

```text
Settings.vue ──► lib/settings.ts ──► @tauri-apps/api/core (invoke)
      │                  └────────► lib/engine.ts (isTauri)
      ▼
 (no direct dependency on Tauri commands / Rust)

lib.rs ──► window.rs ──► tauri (Window, WindowEvent, tray, Manager)
                   └───► std::fs / std::sync
window.rs ──✗─► lib.rs 私有项（禁止）
```

## 11. State Topology and Data Lifecycle

| 状态 | 类型 | Owner | 可写 | 说明 |
|---|---|---|---|---|
| 关闭行为权威值 | `CloseBehavior` | Rust `CloseBehaviorState` | 是（仅 `set_close_behavior` 与启动 `restore`） | 唯一权威 |
| 持久化镜像 | `settings.json.close_behavior` | Rust 设置模块 | 是（仅 `save_close_behavior`） | 权威值的落盘副本 |
| 前端当前值 | `closeBehavior` ref | `Settings.vue` | 是（载入 / 用户选择 / 失败重同步） | 只读镜像，不回写 localStorage |
| 载入完成 | `isCloseBehaviorLoaded` | `Settings.vue` | 是 | 控制控件 disabled |
| 错误文案 | `closeBehaviorError` | `Settings.vue` | 是 | 仅展示 |
| 保存顺序 | `saveQueue: Promise<void>` | `Settings.vue` | 是（模块级闭包） | 非响应式，不触发渲染 |

数据流：

```text
文件(可选) → load_close_behavior(容错) → CloseBehaviorState
CloseBehaviorState → get_close_behavior → closeBehavior ref → radio 选中态
用户切换 → saveQueue → set_close_behavior → 校验(serde) → save(file) → 成功: 更新内存 / 失败: Err
失败 → closeBehaviorError + get_close_behavior 重同步
CloseRequested → CloseBehaviorState 读内存（不读文件）
```

`null` / 缺失语义归一：只在 `load_close_behavior` 一处把「文件缺失 / 字段缺失 / 非法值」归一为 `MinimizeToTray`；Vue 侧不做归一（不做字符串猜测）。

## 12. Dependency Rule Matrix

| 从 \ 到 | lib.rs | window.rs | engine 相关 | Settings.vue | settings.ts | Tauri API |
|---|---|---|---|---|---|---|
| `lib.rs` | — | 允许 | 允许 | 不适用 | 不适用 | 允许 |
| `window.rs` | **禁止**（私有项） | — | **禁止** | 不适用 | 不适用 | 允许 |
| `settings.ts` | 不适用 | 不适用 | 允许（仅 `isTauri`） | **禁止** | — | 允许（动态 import） |
| `Settings.vue` | 不适用 | 不适用 | 允许（既有 store） | — | 允许 | **禁止**（经 settings.ts） |

- 公开 API：`window.rs` 仅暴露 `CloseBehaviorState`、`close_behavior_state()`（可选）、`restore_close_behavior`、`create_tray`、`handle_window_event`、两个 `#[tauri::command]`；其余 `fn` 为模块私有。
- 私有符号：`settings_path`、`parse_close_behavior`、`load_close_behavior`、`save_close_behavior`、`show_main_window` 不得 `pub`。
- 循环风险：无（单向 `lib.rs → window.rs`；`settings.ts → engine.ts` 为既有同层单向）。

## 13. Extension Seams and Rejected Future-Proofing

- 真实变化轴：关闭行为取值（当前 2 个，稳定）。
- 选择的扩展缝：`CloseBehavior` 枚举 + `match` 穷尽；新增值需同时改 Rust 枚举、TS 联合、UI 选项（3 点，显式，不隐藏）。
- 明确拒绝：
  - trait 对象 / 策略表（`Box<dyn CloseAction>`）：只有一个 2 值分支，无独立生命周期与依赖边界。
  - 通用设置框架（`SettingsStore` / 键值注册表）：本请求只有 1 个键，属 speculative。
  - 事件总线（前端监听关闭事件）：D3/D4 不要求任何前端感知关闭动作。
- 触发重新评估的信号：取值 ≥ 3 且每个分支带后置动作（如「每次询问」需要弹窗），或出现第二个设置消费者（如任务页也需要读该设置）。

## 14. Complexity Budget

| 预算项 | 上限 | 本次 |
|---|---|---|
| 新增 Rust 模块 | 1 | 1（`window.rs`） |
| 新增前端模块 | 1 | 1（`lib/settings.ts`） |
| 新增 Vue 组件 | 0 | 0（保持内联） |
| 新增公开 API（Rust） | 2 命令 + 3 接线函数 | 符合 |
| 间接层级 | ≤ 2（组件 → 适配层 → 命令） | 2 |
| 响应式 fan-out | 0 个新 `watch` | 0 |
| 新增全局 CSS 类 | 0 | 0 |
| 迁移范围 | 0 个既有调用方 | 0 |

超预算处置：若实现发现需要 ≥ 2 个 Vue 组件或新 store，先回退 `spec` 重评，不就地扩张。

## 15. Migration, Compatibility, and Cleanup Design

- 无历史实现、无旧文件、无双路径、无 feature flag。
- `settings.json` 为全新文件；不存在时按默认值运行、不主动创建（E1）。
- 清理义务：无临时兼容代码需要后续移除。
- 回滚面：删除 `window.rs` + `lib.rs` 接线 + `settings.ts` + `Settings.vue` 新 card 即可完全回滚；`settings.json` 为孤立文件，不影响其它功能。

## 16. Locality and File-Extraction Decisions

| 逻辑 | 生产调用方 | 决策 | 理由 |
|---|---|---|---|
| `parse_close_behavior` / `load_*` / `save_*` | 命令层 2 + 单测 4 | 与 `window.rs` 同文件 | 同属设置边界，独立文件只会制造跳转 |
| 关闭事件 / 托盘函数 | `lib.rs` 接线 2 | 与 `window.rs` 同文件 | 同一业务能力 |
| `getCloseBehavior` / `setCloseBehavior` | `Settings.vue` 1 | 独立 `lib/settings.ts` | 仓库既有 IPC 边界惯例（`engine.ts`/`updater.ts`/`release.ts`），且类型出口需要独立模块；组件内联会破坏惯例 |
| 保存队列 `saveQueue` | `Settings.vue` 1 | 组件内闭包 | 交互排序属于该页面，不对外复用 |
| `formatErrorMessage(err)` | `Settings.vue` 5（含既有 4 处） | 同文件本地函数 | 同一文件同一语义重复 ≥ 3，就地收敛；不新建 utils 文件 |

## 17. Reuse Candidate Inventory

| 候选 | 现有位置 | 调用方 | 语义等价证据 | 变因 | 层 | 决策 |
|---|---|---|---|---|---|---|
| `isTauri()` 环境判断 | `src/lib/engine.ts:209` | `engine.ts`、新增 `settings.ts` | 完全相同的运行时判断 | 无 | IPC 适配层 | 复用现有导出 |
| `Mutex` 状态容器惯例 | `EngineState`（`lib.rs`） | `EngineState`、新增 `CloseBehaviorState` | 同为「AppHandle 管理的共享可变状态」形态，但业务语义不同 | 数据形状 | Rust 壳 | 复用形态，不共享代码 |
| 错误文案表达式 `err instanceof Error ? err.message : String(err)` | `Settings.vue` 4 处 | 4 + 新增 1 | 完全相同 | 无 | UI 展示 | 就地抽取同文件 `formatErrorMessage` |
| 设置文件读写 | 无既有实现 | — | — | — | — | 新建（无重复） |
| 托盘/关闭事件 | 无既有实现 | — | — | — | — | 新建（无重复） |

## 18. Anti-DRY Abstraction Matrix

| 候选 | 业务语义一致？ | 同层？ | 真实使用点 | 变化稳定性 | 变因数 | 结论 |
|---|---|---|---|---|---|---|
| `isTauri` | 是 | 是（IPC 适配层） | 2（≥2 且语义完全一致、零变因） | 稳定 | 0 | 复用已有 helper，不复制 |
| `formatErrorMessage` | 是 | 是（同一组件模板层） | 5 | 稳定 | 0 | 就地抽取（同文件，不新建文件） |
| `Mutex` 状态形态 | 否（不同业务数据） | 是 | 2 | 稳定 | 数据形状 | 保持分离（只复用语言/框架惯例，不抽取公共包装） |
| Rust 设置读写 vs 引擎路径解析 | 否（不同领域、不同目录语义） | 是 | 各 1 | 稳定 | 目录/字段 | 保持分离 |

保持分离的理由均落在「语义不同 / 变因不同」，不以「不同模块」作为唯一理由。

## 19. Commonality Classification

| 单元 | 分类 | 目标 owner |
|---|---|---|
| `CloseBehavior` 枚举与 `settings.json` 键名 | 配置 / 常量共性 | `window.rs`（最窄稳定 owner） |
| `CloseBehavior` TS 联合与 `DEFAULT_CLOSE_BEHAVIOR` | 配置 / 常量共性 | `src/lib/settings.ts` |
| `formatErrorMessage` | UI / 设计系统共性（展示层文本归一） | `Settings.vue` 本地 |
| `isTauri` | 技术 / 基础设施共性 | 既有 `src/lib/engine.ts` |

## 20. Shared Abstraction Decisions

- `isTauri`：`reuse existing helper`；owner 保持 `engine.ts`；依赖方向 `settings.ts → engine.ts`（同层，无环）；API `() => boolean`；无副作用；不改动其实现；行为等价验证 = 直接复用同一函数。
- `formatErrorMessage`：`extract now`（同文件）；owner `Settings.vue`；API `(err: unknown) => string`；纯函数、无副作用；迁移 4 处既有调用（同一文件、同一表达式）；行为等价 = 表达式逐字相同；JSDoc 不需要（同文件私有）。
- 不晋升任何跨模块 shared 封装（无 ≥3 处稳定跨模块语义）。

## 21. Dependency Injection and Strategy Boundaries

不适用：无 shared 机制需要业务策略注入。关闭行为分支留在 `window.rs` 的 `match` 内，枚举是唯一变化点，不引入注入层。

## 22. Responsibility Split

| 层 | 职责 | 禁止 |
|---|---|---|
| 组合根 `lib.rs` | builder 接线、状态注册、命令注册、退出时停引擎 | 承载关闭行为决策逻辑 |
| 特性模块 `window.rs` | 枚举、状态、持久化、关闭决策、托盘 | 引擎生命周期、项目业务 |
| IPC 适配 `settings.ts` | 命令名映射、类型出口、环境守卫 | 交互排序、UI 文案、状态缓存 |
| 页面 `Settings.vue` | 呈现、载入态、错误态、保存顺序 | 直接拼命令名、读写文件、环境判断 |

## 23. Function Design and Public Entrypoints

```rust
// window.rs
pub struct CloseBehaviorState(Mutex<CloseBehavior>);   // Default = MinimizeToTray
impl CloseBehaviorState {
    fn current(&self) -> CloseBehavior;                 // 锁中毒 → 默认值 + 日志
    fn set(&self, next: CloseBehavior) -> Result<(), String>; // 锁中毒 → Err
}

pub fn restore_close_behavior(app: &tauri::AppHandle);  // setup 调用：读文件 → 写内存
pub fn create_tray(app: &tauri::AppHandle);             // setup 调用：建托盘，失败仅记录
pub fn handle_window_event(window: &tauri::Window, event: &tauri::WindowEvent);

#[tauri::command] pub fn get_close_behavior(state: State<'_, CloseBehaviorState>) -> CloseBehavior;
#[tauri::command] pub fn set_close_behavior(app: tauri::AppHandle, state: State<'_, CloseBehaviorState>, behavior: CloseBehavior) -> Result<(), String>;

fn settings_path(app: &tauri::AppHandle) -> Option<PathBuf>;
fn parse_close_behavior(raw: &str) -> CloseBehavior;             // 纯函数
fn load_close_behavior(path: &Path) -> CloseBehavior;            // 容错
fn save_close_behavior(path: &Path, value: CloseBehavior) -> Result<(), String>;
fn show_main_window(app: &tauri::AppHandle);
```

```ts
// src/lib/settings.ts
export type CloseBehavior = 'minimizeToTray' | 'quit'
export const DEFAULT_CLOSE_BEHAVIOR: CloseBehavior = 'minimizeToTray'
export async function getCloseBehavior(): Promise<CloseBehavior>
export async function setCloseBehavior(value: CloseBehavior): Promise<void>
```

Vue 组件内函数：`loadCloseBehavior()`、`handleCloseBehaviorChange()`、`persistCloseBehavior(value)`、`formatErrorMessage(err)`、`getCloseBehaviorLabel(value)`（仅当模板需要，避免嵌套三元）。

## 24. Functional Boundaries and Side-Effect Model

- 纯函数：`parse_close_behavior`、`formatErrorMessage`、`CloseBehavior` 的 serde 序列化。
- 副作用边界：文件 IO 仅在 `window.rs` 的 `load_*` / `save_*`；窗口动作仅在 `handle_window_event` / `show_main_window`；IPC 仅在 `settings.ts`；DOM 状态仅在 `Settings.vue`。
- 不可变数据：`getCloseBehavior()` 返回的字符串字面量直接赋值；`getCloseBehaviorLabel` 为纯映射函数，不修改入参。
- 派生状态：控件选中态由 `closeBehavior` 直接驱动，不额外存储「选中哪个」。
- 拒绝：不引入函数式工具库、不引入 `Result`-monad 风格包装。

## 25. Data Structures and Type Strategy

- Rust：
  ```rust
  #[derive(Clone, Copy, Debug, PartialEq, Eq, Default, Deserialize, Serialize)]
  #[serde(rename_all = "camelCase")]
  pub enum CloseBehavior { #[default] MinimizeToTray, Quit }

  #[derive(Serialize, Deserialize)]
  struct SettingsFile { close_behavior: Option<CloseBehavior> }
  ```
  `Option` 使字段缺失合法；未知取值由 serde 报错并被 `load_*` 捕获 → 默认值。
- TS：字符串联合类型（与 serde camelCase 输出逐字对应），不使用 `enum`（避免运行时代码与 `const enum` 编译差异）。
- 品牌类型：不需要（单一枚举，无易混淆 ID）。
- 禁止 `any`；`formatErrorMessage(err: unknown)` 用类型收窄而不是 `as`。

## 26. Contract and Adapter Boundaries

- 上下文契约：无后端 HTTP；命令契约见 spec §28.1，本次由同一作者定义，属直接消费。
- 适配边界：`settings.ts` 是唯一适配层；本请求不需要字段归一（枚举原样往返），不引入 mapper。
- 版本/兼容：Rust 枚举与 TS 联合必须成对修改；`settings.json` 的未知值必须回落而不是报错。

## 27. Pattern Decisions and Rejected Alternatives

- 变更结构：窗口关闭生命周期新增 2 值分支 + 1 个托盘订阅 + 1 处持久化。
- 决策：`direct code`，**Level 1（局部轻量形态）**，pattern family `none`。
- 信号：仅「按状态选择」一个弱信号（2 个稳定取值、1 个决策点）；无适配、无创建、无流水线、无跨模块通知。
- 形态：Rust `enum + match`（穷尽匹配）；TS 联合类型 + `async function`；Vue 内联模板。
- 拒绝：Strategy/State 抽象（2 值 1 点，抽象只增加间接层）；Command 队列（切换幂等单次写，`saveQueue` 只是排序，不是命令模式）；Facade（`settings.ts` 是薄适配，不是门面）。
- 过度设计信号：若后续新增取值只是「同一动作的不同触发条件」而无需新后置动作，说明当前 `match` 仍足够；若需要每个取值独立 UI 流程，再评估策略层。

## 28. Readability and Maintenance Guardrails

- `lib.rs` 的 builder 链新增行不得打断既有顺序；新增接线集中在 `manage` / `on_window_event` / `setup` 三处，各 ≤ 2 行。
- `window.rs` 内 `handle_window_event` 不超过 20 行；分支内不得内联复杂逻辑。
- 常量集中在 `window.rs` 顶部（`SETTINGS_FILE`、`MAIN_WINDOW_LABEL`、`TRAY_ID`、`TRAY_TOOLTIP`），与 `lib.rs` 既有常量风格一致（`RUNTIME_REVISION`）。
- 所有 `Result` 失败分支必须有 `eprintln!("VoiceSmith: {err}")` 或返回 `Err`，不得 `let _ =` 静默丢弃可诊断错误（幂等窗口动作除外：`unminimize`/`set_focus` 失败记录日志）。

## 29. Architecture Risks

| 风险 | 影响 | 缓解 |
|---|---|---|
| `get_webview_window("main")` 标签不匹配 | 双击无效 | 执行期验证标签；失败记录日志 |
| `tray-icon` feature 拉入新依赖编译失败 | 阻塞交付 | `Cargo.lock` 已含 0.25.1；`cargo check` 先行验证 |
| `on_window_event` 在 `setup` 之前注册但状态在 `setup` 中恢复 | 若在恢复前发生关闭，读到默认值 | 关闭只在用户交互后发生，先于任何关闭完成 `setup`；风险极低，记录在案 |
| 命令并发写导致文件与内存不一致 | 极端竞态 | 前端串行化（ADR-7）；Rust 侧「先写文件后改内存」保证单次一致 |
| 托盘常驻但无退出入口 | 用户困惑 | D3 已确认；提示文案说明双击恢复 |
| 新增 4 处既有错误文案替换 | 触及既有行 | 同文件行为等价替换，逐字相同表达式，plan 中限定为 5 处 |

## 30. Open Architecture Questions

| ID | 问题 | 处置 |
|---|---|---|
| AQ1 | `capabilities/default.json` 是否需要为自定义命令补权限 | 执行期用 `pnpm tauri dev` 验证（ADR-9）；需要则最小补充并记录 |
| AQ2 | `tauri.conf.json` 是否需要显式声明窗口 `label: "main"` | 默认即 `main`；若运行期 `get_webview_window("main")` 为 `None`，先查配置再决定是否显式声明（届时属配置修正，不改行为） |
| AQ3 | Windows 下托盘图标的 DPI 缩放是否清晰 | 使用 `default_window_icon`（含 32x32/128x128）；不额外生成多尺寸图标，属非验收项 |
