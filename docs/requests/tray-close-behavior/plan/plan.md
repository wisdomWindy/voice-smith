# Plan：关闭行为与系统托盘

## 1. 交付单元标识

- `request_id`: `tray-close-behavior`
- 交付单元：请求级（非拆分）
- 上游：`spec/spec.md`（已审批）、`spec/clarifications.md`、`design/architecture-design.md`、`artifacts/code-context.md`
- 状态：`plan` → 目标 `execute`

## 2. 阅读导航

| 项 | 值 |
|---|---|
| 请求目标 | 关闭窗口可配置（默认隐藏到系统托盘），双击托盘图标恢复窗口 |
| 任务总数 | 8（T1–T8） |
| 串行任务 | T1→T2→T3→T4；T5→T6；T1–T4 与 T5 无文件重叠（理论上可并行，本次串行执行） |
| 高风险任务 | T3（窗口事件与托盘）、T4（组合根接线） |
| 关键依赖 | T1 的类型/函数是 T2/T3 的前置；T4 依赖 T1–T3；T6 依赖 T5 |
| 自动验证 | `cargo test`、`cargo check`、`pnpm build` |
| 人工验证 | AC2 / AC3 / AC5（真实 Windows 桌面） |

## 3. 全局摘要

- 覆盖范围：`Cargo.toml` 启用 `tray-icon`；新增 `src-tauri/src/window.rs`（关闭行为类型、状态、持久化、关闭事件、托盘、单测）；`lib.rs` 接线；新增 `src/lib/settings.ts`；`Settings.vue` 新增「窗口与关闭」卡片；`PRD.md` 一行对齐。
- 执行主线：设置域（T1）→ 状态与命令（T2）→ 关闭事件与托盘（T3）→ 接线（T4）→ 前端适配（T5）→ 设置页（T6）→ 文档（T7）→ 验证（T8）。
- 最关键的状态流：`settings.json` → Rust 内存（唯一权威）→ 关闭事件读取 → 隐藏或退出；前端只镜像读写。
- 最大风险：`lib.rs` builder 接线错误导致关闭行为不生效或引擎不停；托盘在非 Windows 或图标缺失时降级。
- 实施前置：无未决 blocker（`spec/clarifications.md` 中 C9/C11 为执行期验证项，不阻塞开工）。

## 4. 用户意图合同承接

| 项 | 内容 | 落实任务 | 验证 |
|---|---|---|---|
| 字面要求 | 可设置关闭行为；默认最小化到任务栏；双击任务栏图标显示窗口 | T1、T2、T3、T5、T6 | AC1–AC3 |
| 实际目标 | 关闭不再中断长任务，用户显式选择才退出，有可靠恢复手势 | T3（隐藏分支不停引擎）、T6（提示文案） | AC2、AC5 |
| 禁止解释 | 不得实现成普通任务栏最小化；不得用确认弹窗代替配置；不得只本次会话生效；不得加托盘菜单/单击；不得加退出入口 | T3（无菜单、仅 DoubleClick）、T1（持久化） | 代码审查 + AC2/AC5 |
| 禁止规避 | 不得用「关闭确认」把选择权丢回用户；不得用默认值覆盖用户已保存值 | T6（载入后启用控件）、T2（先写盘后改内存） | AC1、AC7、AC8 |

## 5. 来源锚定与禁止扩展边界

- 权威来源：`spec/spec.md` §7（G1–G16）、§14（U1–U9）、§31（AC1–AC9）；`design/architecture-design.md` ADR-1–ADR-9。
- `missing-source` / 不实现：托盘菜单、单击行为、气泡提示、开机自启、单实例、主题设置（`spec` §4）。
- 相邻模块 / 常规做法不作为范围来源：不新增通用设置框架、不新增 Pinia store、不改引擎协议、不改 `styles.css`、不新增前端测试框架。
- `source-derived` 说明：UI 文案（U1–U8）逐字取自 §14，未新增业务语义；tooltip 仅为产品名 `VoiceSmith`。
- `code-fact-backed` 说明：模块拆分、`Mutex` 状态、`app_config_dir` 位置、复用 `isTauri` 均为技术约束，不产生新的产品可见内容。

## 6. 业务功能需求点与业务逻辑明细

### 6.1 业务功能点

| ID | 功能点 | 角色 | 业务对象 | 触发入口 | 前置条件 | 成功结果 | 失败结果 | 验收 |
|---|---|---|---|---|---|---|---|---|
| F1 | 查看/修改关闭行为设置 | 本机用户 | 关闭行为（二值） | 设置页「窗口与关闭」 | 设置页可用 | 值立即生效并持久化 | 显示「保存失败：…」并回滚显示 | AC1、AC7、AC8 |
| F2 | 关闭窗口（隐藏分支） | 本机用户 | 主窗口 | 标题栏关闭 / Alt+F4 | 设置为「最小化到托盘」 | 窗口隐藏，进程与引擎存活，托盘图标在 | `hide` 失败 → 保持可见可重试 | AC2 |
| F3 | 关闭窗口（退出分支） | 本机用户 | 应用进程 | 同上 | 设置为「直接退出」 | 进程退出，引擎停止 | —（退出不可回退） | AC3 |
| F4 | 托盘恢复窗口 | 本机用户 | 主窗口 | 双击托盘图标 | 托盘图标存在 | 窗口显示、还原、聚焦 | 每步失败记录日志 | AC2 |
| F5 | 启动读取设置 | 系统 | 设置文件 | 应用启动 | `setup` 执行 | 使用文件值 | 缺失/损坏 → 默认「最小化到托盘」 | AC4、AC6 |

### 6.2 业务术语

| 术语 | 定义 |
|---|---|
| 关闭行为（`CloseBehavior`） | 用户点击窗口关闭按钮时应用执行的语义，取值 `minimizeToTray`（隐藏到托盘）或 `quit`（退出应用） |
| 最小化到托盘 | 隐藏主窗口（桌面与任务栏均不可见），进程与引擎 sidecar 继续运行；托盘图标常驻 |
| 直接退出 | 应用正常退出；既有 `RunEvent::Exit` → `stop_engine` 负责停止引擎 |
| 托盘恢复 | 双击系统通知区图标使主窗口 `show` + `unminimize` + `set_focus` |
| 默认值 | 未写过设置时为 `minimizeToTray` |

### 6.3 业务规则

| ID | 规则 | 条件 | 判断顺序 | 输出 | 异常 |
|---|---|---|---|---|---|
| R1 | 关闭分支选择 | `CloseRequested` 触发 | 先 `prevent_close`，再按当前内存值 match | 隐藏或退出 | 内存锁中毒 → 取默认值（隐藏） |
| R2 | 隐藏失败 | `window.hide()` 返回 Err | 记录日志后结束 | 窗口保持可见，用户可重试 | 不得 panic |
| R3 | 退出执行 | 行为为 `quit` | `app_handle.exit(0)` | 触发 `ExitRequested` + `Exit`，引擎停止 | 幂等 |
| R4 | 托盘事件过滤 | 任意托盘事件 | 仅 `DoubleClick` 进入恢复，其余直接返回 | 恢复或忽略 | — |
| R5 | 设置写入 | 用户切换取值 | serde 校验 → 建目录 → 写文件 → 更新内存 | 成功 | 任一步失败返回 Err，内存不变 |
| R6 | 设置读取 | 启动 | 定路径 → 读文件 → 解析 → 取字段 | 合法值 | 缺失/解析失败/未知值/锁失败 → 默认值 + 日志 |
| R7 | 无设置文件 | 首次安装 | 读失败视为默认 | 不创建文件 | — |

### 6.4 分支与状态流转

```text
状态：{ 未初始化 } --setup 载入--> { 已初始化(值) }
{ 已初始化(值) } --用户切换--> { 已初始化(新值) }   （先落盘成功后切换）
{ 已初始化(值) } --关闭--> { 隐藏 } 或 { 退出(终态) }
{ 隐藏 } --双击托盘--> { 可见 }
```

不可达状态：`{ 隐藏 }` 且 `{ 进程已退出 }`（隐藏分支不退出）。

## 7. 字段展示语义与交互视觉状态合同

| ID | 元素 | 业务含义来源 | 展示格式 | 空/异常 | 默认视觉态 | 交互态 | 验证 |
|---|---|---|---|---|---|---|---|
| U1 | 「窗口与关闭」标题 | D5 | `h2` 纯文本 | — | 与相邻 card 标题一致（`card h2`） | 无 | 目视 |
| U2 | 说明「选择点击窗口关闭按钮时的行为。」 | G14 | `p.muted.small` | — | 灰色小字 | 无 | 目视 |
| U3 | 「关闭窗口时」 | G2 | `.field > span` | — | 灰色 12px | 无 | 目视 |
| U4 | 「最小化到托盘」 | D2 | radio + 文本 | 不可为空 | 未选中时默认 radio 样式 | 选中态由 `accent-color` 呈现；方向键切换 | AC1 |
| U5 | 提示「窗口隐藏到系统托盘，双击托盘图标可重新打开，任务继续运行。」 | G13 + A5/A7 | `.field-hint` | — | 11px muted | 常显 | 目视 |
| U6 | 「直接退出」 | D2 | radio + 文本 | 不可为空 | 同上 | 同上 | AC1 |
| U7 | 提示「关闭窗口即退出应用。」 | G13 + A8 | `.field-hint` | — | 11px muted | 常显 | 目视 |
| U8 | 「保存失败：{错误}」 | G15 | `.banner` 红条 | 无错误不渲染 | 红色错误条 | 出现直到下次成功 | AC7 |
| U9 | 托盘 tooltip「VoiceSmith」 | G9 | 系统托盘 tooltip | — | 系统默认 | 悬浮时显示 | 目视 |

无链接、无跳转、无业务强调、无 hover 专属样式需求；不得新增强调样式。

## 8. 执行效率与上下文预算

- `speed_profile`: `S2 scoped`；artifact density `full`。
- 最低安全档位理由：跨 Rust/Vue 两栈、新增持久化与托盘、涉及状态所有权，但边界单一。
- execute 最小上下文闭包：`src-tauri/src/lib.rs`（1–30、1300–1360 行）、`src-tauri/Cargo.toml`、`src/views/Settings.vue`（全文 122 行）、`src/lib/engine.ts`（209–248 行）、`src/styles.css`（`.card/.field/.check/.field-hint/.banner` 定义）、`tsconfig.json`。
- 不读：`sidecar/*`、`src/stores/*`（除确认不使用）、其它 `views/*`、`docs/prd/*`。
- 升级信号：需要改引擎生命周期、需要新增前端状态层、需要新增全局 CSS 类 → 先升级 profile 并回退补工件。
- 验证命令范围：`cargo test`（module 内单测）、`cargo check`、`pnpm build`；人工 `pnpm tauri dev`（可能触发 `stage:engine`，见 T8 说明）。

## 9. 自愈闭环计划

- execute 后必须进入 `verify → review`，缺陷不由用户发现。
- 验证手段：`cargo test`、`cargo check`、`pnpm build`、代码链路复查（`code-context.md` §变更后链路复查清单）、人工 AC2/AC3/AC5。
- review 必查缺陷类别与默认回流：
  | 类别 | 回流目标 |
  |---|---|
  | requirement-mismatch（行为/文案偏离 spec） | `spec` |
  | plan-gap（缺文件/符号/步骤） | `plan` |
  | architecture-gap（owner/依赖/状态拓扑偏离） | `architecture-design` |
  | logic-error / syntax-type-error / runtime-error | `execute` |
  | code-organization-error（残留符号、导入、死代码） | `execute` |
  | maintainability-error / technical-debt-blocker | `execute`（结构性则 `plan`） |
- bounded-loop：单交付单元 `≤ 7` iterations；同一 blocker 同一 owning stage 连续失败 `≤ 2`；同一 blocker 总失败 `≤ 3`；无新证据/无修复/无更窄诊断 → `blocked`。
- 修复后复查证据：命令输出、diff、链路 grep、人工步骤复跑。
- 完成条件：`self-healing loop compliance: pass`、`self-healing loop assessment: pass`、remaining blockers `none`。

## 10. 执行可用性合同

- 结论：`ready for execute`。
- 精确范围：§5 所述 6 个文件改动 + 1 个新增 Rust 文件 + 1 个新增 TS 文件；不做的见 `spec` §4。
- 纯技术假设（可逆、非用户可见）：
  1. `main` 窗口标签默认为 `main`（Tauri 默认）；若为 `None`，先查 `tauri.conf.json` 再决定是否显式声明（AQ2）。
  2. `settings.json` 使用 `fs::write` 直接覆盖（单字段小文件，容错读兜底）。
  3. 保存串行化使用 Promise 链（ADR-7）。
- 业务可执行性：F1–F5、R1–R7、U1–U9 已逐条定义，无需推测。
- 数据合同：`CloseBehavior`（Rust enum / TS 联合）、`settings.json` schema、命令签名（§14）。
- 状态与流程：见 §6.4 与各任务。
- 依赖与清理：见 §16 变更链路审查。
- 验证合同：见 §33。

## 11. 任务拆解

### T1 — Rust 设置域（类型 + 容错读 + 写 + 单测，TDD）

- 目标：在 `src-tauri/src/window.rs` 建立 `CloseBehavior` 与设置文件读写，纯逻辑可单测。
- 规格映射：spec §15.4、§25、§28.2；G3/G8/G10/G12；ADR-3。
- 来源锚定：`confirmed-decision` D2 + `source-backed` SRC-1/§SRC-4；`product-content delta: none`（无 UI、无文案）。
- 范围与符号：新增 `window.rs`：
  - 常量：`SETTINGS_FILE = "settings.json"`、`CLOSE_BEHAVIOR_KEY = "close_behavior"`（若需要）。
  - `pub enum CloseBehavior { MinimizeToTray, Quit }`（`Clone, Copy, Debug, PartialEq, Eq, Default, Serialize, Deserialize`，`#[serde(rename_all="camelCase")]`，默认 `MinimizeToTray`）。
  - `struct SettingsFile { close_behavior: Option<CloseBehavior> }`（`Serialize, Deserialize`，`#[serde(default)]`）。
  - `fn parse_close_behavior(raw: &str) -> CloseBehavior`（纯函数：先按 `SettingsFile` 解析，失败或字段 `None` → 默认值；不做字符串匹配猜测）。
  - `fn load_close_behavior(path: &Path) -> CloseBehavior`（读文件失败 → 默认值 + `eprintln!`）。
  - `fn save_close_behavior(path: &Path, value: CloseBehavior) -> Result<(), String>`（`create_dir_all(parent)` → `fs::write`）。
  - `#[cfg(test)] mod tests`：5 个用例（缺失 / 损坏 / 未知值 / 往返 / 目录自动创建）。
- 前置条件：无。
- 实现顺序（TDD）：先写 5 个测试（red：函数不存在）→ 实现最小代码（green）→ 整理（refactor：常量、日志文案统一）。
- 交互与状态约束：无 UI；写入必须整体覆盖，不追加。
- 数据约束：文件 UTF-8、无 BOM；JSON 结构 `{ "close_behavior": "minimizeToTray" }`；字段缺失合法。
- 禁止扩展：不得新增第二份设置文件、不得读 `app_data_dir`、不得新增 `Result` 之外错误类型。
- 测试：`cargo test window::tests`。
- 风险与回退：文件写失败语义需与 T2 一致（返回 Err）；若 `serde` 依赖不可用（已确认在 `Cargo.toml`），回退到手工 JSON 序列化属重新设计，需回退 `plan`。

```mermaid
flowchart TD
  A[写 5 个单测] --> B{测试红?}
  B -->|是| C[实现 enum + parse]
  C --> D[实现 load]
  D --> E[实现 save]
  E --> F[cargo test]
  F -->|绿| G[完成 T1]
  F -->|红| H[定位失败用例] --> C
  B -->|否, 意外通过| I[检查用例是否真的覆盖缺失/损坏/未知值] --> C
```

### T2 — Rust 状态与 IPC 命令

- 目标：`CloseBehaviorState` + `get_close_behavior` / `set_close_behavior` + 启动恢复。
- 规格映射：spec §15.4/§15.5、§23；G11；ADR-2、ADR-3。
- 来源锚定：`code-fact-backed` G11/G12；`product-content delta: none`。
- 范围与符号（`window.rs`）：
  - `pub struct CloseBehaviorState(Mutex<CloseBehavior>)`；`Default` → `MinimizeToTray`。
  - `fn current(&self) -> CloseBehavior`（`lock()` 失败 → 默认值 + 日志）。
  - `fn set(&self, next) -> Result<(), String>`（`lock()` 失败 → `Err("设置状态不可用")`）。
  - `pub fn restore_close_behavior(app: &tauri::AppHandle)`：`settings_path(app)` → `load_close_behavior` → `set`（失败仅日志）。
  - `fn settings_path(app: &tauri::AppHandle) -> Option<PathBuf>`：`app.path().app_config_dir().ok().map(|d| d.join(SETTINGS_FILE))`。
  - `#[tauri::command] pub fn get_close_behavior(state: State<'_, CloseBehaviorState>) -> CloseBehavior`。
  - `#[tauri::command] pub fn set_close_behavior(app: tauri::AppHandle, state: State<'_, CloseBehaviorState>, behavior: CloseBehavior) -> Result<(), String>`：
    1. `settings_path` 为 `None` → `Err("无法定位应用配置目录")`；
    2. `save_close_behavior(path, behavior)?`；
    3. `state.set(behavior)`；
    4. 成功返回 `Ok(())`。
- 前置条件：T1 完成。
- 交互与状态约束：写入顺序固定「先文件、后内存」；失败时内存不变。
- 数据约束：命令参数名 `behavior`；返回值与 TS 联合逐字对应。
- 禁止扩展：不得新增「重置为默认」命令、不得新增第二个状态容器。
- 测试：`cargo check`（命令签名）+ 单测覆盖 `current` 默认值；`set` 中毒分支不单测（构造中毒需 `panic` 传播，成本高于收益，记录为人工审查项）。
- 风险与回退：`State<'_, T>` 生命周期写法错误 → 编译报错即修，不改变行为。

```mermaid
flowchart TD
  A[定义 CloseBehaviorState] --> B[实现 current/set]
  B --> C[实现 settings_path + restore]
  C --> D[实现两个 command]
  D --> E[cargo check]
  E -->|通过| F[完成 T2]
  E -->|失败| G[修签名/生命周期] --> E
```

### T3 — Rust 关闭事件与系统托盘

- 目标：拦截关闭事件按设置执行；创建常驻托盘并处理双击恢复。
- 规格映射：spec §15.2/§15.3、§30 E7/E8/E9；G5/G6/G7/G9；ADR-4、ADR-5。
- 来源锚定：`confirmed-decision` D1/D3/D4 + `source-backed` SRC-1；`product-content delta: none`（无新增文案，tooltip 属 U9 已在 spec 定义）。
- 范围与符号（`window.rs`）：
  - 常量 `MAIN_WINDOW_LABEL = "main"`、`TRAY_ID = "main-tray"`、`TRAY_TOOLTIP = "VoiceSmith"`。
  - `pub fn handle_window_event(window: &tauri::Window, event: &tauri::WindowEvent)`：
    - `WindowEvent::CloseRequested { api, .. }` → `api.prevent_close()`；
    - 读 `window.app_handle().state::<CloseBehaviorState>().current()`；
    - `MinimizeToTray` → `window.hide()`，Err 则 `eprintln!`；
    - `Quit` → `window.app_handle().exit(0)`。
  - `pub fn create_tray(app: &tauri::AppHandle)`：
    - `let Some(icon) = app.default_window_icon().cloned() else { eprintln!(...); return; }`；
    - `TrayIconBuilder::with_id(TRAY_ID).icon(icon).tooltip(TRAY_TOOLTIP).on_tray_icon_event(|tray, event| { if let TrayIconEvent::DoubleClick { .. } = event { show_main_window(tray.app_handle()); } }).build(app)`；Err → `eprintln!`。
  - `fn show_main_window(app: &tauri::AppHandle)`：`get_webview_window(MAIN_WINDOW_LABEL)`；`show()` / `unminimize()` / `set_focus()` 各步 Err 记录日志。
- 前置条件：T1/T2 完成（需 `CloseBehaviorState`）。
- 交互与状态约束：不设菜单（D3）；不处理 `Click`/`Enter`/`Move`；托盘不销毁。
- 数据约束：无。
- 禁止扩展：不得添加 `Menu`、不得添加 `show_menu_on_left_click`、不得在 `handle_window_event` 中读写设置文件。
- 测试：`cargo check`；人工 AC2。
- 风险与回退：`TrayIconEvent` 导入路径（`tauri::tray::TrayIconEvent`）编译报错即修；托盘创建失败不阻塞启动。

```mermaid
flowchart TD
  A[handle_window_event] --> B{CloseRequested?}
  B -->|否| Z[忽略]
  B -->|是| C[prevent_close]
  C --> D{当前行为}
  D -->|minimizeToTray| E[window.hide]
  E -->|Ok| Z
  E -->|Err| F[记录日志, 窗口保持可见] --> Z
  D -->|quit| G[app.exit 0]
  H[create_tray] --> I{默认图标存在?}
  I -->|否| J[记录日志并返回]
  I -->|是| K[build 托盘 + 订阅 DoubleClick]
  K --> L{DoubleClick}
  L -->|是| M[show + unminimize + set_focus]
  L -->|否| N[忽略]
```

### T4 — 组合根接线与构建特性

- 目标：让 T1–T3 真正生效，同时保持 `run()` 可读与既有退出逻辑不变。
- 规格映射：spec §15、§19；ADR-1、ADR-9。
- 来源锚定：`code-fact-backed`（接线）；`product-content delta: none`。
- 范围与符号：
  - `src-tauri/Cargo.toml`：`tauri = { version = "2", features = ["tray-icon"] }`。
  - `src-tauri/src/lib.rs`：顶部 `mod window;`；builder 链新增
    - `.manage(window::CloseBehaviorState::default())`
    - `.on_window_event(window::handle_window_event)`
    - `generate_handler![... , window::get_close_behavior, window::set_close_behavior]`
    - `setup` 内、`start_engine` 之后新增 `window::restore_close_behavior(app.handle()); window::create_tray(app.handle());`
    - `RunEvent::Exit` 分支保持不变。
- 前置条件：T1–T3 完成。
- 交互与状态约束：`restore` 必须在 `create_tray` 之前（托盘事件需要状态已就绪）。
- 数据约束：无。
- 禁止扩展：不得重排 `lib.rs` 既有代码、不得改 `start_engine`/`stop_engine`、不得改 `tauri.conf.json`（除非 AQ2 命中）。
- 测试：`cargo check`、`cargo test`。
- 风险与回退：`on_window_event` 位置影响编译；`manage` 与 `setup` 顺序需正确。失败回退：逐条注释定位，不改变行为。

```mermaid
flowchart TD
  A[改 Cargo.toml features] --> B[lib.rs 加 mod window]
  B --> C[加 manage + on_window_event]
  C --> D[注册 2 个命令]
  D --> E[setup 内 restore + create_tray]
  E --> F[cargo check]
  F -->|通过| G[cargo test] --> H[完成 T4]
  F -->|失败| I{错误类型}
  I -->|feature/依赖| A
  I -->|签名/生命周期| D
```

### T5 — 前端 IPC 适配模块

- 目标：`src/lib/settings.ts` 提供类型与两个 IPC 函数，复用 `isTauri()`。
- 规格映射：spec §23、§28.1；ADR-6。
- 来源锚定：`code-fact-backed`；`product-content delta: none`（无文案）。
- 范围与符号：新增 `src/lib/settings.ts`：
  ```ts
  import { isTauri } from './engine'
  export type CloseBehavior = 'minimizeToTray' | 'quit'
  export const DEFAULT_CLOSE_BEHAVIOR: CloseBehavior = 'minimizeToTray'
  export async function getCloseBehavior(): Promise<CloseBehavior>
  export async function setCloseBehavior(value: CloseBehavior): Promise<void>
  ```
  - 内部：`isTauri()` 为 false → `get` 返回默认值、`set` 直接 `return`；
  - 动态 `const { invoke } = await import('@tauri-apps/api/core')`（与 `engine.ts` 一致）；
  - `invoke<CloseBehavior>('get_close_behavior')` / `invoke('set_close_behavior', { behavior: value })`；
  - JSDoc `@see` 指向命令名（架构 §20 要求）。
- 前置条件：T4（命令名已确定；实际调用可先写）。
- 交互与状态约束：无状态、无缓存、无排序逻辑（ADR-7）。
- 数据约束：类型必须与 Rust serde 输出逐字一致。
- 禁止扩展：不得读 `localStorage`、不得加第二份 `isTauri` 实现、不得加默认参数以外的能力。
- 测试：`pnpm build` 类型检查。
- 风险与回退：动态 import 路径错误 → 类型检查会暴露。

```mermaid
flowchart TD
  A[新建 settings.ts] --> B[定义类型与常量]
  B --> C[实现 getCloseBehavior]
  C --> D[实现 setCloseBehavior]
  D --> E[pnpm build]
  E -->|通过| F[完成 T5]
  E -->|失败| G[修类型/导入] --> E
```

### T6 — 设置页「窗口与关闭」卡片

- 目标：渲染设置项、载入当前值、切换即保存、失败回滚可见。
- 规格映射：spec §13、§14（U1–U8）、§15.1、§16、§30 E6/E10/E11；ADR-7。
- 来源锚定：`confirmed-decision` D5 + `source-derived` G13/G14；product-content delta：U1–U8（逐字）。
- 范围与符号（`src/views/Settings.vue`）：
  - script 新增：`import { DEFAULT_CLOSE_BEHAVIOR, getCloseBehavior, setCloseBehavior, type CloseBehavior } from '../lib/settings'`；
  - 状态：`const closeBehavior = ref<CloseBehavior>(DEFAULT_CLOSE_BEHAVIOR)`、`const isCloseBehaviorLoaded = ref(false)`、`const closeBehaviorError = ref('')`、`let saveQueue: Promise<void> = Promise.resolve()`；
  - 函数：`formatErrorMessage(err: unknown): string`（替换既有 4 处表达式 + 新代码使用）、`loadCloseBehavior()`、`persistCloseBehavior(value: CloseBehavior)`、`handleCloseBehaviorChange()`；
  - 模板：在现有「引擎与更新」`div.card` 之后新增第二个 `div.card`，含 `card-head`（`h2` + `p.muted.small`）、`div.field`（`span` 标签 + 两个 `label.check` radio + `small.field-hint`）、`p.banner` 错误条。
  - `onMounted` 内追加 `void loadCloseBehavior()`（保留既有 `checkUpdate`）。
- 精确模板（execute 照此实现，文案逐字）：

```html
<div class="card">
  <div class="card-head">
    <div>
      <h2>窗口与关闭</h2>
      <p class="muted small">选择点击窗口关闭按钮时的行为。</p>
    </div>
  </div>
  <div class="field">
    <span>关闭窗口时</span>
    <label class="check">
      <input v-model="closeBehavior" type="radio" name="closeBehavior" value="minimizeToTray"
             :disabled="!isCloseBehaviorLoaded" @change="handleCloseBehaviorChange" />
      <span>最小化到托盘</span>
      <small class="field-hint">窗口隐藏到系统托盘，双击托盘图标可重新打开，任务继续运行。</small>
    </label>
    <label class="check">
      <input v-model="closeBehavior" type="radio" name="closeBehavior" value="quit"
             :disabled="!isCloseBehaviorLoaded" @change="handleCloseBehaviorChange" />
      <span>直接退出</span>
      <small class="field-hint">关闭窗口即退出应用。</small>
    </label>
  </div>
  <p v-if="closeBehaviorError" class="banner">{{ closeBehaviorError }}</p>
</div>
```

- 行为合同：
  - `loadCloseBehavior()`：`try { closeBehavior.value = await getCloseBehavior() } catch (err) { closeBehaviorError.value = \`读取设置失败：${formatErrorMessage(err)}\` } finally { isCloseBehaviorLoaded.value = true }`。
  - `handleCloseBehaviorChange()`：`const requested = closeBehavior.value; saveQueue = saveQueue.then(() => persistCloseBehavior(requested)).catch(() => {})`。
  - `persistCloseBehavior(value)`：`try { await setCloseBehavior(value); closeBehaviorError.value = '' } catch (err) { closeBehaviorError.value = \`保存失败：${formatErrorMessage(err)}\`; try { closeBehavior.value = await getCloseBehavior() } catch {} }`。
  - 无保存按钮、无 toast、无确认。
- 前置条件：T5 完成。
- 数据约束：`closeBehavior` 只存字面量；不回写 localStorage。
- 禁止扩展：不得新增组件、不得改 `styles.css`、不得改其它设置项、不得加 tooltip 说明以外的文案。
- 测试：`pnpm build`；人工 AC1/AC7。
- 风险与回退：连续切换乱序（由 `saveQueue` 保证）；载入失败后控件仍可用（E11）。

```mermaid
flowchart TD
  A[onMounted] --> B[loadCloseBehavior]
  B -->|成功| C[设值 + loaded]
  B -->|失败| D[错误文案 + loaded]
  C --> E[用户切换]
  D --> E
  E --> F[入队 persistCloseBehavior]
  F --> G[setCloseBehavior]
  G -->|成功| H[清空错误]
  G -->|失败| I[错误文案 + 重新 get 回滚]
  H --> J[完成]
  I --> J
```

### T7 — PRD 文档对齐

- 目标：`PRD.md:490` 与新行为一致，消除文档-实现冲突。
- 规格映射：G16 / A10 / AC9。
- 来源锚定：`confirmed-decision` D4；product-content delta：文档文案（A10）。
- 范围与符号：`PRD.md` 第 11 章「交互原则」中「长任务可最小化到托盘；关闭窗口二次确认，不误杀。」改为体现可配置关闭行为，例如：
  「长任务可最小化到托盘；关闭窗口行为可配置（默认最小化到托盘，双击托盘图标恢复，可直接退出），不误杀。」
- 前置条件：无（可与代码并行）。
- 禁止扩展：不得改其它 PRD 条目、不得改 `docs/adr`。
- 测试：`git diff PRD.md` 只 1 行变化。
- 风险与回退：文案需与实现一致；若实现改为无「双击恢复」措辞，文档需同步（以 D1/D3 为准）。

```mermaid
flowchart TD
  A[定位 PRD.md:490] --> B[改写为可配置关闭行为]
  B --> C[git diff 检查仅 1 行]
  C -->|是| D[完成 T7]
  C -->|否| E[还原多余改动] --> C
```

### T8 — 全量验证与自检

- 目标：产出 verify 证据，覆盖 AC1–AC9 中可自动化的部分。
- 规格映射：§9 自愈闭环、§31。
- 来源锚定：`code-fact-backed`；`product-content delta: none`。
- 范围：运行 `cargo test`、`cargo check`、`pnpm build`；执行 `code-context.md` 复查清单 1–6；记录人工验收步骤与结果。
- 前置条件：T1–T7 完成。
- 命令（Windows PowerShell，`workdir=src-tauri`）：`cargo test`；`cargo check`。
- 命令（仓库根）：`pnpm build`。
- 人工步骤（交付说明中给出）：`pnpm tauri dev` → 设置页确认默认值 → 关闭窗口 → 观察托盘 → 双击恢复 → 改「直接退出」→ 关闭确认退出 → 重启确认设置保持。
- 风险与回退：首次 `cargo` 全量编译耗时较长（`target/` 不存在），允许后台执行并记录耗时；`pnpm tauri dev` 依赖 `stage:engine` 是否可用，若不可用则记录原因并以代码审查 + 构建通过作为替代证据（不得声称已人工验证）。

```mermaid
flowchart TD
  A[cargo test] --> B{通过?}
  B -->|否| C[回流 execute 修复] --> A
  B -->|是| D[cargo check]
  D --> E{通过?}
  E -->|否| C
  E -->|是| F[pnpm build]
  F --> G{通过?}
  G -->|否| C
  G -->|是| H[链路 grep 复查]
  H --> I[人工验收 or 记录未运行原因]
  I --> J[进入 verify]
```

## 12. 功能拆解明细

### 12.1 设置卡片（交互行为）

- 触发入口：设置页路由 `/settings`。
- 前置条件：页面挂载完成。
- UI 变化：新卡片出现在「引擎与更新」之后；载入完成前两个 radio `disabled`。
- 调用动作：`get_close_behavior`（挂载 / 失败重同步）、`set_close_behavior`（切换）。
- 二次确认：无。
- loading：无 spinner；以 `disabled` 表达未就绪；保存中不额外禁用（`saveQueue` 保证顺序）。
- 成功提示：无（选中态即反馈）；失败提示：`.banner` 文案。
- 重试方式：再次切换同一/另一选项。

### 12.2 关闭事件（流程型）

- 起点：`CloseRequested`。
- 判断：当前行为取值。
- 终点：窗口隐藏（可恢复）或进程退出（终态）。
- 异常分支：`hide` 失败 → 保持可见。
- 回退/重试：用户可再次点击关闭。
- 交接点：退出分支交接给 `RunEvent::Exit` → `stop_engine`。

### 12.3 托盘（交互行为）

- 触发：双击托盘图标。
- 前置：托盘已创建。
- UI 变化：主窗口显示、还原、聚焦。
- 副作用：无。
- 失败：每步日志。

## 13. 项目脚手架与初始化策略

不适用：既有 Tauri + Vue 工程内新增功能，无脚手架 / starter 决策。

## 14. API 对接与类型策略

| 项 | 内容 |
|---|---|
| 契约来源 | 本次 `spec` §28.1（Rust 与 TS 同作者定义，非后端 HTTP） |
| 命令 | `get_close_behavior`（无参 → `"minimizeToTray" \| "quit"`）；`set_close_behavior`（`{ behavior }` → void / rejected） |
| 请求层 | `src/lib/settings.ts`（唯一 invoke 点） |
| 类型复用 | Rust `#[serde(rename_all="camelCase")]` 产出与 TS 联合逐字对应；无生成类型 |
| adapter / mapper | 不需要（枚举原样往返，无字段归一） |
| 错误态 | `set` 失败 → rejected promise → UI `.banner` |
| 回归验证 | `cargo test`（Rust 侧）+ `pnpm build` + 人工 AC |

## 15. 依赖关系

```text
T1 ──► T2 ──► T3 ──► T4 ──► T8
T5 ──► T6 ───────────────────► T8
T7 ──────────────────────────► T8
```

- 串行：T1→T2→T3→T4。
- 可并行（无文件重叠）：T5/T6 与 T1–T4；T7 与全部。本次单 agent 串行执行，不启用 workflow 并行（`workflow-efficiency.md`：S2 且无独立子单元收益）。

## 16. 变更链路审查

- 变更链路：`main.rs → run() → builder → 事件循环 / setup`；`router → Settings.vue → settings.ts`。
- 既有代码修改：`lib.rs`（新增 6 处接线）、`Settings.vue`（新增卡片 + 收敛 5 处错误表达式）、`Cargo.toml`（1 行）、`PRD.md`（1 行）。
- 修改前证据：见 `artifacts/code-context.md`（无 tray/CloseRequested 引用；`isTauri` 引用清单；`Settings.vue` 4 处重复表达式）。
- 测试引用：无测试文件引用上述符号（`src` 无测试文件），无测试适配面。
- 修改后复查：`code-context.md` §变更后链路复查清单 1–7。
- 干净标准：无多余 import、无残留旧错误表达式、无未注册命令、无重复托盘创建、无第二停引擎路径。

## 17. 整洁性与复杂度控制

- 新增 Rust 文件 1 个、TS 文件 1 个；新增 Vue 组件 0；新增全局 CSS 类 0。
- `window.rs` 目标 ≤ 260 行（含单测）；`handle_window_event` ≤ 20 行。
- 常量集中 `window.rs` 顶部与 `Settings.vue` script 顶部（无 magic string 散落）。
- 不引入 trait / 泛型设置框架 / manager / factory。
- `lib.rs` 新增行不改既有顺序，避免大 diff。

## 18. 局部性与文件抽取决策

| 逻辑 | 调用方 | 决策 | 理由 |
|---|---|---|---|
| Rust 设置读写 | 命令 2 + 单测 | `window.rs` 同文件 | 同业务能力，独立文件无收益 |
| `settings.ts` | `Settings.vue` 1 | 独立文件 | 既有 IPC 适配层惯例（`updater.ts` 同样 `import { isTauri } from './engine'`）；属 adapter 边界 |
| `saveQueue` | `Settings.vue` 1 | 组件内闭包 | 交互排序不跨页面复用 |
| `formatErrorMessage` | `Settings.vue` 5 | 同文件本地函数 | 同文件同语义 ≥3，就地收敛；禁止新建 utils 文件 |

## 19. Vue 组件抽取决策

- 候选：`CloseBehaviorSetting` → `keep inline`；真实生产调用方 `1`；抽取会引入 props/emit 传参链且无复用收益；`Settings.vue` 增加约 35 行可读性可接受；无 props/emits/slot 合同；状态 owner 保持 `Settings.vue`；不涉及数据归一；不新增 class 长度风险。

## 20. 前端专家级工程约束

- 用户旅程：设置页 → 看到当前值 → 切换 → 立即生效；关闭 → 托盘 → 双击恢复。
- 状态所有权：权威在 Rust；`closeBehavior` 为读镜像；`isCloseBehaviorLoaded` / `closeBehaviorError` / `saveQueue` 为组件交互态。
- 数据生命周期：见 §6.3 R5/R6。
- 异步正确性：`saveQueue` 串行；失败后 `getCloseBehavior()` 重同步；无去重/取消需求（幂等写）。
- 交互韧性：原生 radio 键盘可达、载入前 disabled、错误可见、无破坏性操作。
- 性能：无 watch、无轮询、单次 IPC。
- 演进安全：新增取值改 3 处；无 feature flag。
- 可测试性：Rust 纯函数单测；前端类型检查 + 人工。

## 21. 前端架构质量计划

| 架构决策 | 执行任务 | 验证 |
|---|---|---|
| ADR-1 模块边界 | T1–T4 | `grep "window::" lib.rs` 仅接线；`window.rs` 不引用 lib 私有项 |
| ADR-2 状态所有权 | T2 | 代码审查：唯一写入点 `set_close_behavior` + `restore` |
| ADR-3 持久化 | T1/T2 | 单测 + 文件实验（AC6） |
| ADR-6 前端边界 | T5/T6 | `grep -r "close_behavior" src` 仅 `lib/settings.ts` |
| ADR-7 保存顺序 | T6 | 代码审查 + 人工 AC8 |
| complexity budget | T1–T6 | 文件数 / 行数 / 新增类 检查 |

## 22. 生产代码质量约束

- 类型先行：Rust enum + `SettingsFile`；TS 联合类型；禁止 `any`。
- fail-fast：`save` 返回 `Err`；`set` 失败不改内存；读失败回落并记录。
- 严格空值：Rust `Option<CloseBehavior>` 仅用于「字段可缺失」；TS 不用 `?.` 掩盖未载入。
- 可维护优先：无 memo/cache；不引入 store。
- 纯函数优先：`parse_close_behavior`、`formatErrorMessage`。
- 命名：`isCloseBehaviorLoaded`、`handleCloseBehaviorChange`、`persistCloseBehavior`、`loadCloseBehavior`、`formatErrorMessage`；Rust `current` / `set` / `load_close_behavior` / `save_close_behavior`。
- 边界 UI 状态：载入禁用、错误红条、无空态。
- 锁中毒：读回落默认、写返回 Err。

## 23. 代码评审预检合同

| 维度 | 合同 |
|---|---|
| 健壮性 | 设置文件读取全部失败路径容错；`hide`/`show`/`build` 失败记录日志不 panic；IPC rejected 必须在 UI 捕获（`try/catch`）；`get_webview_window` 为 `None` 时直接返回 |
| 可维护性 | `window.rs` 单文件 ≤ 260 行；`handle_window_event` ≤ 20 行；常量集中；`Settings.vue` 新逻辑 ≤ 40 行；无 >150 行混合职责函数 |
| 性能与内存 | 无高频事件、无订阅（托盘回调为系统事件）、无定时器、无需 cleanup；关闭事件不读文件 |
| 项目规范一致性 | 不换技术栈；Rust 保持 `Result<_, String>` + `eprintln!`；前端保持 `isTauri` + 动态 import；样式复用既有类；不新增 CSS；不引入新依赖（`serde`/`serde_json`/`fs` 已存在，仅启用已锁定的 `tray-icon` feature） |

## 24. 人工评审可通过性约束

- 允许改动：`src-tauri/Cargo.toml`、`src-tauri/src/lib.rs`、`src-tauri/src/window.rs`（新）、`src/lib/settings.ts`（新）、`src/views/Settings.vue`、`PRD.md`。
- 不在范围：其他所有文件；不得整体格式化；不得重排 `lib.rs`；不得改 `styles.css`；不得改 `tauri.conf.json`（除非 AQ2）。
- 局部惯例：见 `code-context.md`。
- hunk 映射：每个 hunk → T1–T7。
- pre-review self-check：无 debug print（`eprintln!` 为既有日志风格，仅错误路径）、无 dead code、无 stale comment、无未使用 import/export、无未适配测试。
- reviewer 证据：`cargo test` / `cargo check` / `pnpm build` 输出、`git diff --stat`、人工验收记录。

## 25. 架构复用与公共逻辑抽取

| 候选 | 决策 | 执行 |
|---|---|---|
| `isTauri` | 复用 | `settings.ts` 直接 `import { isTauri } from './engine'`（与 `updater.ts` 一致） |
| `Mutex` 状态形态 | 保持分离 | 只沿用语言惯例，不抽公共包装 |
| 错误文案表达式 | 就地抽取 | `Settings.vue` 新增 `formatErrorMessage`，替换 4 处既有 + 新增使用；行为等价（表达式逐字相同） |
| 设置文件读写 | 新建 | 无重复 |

JSDoc：`settings.ts` 两个函数加 `@see get_close_behavior` / `@see set_close_behavior`。

## 26. 函数式编程约束

- 纯函数：`parse_close_behavior`、`formatErrorMessage`。
- 不可变输入：`getCloseBehavior()` 返回值直接赋值；不修改 `closeBehavior` 对象（字面量）。
- 副作用边界：文件 IO 在 `window.rs`；IPC 在 `settings.ts`；DOM 状态在 `Settings.vue`。
- 语义归一：仅在 `load_close_behavior` 内完成；Vue 不做归一。
- 派生状态：选中态由 `closeBehavior` 驱动，不额外存。
- 不引入函数式库。

## 27. Tailwind 样式约束

项目未使用 Tailwind，authored styling 由全局 `src/styles.css` 语义类承载（`code-fact-backed` 例外，见 spec §15.5）。执行约束：

- 只复用 `.card` / `.card-head` / `.field` / `.check` / `.field-hint` / `.banner` / `.muted` / `.small`。
- 不新增 CSS 类、不写 scoped style、不写 inline style。
- class 值保持模板内可审查；单行 ≤ 100 字符（本项目模板行宽习惯）。
- 条件类只用 `v-if` 控制 `.banner` 存在。

## 28. 模式决策与替代方案

- 深度：Level 1 局部轻量形态；决策 `direct code`；pattern family `none`。
- 执行形态：Rust `enum + match`；TS 联合 + `async function`；Vue 内联模板 + 组件内闭包队列。
- 被拒候选：Strategy/State（2 值 1 决策点）、Command（无队列语义，`saveQueue` 仅排序）、Facade（`settings.ts` 是薄适配）。
- execute 不得现场改用：不得引入 trait/strategy/manager，不得为「以后可能扩展」预留注册表。

## 29. 代码上下文与影响范围

见 `artifacts/code-context.md`。关键点：无 tray/CloseRequested 既有实现；`target/` 不存在（首次编译）；无前端测试基础设施。

## 30. 并行执行建议

- 不启用 workflow 并行：8 个任务中 6 个强串行，T5/T6 与 Rust 部分虽无文件重叠，但单 agent 串行更省协调成本，且 S2 档不满足「独立工作单元有真实收益」的并行门槛。
- 允许并行读：T8 期间可同时收集 `cargo` 与 `pnpm` 输出。

## 31. 触发与上下文准备

- 触发：用户本会话需求已确认 D1–D5，无外部触发。
- 上下文：`state.json`、`spec`、`architecture-design`、`code-context`。
- 人工介入点：AC2/AC3/AC5 的真实桌面验证；若 AQ1（capability）命中，需记录后继续，不阻塞用户。

## 32. 受影响文件或模块

| 文件 | 类型 | 任务 |
|---|---|---|
| `src-tauri/Cargo.toml` | 修改 | T4 |
| `src-tauri/src/window.rs` | 新增 | T1–T3 |
| `src-tauri/src/lib.rs` | 修改 | T4 |
| `src/lib/settings.ts` | 新增 | T5 |
| `src/views/Settings.vue` | 修改 | T6 |
| `PRD.md` | 修改 | T7 |

## 33. 测试策略

| 层 | 手段 | 覆盖 |
|---|---|---|
| Rust 纯逻辑 / IO | `cargo test`（`window::tests`，5 用例） | 缺失、损坏、未知值、往返、目录创建 |
| Rust 编译/类型 | `cargo check` | 命令签名、事件回调、托盘 API |
| 前端类型 | `pnpm build`（`vue-tsc --noEmit`） | 类型联合、组件模板绑定 |
| 人工 | 真实 Windows 运行 | AC1、AC2、AC3、AC4、AC5、AC7（注入不可写目录可选） |
| 未覆盖声明 | 无自动化 GUI 测试；无 macOS/Linux 验证；`set` 锁中毒分支未单测 | 记录在 verification |

TDD 说明：Rust 侧按 red→green 实施（T1 先写测试）。前端无测试基础设施（C10），不新增框架，采用类型检查 + 人工验收作为替代证据。

## 34. 观察与人工介入点

- 观察：`cargo test` 输出、`pnpm build` 输出、`git diff --stat`。
- 人工介入：AC2/AC3/AC5 需真实桌面；若 `pnpm tauri dev` 因 `stage:engine` 不可用而无法启动，需用户在本机执行并回报结果，此时 verify 记录为「部分人工项未执行」。

## 35. 回滚说明

- 代码回滚：删除 `window.rs`、`settings.ts`，还原 `lib.rs` / `Cargo.toml` / `Settings.vue` / `PRD.md`（`git checkout -- <file>`）。
- 数据回滚：删除 `%APPDATA%\com.voicesmith.desktop\settings.json` 即回到默认行为。
- 无数据库 / 无迁移，无不可逆数据影响。
