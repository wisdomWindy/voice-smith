# Spec：VoiceSmith 关闭行为与托盘恢复

## 1. 交付单元标识

- `request_id`: `tray-close-behavior`
- 交付单元：请求级（非拆分，`module_flow=null`）
- 上游：`request.md`、`artifacts/prd-snapshot.md`（确认决策 D1–D5）
- 阶段路由：`page_design_required=false`；`architecture_design_required=true`（见 §17）

## 2. 背景与目标

VoiceSmith 是 Tauri 2 + Vue 3 桌面应用。当前 `src-tauri/src/lib.rs` 的 `run()` 只处理 `RunEvent::Exit`（停引擎），没有任何窗口关闭拦截，也没有系统托盘，因此用户点关闭按钮即退出应用，长任务（预处理/训练/推理）会被连带中断，用户没有选择权。

目标：把「关闭窗口」变成用户可配置的行为，默认隐藏到系统托盘并保活进程与引擎；托盘图标双击可恢复主窗口。设置值跨重启持久化。

## 3. In Scope

1. 设置页新增「窗口与关闭」分组，含「关闭窗口时」单选控件，两个取值：`最小化到托盘`（默认）、`直接退出`（A1、A2、A3）。
2. Tauri 壳拦截窗口关闭事件，按当前设置执行：隐藏到托盘，或退出应用（A4、A5、A8）。
3. 系统托盘图标 + 双击恢复主窗口（A6、A7）。
4. 关闭行为设置的持久化与默认值回落（A9）。
5. 关闭时不再弹二次确认（A4，取代 `PRD.md:490`）。
6. `PRD.md:490` 文案与新行为对齐（A10）。

## 4. Out of Scope

- 托盘右键菜单、单击托盘行为、托盘菜单项（D3）。
- 关闭到托盘的气泡/提示、自定义 tooltip 文案（Q1）。
- 开机自启、单实例、最小化按钮行为（`request.md` 非目标）。
- 主题/更新检查等其他设置项。
- 引擎启动/停止协议改动；`stop_engine` 逻辑保持不变。
- 多窗口、macOS/Linux 托盘差异适配（验收仅覆盖 Windows）。

## 5. 触发与启动条件

| 触发 | 条件 | 结果 |
|---|---|---|
| 用户点击主窗口关闭按钮 / Alt+F4 | 应用已运行，设置已载入 | 按设置隐藏或退出 |
| 用户双击托盘图标 | 托盘图标存在（应用运行期常驻） | 主窗口显示并聚焦 |
| 应用启动 | 读取 `settings.json` | 缺失/非法 → 默认「最小化到托盘」 |
| 用户在设置页切换取值 | 控件已载入当前值 | 立即生效并持久化 |

## 6. 需求拆分摘要

不适用：direct-change 请求，范围单一，未进入 `requirement-analysis` / `requirement-splitting`（理由见 `request.md` 末尾）。

## 7. Source Grounding and Traceability

标签定义遵循 `source-grounding.md`。产品可见/业务语义条目只允许 `source-backed` 或 `confirmed-decision` 授权。

| # | Spec 项 | 标签 | 授权来源 | 产品语义 | 下游义务 |
|---|---|---|---|---|---|
| G1 | 设置页新增「窗口与关闭」分组 | `confirmed-decision` | D5 | 是 | plan/execute 落地该分组 |
| G2 | 设置项「关闭窗口时」，两个取值 | `confirmed-decision` | D2 | 是 | 单选控件，仅两值 |
| G3 | 默认值 `最小化到托盘` | `source-backed` | SRC-1「默认最小化到任务栏」 | 是 | 壳层默认值 + UI 初始值一致 |
| G4 | 关闭时按设置执行，无二次确认 | `confirmed-decision` | D4（取代 SRC-2） | 是 | 删除任何关闭确认分支 |
| G5 | `最小化到托盘` = 隐藏窗口到系统托盘，进程与引擎存活 | `confirmed-decision` | D1 | 是 | `prevent_close` + `hide()` |
| G6 | 托盘图标存在，双击恢复窗口 | `source-backed` | SRC-1「双击图标显示软件窗口」 | 是 | 托盘创建 + DoubleClick 处理 |
| G7 | `直接退出` = 退出应用并停引擎 | `source-backed` | SRC-1（关闭行为可选）+ SRC-6 既有 Exit 处理 | 是 | `app.exit(0)` → `RunEvent::Exit` |
| G8 | 设置跨重启持久化 | `source-backed` | SRC-1「用户可以设置」；SRC-4 | 是 | 落盘 + 启动载入 |
| G9 | 托盘图标常驻（窗口可见时也在） | `source-derived` | A6 + A7：图标必须存在于窗口隐藏时才能被双击恢复；常驻是同一实现的最小形态，任何合理解释都落到同一份实现与验收 | 是（弱） | 托盘在 setup 创建后不销毁 |
| G10 | 设置文件缺失/损坏/未知取值 → 回落默认 | `source-derived` | G3 默认值 + 「设置必须可写」前提；两种处置（回落默认 / 报错阻塞启动）都会使默认链路一致，选择回落是为了不因设置文件影响启动 | 否（实现约束） | 容错读取 |
| G11 | 关闭行为由 Rust 持有唯一权威值 | `code-fact-backed` | 关闭事件在 Rust 事件循环中触发，必须同步读取；前端只是读写入口 | 否 | 单一所有权，不做双写 |
| G12 | 设置落盘位置 `app_config_dir/settings.json` | `code-fact-backed` | SRC-4「Rust 只存窗口/主题等轻量设置」；Tauri `path().app_config_dir()` 为配置归属 | 否 | 与 `app_data_dir`（引擎数据）分离 |
| G13 | 控件文案「最小化到托盘」「直接退出」与提示文案 | `source-derived` | D2 取值语义 + A5/A8 后果说明；文案直接复用决策用语，不引入新语义 | 是 | 逐字使用 §14 指定文案 |
| G14 | 分组说明「选择点击窗口关闭按钮时的行为。」 | `source-derived` | D5 分组 + G4 触发点；仅描述已确认行为 | 是 | 逐字使用 |
| G15 | 保存失败可见错误提示 | `code-fact-backed` | 写入需跨 IPC，失败必须可见（boundary UI state） | 是（反馈） | 错误态渲染 |
| G16 | `PRD.md:490` 对齐 | `confirmed-decision` | D4 + doc-implementation parity | 否 | 文档同步 |

Closed-world 产品内容允许清单（逐条对应 `prd-snapshot.md` A1–A10）：分组标题、设置项名、两个取值文案、两条选项提示、分组说明、错误提示、托盘 tooltip、双击行为、关闭两种分支、默认值、持久化。**清单外任何字段、控件、菜单、提示、开关一律禁止实现。**

## 8. Workflow Efficiency Profile

- `level`: `S2 scoped`（跨 Rust 壳与 Vue 前端、新增托盘与持久化、存在状态所有权决策）
- `artifact_density`: `full`（S2 要求完整工件）
- `context_budget`: `scoped` —— 只读取 `src-tauri/src/lib.rs` 相关段落、`Cargo.toml`、`Settings.vue`、`src/lib/engine.ts` 惯例、`styles.css` 相关类
- 需要升级档位的条件：若实现发现需要改动引擎生命周期、多窗口、或引入新的前端状态层（Pinia store），必须升级到 `S3 broad` 并回退补工件

## 9. Self-Healing Completion Bar

| 维度 | 完成条件 |
|---|---|
| 需求一致性 | A1–A10 全部可在代码/运行结果中定位；无清单外内容 |
| 业务逻辑 | 两分支行为、默认值回落、双分支与持久化组合无漏洞（关闭=隐藏时不退出、关闭=退出时不停留在后台） |
| 语法/类型 | `cargo check`、`cargo test`、`pnpm build`（`vue-tsc --noEmit` + vite build）全绿 |
| 运行时安全 | 设置文件缺失/损坏不 panic；`Mutex` 中毒/锁失败有显式处理；关闭事件不重复触发副作用 |
| 代码组织 | 导入/导出无残留；无 debug 代码；无死分支；`run()` 保持单一入口可读 |
| 可维护性 | 设置读写为纯函数 + 薄命令层；命名符合 `§18`；无魔法字符串散落 |
| 技术债阻塞项 | 不得以 TODO 形式遗留「托盘退出入口」等范围外缺口（范围外即不写） |
| 完成声明 | `self-healing loop compliance: pass`、`self-healing loop assessment: pass`、剩余阻塞 `none` |

## 10. User Intent Contract

- **Literal request**：用户可设置关闭行为；默认最小化到任务栏（托盘）；双击任务栏图标显示窗口。
- **Practical goal**：关闭窗口不再等于中断长任务；用户显式选择后才真正退出；有可靠的恢复手势。
- **Success criteria**：见 §31 验收标准 AC1–AC9。
- **Forbidden interpretations**：
  - 不得把「最小化到任务栏」实现成普通最小化（窗口仍在任务栏按钮区）——D1 已确认为系统托盘。
  - 不得用「关闭确认弹窗」代替可配置行为——D4 明确取代。
  - 不得把设置做成「仅本次会话生效」——G8 要求持久化。
  - 不得顺手加托盘右键菜单/单击行为——D3 明确不做。
  - 不得为了「体验完整」增加退出入口、开机自启、气泡提示。
- **Acceptable approaches**：Tauri 原生托盘 + `WindowEvent::CloseRequested`；Rust 侧持有设置值；前端通过命令读写。
- **Verification checks**：AC1–AC9 逐项证据；人工 GUI 验证托盘双击与关闭两分支。

## 11. User Flow

```mermaid
flowchart TD
  A[应用启动] --> B[读 app_config_dir/settings.json]
  B -->|缺失/非法| C[默认: 最小化到托盘]
  B -->|合法| D[使用文件值]
  C --> E[创建托盘图标（常驻）]
  D --> E
  E --> F[加载主窗口]
  F --> G{用户关闭窗口?}
  G -->|是| H{当前设置}
  H -->|最小化到托盘| I[prevent_close + hide]
  I --> J[进程与引擎继续运行]
  J --> K[双击托盘图标]
  K --> L[show + unminimize + focus]
  H -->|直接退出| M[app.exit 0]
  M --> N[RunEvent::Exit → stop_engine]
  F --> O[设置页切换取值]
  O --> P[写内存 + 落盘]
  P -->|成功| Q[新值生效]
  P -->|失败| R[回滚内存 + 显示错误]
```

## 12. 页面与模块设计

| 单元 | 位置 | 职责 |
|---|---|---|
| 设置值类型与默认值 | Rust `CloseBehavior` 枚举 | 唯一权威取值 + 序列化 |
| 设置持久化 | Rust 设置模块函数 | 读取（容错）/ 写入（可失败） |
| 关闭事件 | Rust `on_window_event` | 按设置隐藏或退出 |
| 托盘 | Rust `setup` + `on_tray_icon_event` | 常驻图标 + 双击恢复 |
| IPC 命令 | Rust `get_close_behavior` / `set_close_behavior` | 前端读写入口 |
| 前端 IPC 封装 | `src/lib/settings.ts` | `CloseBehavior` 类型 + 两个调用函数 |
| 设置 UI | `src/views/Settings.vue` 新增 card | 单选组、加载态、错误态 |

## 13. UI / UX Design Contract

- 用户旅程：设置页 → 看到「窗口与关闭」→ 读到当前值 → 切换 → 立即生效（无保存按钮、无 toast）。
- 信息架构：新 card 位于现有「引擎与更新」card **之后**（不打断现有内容顺序）。
- 视觉层级：card 标题 `h2`「窗口与关闭」+ 说明 `p.muted.small`；设置项沿用 `.field`（`<span>` 标签 + 控件 + `.field-hint`）。
- 交互信心：控件在初始载入完成前 `disabled`（避免用未加载的默认值覆盖真实值）；切换即写；写失败立即回滚显示并给出红条错误（`.banner`）。
- 反馈状态：loading（禁用+无 spinner，本地读取极快）、error（`.banner` 文本）、成功（无提示，值本身即反馈）。
- 文案准则：选项提示解释后果，不承诺未实现能力（不得写「可右键退出」）。
- 可访问性：单选组使用原生 `<input type="radio">` + `<label>`，`name` 相同保证互斥与键盘方向键切换；错误文本与控件同区域可见。
- 响应式：card 单列纵向布局，沿用 `.page` grid，无新增断点。
- UX 风险与已接受取舍：D3 决定不提供托盘菜单退出入口，用户若要退出必须先到设置页改为「直接退出」再关闭。这是用户已确认的取舍，记录在案，不在实现中擅自补退出入口。

## 14. Field Display Semantics and Interaction Visual-State Contracts

本请求无表格、无业务数据字段；下表覆盖新增的业务可见控件与文案。

| ID | 元素 | 来源与业务含义 | 展示合同 | 空/异常态 | 交互态 |
|---|---|---|---|---|---|
| U1 | 分组标题「窗口与关闭」 | D5；该分组只承载关闭行为一项设置 | `h2` 文本，固定文案 | 不适用 | 不适用 |
| U2 | 分组说明「选择点击窗口关闭按钮时的行为。」 | G14；说明设置作用点 | `p.muted.small` | 不适用 | 不适用 |
| U3 | 设置项标签「关闭窗口时」 | G2/G13；描述触发条件 | `.field > span` | 不适用 | 不适用 |
| U4 | 取值一文案「最小化到托盘」 | D2；隐藏而非退出 | 原生 radio + 文本 | 不可为空 | 选中态由原生 `accent-color` 表达；键盘方向键可切换 |
| U5 | 取值一提示「窗口隐藏到系统托盘，双击托盘图标可重新打开，任务继续运行。」 | G13 + A5/A7；解释后果与恢复方式 | `.field-hint` | 不适用 | 常显 |
| U6 | 取值二文案「直接退出」 | D2；退出应用 | 原生 radio + 文本 | 不可为空 | 同上 |
| U7 | 取值二提示「关闭窗口即退出应用。」 | G13 + A8 | `.field-hint` | 不适用 | 常显 |
| U8 | 保存失败提示「保存失败：{错误信息}」 | G15；写入失败必须可见 | `.banner`（红色错误条） | 无错误时不渲染 | 出现后保持到下次切换成功或刷新 |
| U9 | 托盘 tooltip「VoiceSmith」 | G9 + `tauri.conf.json.productName`；标识应用 | 系统托盘悬浮提示 | 不适用 | 不适用 |

强调规则：本设置无业务强调、无链接、无跳转、无 hover 专属样式需求；不得引入高亮/强调样式。

## 15. Function-Complete Behavior Breakdown

### 15.1 设置卡片（`Settings.vue`）

- 目的：让用户选择关闭行为，并读到当前生效值。
- 字段：`closeBehavior: CloseBehavior`（view state）；`isCloseBehaviorLoaded: boolean`；`closeBehaviorError: string`。
- 载入：`onMounted` 调用 `getCloseBehavior()`；成功写入 `closeBehavior` 并置 `isCloseBehaviorLoaded=true`；失败则保持默认值 + 显示错误 + 仍置 loaded（避免永久禁用，且壳层默认与 UI 默认一致）。
- 交互：`@change` → 取所选值 → 调 `setCloseBehavior(value)`；成功清空错误；失败回滚 `closeBehavior` 到写前值并设置错误文本。
- 禁用：`!isCloseBehaviorLoaded` 时两个 radio `disabled`。
- 无保存按钮、无二次确认、无 toast。

### 15.2 关闭事件（Rust）

- 触发：`tauri::WindowEvent::CloseRequested`。
- 取行为：`app.state::<CloseBehaviorState>()` 读取当前值（不读文件，避免 IO 阻塞事件循环）。
- 分支 `MinimizeToTray`：`api.prevent_close()` + `window.hide()`；`hide()` 返回 Err 时记录日志，不 panic，窗口保持可见（用户可重试关闭），不得把被 `prevent_close` 拦下却隐藏失败的窗口留在不可操作状态。
- 分支 `Quit`：`api.prevent_close()` + `app_handle.exit(0)`；由既有 `RunEvent::Exit` 调 `stop_engine`。
- 确认弹窗：不调用任何 dialog。

### 15.3 托盘

- 创建：`setup` 中 `TrayIconBuilder::new()`，`icon` 取 `app.default_window_icon()`；无图标资源时跳过创建并记录错误（不得 panic）。
- tooltip：`VoiceSmith`。
- 菜单：不设置。
- 事件：`on_tray_icon_event` 中仅处理 `TrayIconEvent::DoubleClick`；其余事件直接忽略（含 Click/Enter/Move）。
- 双击处理：取 `main` 窗口 → `show()` → `unminimize()` → `set_focus()`；每步失败记录日志，不 panic。

### 15.4 设置持久化（Rust）

- 路径：`app.path().app_config_dir()` 拼接 `settings.json`；目录不存在则创建。
- 文件结构：`{ "close_behavior": "minimizeToTray" | "quit" }`。
- 读取：文件缺失 → 默认值；读取 IO 错误 → 默认值 + 日志；JSON 解析失败 → 默认值 + 日志；未知取值 → 默认值 + 日志。
- 写入：序列化后 `fs::write`；失败返回 `Err(String)`。
- 默认值：`MinimizeToTray`。

### 15.5 IPC 命令

| 命令 | 参数 | 返回 | 语义 |
|---|---|---|---|
| `get_close_behavior` | 无 | `CloseBehavior` | 读内存中的当前值 |
| `set_close_behavior` | `behavior: CloseBehavior` | `Result<(), String>` | 先落盘，成功后更新内存；落盘失败返回 Err 且内存不变 |

## 15.5 Frontend Styling Constraints

- 仓库现状：**未使用 Tailwind**，所有 authored styling 由全局 `src/styles.css` 的语义类承载（`.card` / `.card-head` / `.field` / `.check` / `.field-hint` / `.banner` / `.muted` / `.small` / `.divider`）。本请求按仓库既有惯例实现（`code-fact-backed` 例外，记于 §19 局部惯例）。
- 复用既有类，**不新增全局样式类、不新增 CSS 文件、不写 `<style scoped>`、不写 inline `style`**。
- `class` 值保持模板内可直接审查，单行不超过约 100 字符；禁止用常量、map、computed 或 import 变量隐藏 class 字符串。
- 条件样式只允许 `v-if` 控制节点存在（错误条 `.banner`），禁止用拼接 class 表达基础样式。
- 若实现发现现有类无法覆盖（如分组间距），只能扩展 `styles.css` 中相邻类，且必须在 `plan` 中先记录该新增理由，不得静默新增。

## 16. Expert Frontend Engineering Constraints

- **状态所有权**：权威值在 Rust（`CloseBehaviorState`）。前端 `closeBehavior` 是副本，不回写 localStorage；不得出现第二权威源。
- **数据生命周期**：Rust 内存值 ← 启动时文件；前端 ← `get_close_behavior`；前端写入 → `set_close_behavior` → 文件。
- **异步正确性**：`onMounted` 载入与用户切换之间存在竞态——载入完成前控件 `disabled`，消除「用默认值覆盖真实值」的窗口；切换请求串行化（用户连续点击时以最后一次为准，禁止并发写导致乱序）。实现方式：保存中用 `savingCloseBehavior` 标记并在响应后写入最后一次选择的值，或对保存操作做串行队列（选其一，在 plan 明确）。
- **交互韧性**：radio 原生键盘可达；错误可见且可复现说明；失败后 UI 值必须等于真实生效值（回滚）。
- **性能**：单次 IPC，无轮询、无 watch 轮询；不引入 store。
- **演进安全**：`CloseBehavior` 为字符串联合类型，新增取值只需扩展枚举与 UI 选项；未知值回落默认。
- **可测试性**：Rust 侧设置解析/加载/保存为可单测函数；前端通过类型检查 + 人工验收。

## 17. Frontend Architecture Design Routing Inputs

- `architecture_design_required: true`
- **不得改动**：关闭两分支行为、默认值、控件取值集合与文案、无托盘菜单、无确认弹窗、持久化位置语义（Rust 轻量设置，与 `app_data_dir` 分离）。
- **必须由 architecture-design 决定**：
  1. Rust 代码归属：全部写入 `lib.rs`（仓库现状是单文件 1500 行）还是新建 `src-tauri/src/settings.rs`（+ 窗口/托盘部分）模块，以及模块公开面。
  2. 状态所有权与传递：`CloseBehaviorState` 的存储形态（`Mutex<CloseBehavior>` / `RwLock`）、命令签名与错误类型。
  3. 设置文件读写函数的边界：纯解析函数 vs 文件 IO 函数分离方式，容错策略的落点。
  4. 前端模块边界：`src/lib/settings.ts` 与 `Settings.vue` 的职责划分、保存串行化的归属（组件内 vs 模块内）。
  5. 依赖方向：Vue 组件 → `src/lib/settings.ts` → Tauri command，不允许反向依赖。
  6. 清理/迁移：是否需要清理由此产生的临时字段或旧行为残留（当前无旧实现）。
  7. 扩展缝：`CloseBehavior` 新增取值时的改动面。
- **回退条件**：若架构设计需要改变 §31 验收标准或任何 A1–A10 行为，必须回退 `spec`。
- **后续验证**：`frontend architecture quality compliance` 需检查单一权威值、无反向依赖、无重复语义逻辑。

## 18. Production Code Quality Constraints

- **type-first**：Rust `enum CloseBehavior { MinimizeToTray, Quit }` 带 `serde(rename_all="camelCase")` 与 `Copy/Clone/PartialEq/Debug`；TS `type CloseBehavior = 'minimizeToTray' | 'quit'`。禁止 `any`、禁止字符串散落（UI `value` 使用常量或类型字面量单点定义）。
- **fail-fast**：`set_close_behavior` 落盘失败必须 `Err(String)` 并回滚内存；禁止静默成功。读取路径容错但不静默吞掉错误——记录 `eprintln!`（仓库既有日志方式）。
- **strict null**：无 `null`/`undefined` 语义分歧；`get_close_behavior` 必有值。TS 侧不使用 `?.` 兜底掩盖未加载状态，改用显式 `isCloseBehaviorLoaded`。
- **maintainability first**：无 memoization/cache 需求；禁止为设置引入 Pinia store。
- **pure functions over classes**：解析（`parse_close_behavior(&str)`）、序列化、默认值回落为纯函数；文件 IO 与状态更新为薄封装；不引入 class/manager。
- **naming**：布尔 `isLoaded` / `isSaving`；事件处理 `handleCloseBehaviorChange`；读取 `getCloseBehavior`；写入 `setCloseBehavior`；Rust `load_settings` / `save_settings` / `parse_close_behavior`。
- **no magic variables**：设置文件名 `settings.json`、tooltip `VoiceSmith`、窗口标签 `main` 收敛为具名常量，定义在最窄 owner（Rust 设置模块 / 组件顶部常量）。
- **boundary UI states**：加载态（禁用）、错误态（`.banner` 文案），无空态与列表。
- **Mutex 中毒**：锁失败不得 panic；`lock()` 失败时回落默认值并记录日志（可包装为 `close_behavior_snapshot()` 辅助函数）。

## 19. Human Review Readiness Constraints

- **允许改动的文件**：`src-tauri/Cargo.toml`、`src-tauri/src/lib.rs`（或新增 Rust 模块）、`src/views/Settings.vue`、`src/lib/settings.ts`（新增）、`PRD.md`（仅 §11.2 对应条目）。
- **明确不改**：`src/App.vue`、`src/stores/*`、`src/router.ts`、引擎相关代码、`sidecar/*`、`tauri.conf.json`（若无必要）、`capabilities/default.json`（应用自定义命令无需 capability 条目；若 `cargo build` 报权限错误则在本文件补 `core:` 权限并记录原因）。
- **局部惯例**：Rust 保持 `lib.rs` 现有 `fn name(...) -> Result<_, String>` + `tauri::command` 风格；前端保持 `isTauri()` 守卫 + 动态 `import('@tauri-apps/api/core')`（见 `src/lib/engine.ts`）；设置页保持 `.card` / `.card-head` / `.field` 结构。
- **review-sensitive 风险**：`run()` 的 builder 链改动、事件回调中的状态读取阻塞、`app.exit` 与窗口事件的重入、持久化文件位置与引擎 `data` 目录的区分。
- **禁止**：无关格式化、重排 `lib.rs`、顺手重构引擎函数、debug print（保留既有 `eprintln!` 日志风格作为错误通道）、死代码、临时命名。
- **reviewer 证据**：`cargo check` / `cargo test` / `pnpm build` 输出、设置文件样例、人工验收步骤与截图/描述、未运行项原因（GUI 手工步骤）。

## 20. Functional-Programming Constraints

- 纯函数：`parse_close_behavior(&str) -> CloseBehavior`（未知 → 默认）、`CloseBehavior::as_str()`、`close_behavior_or_default(Option<&str>)`。
- 不可变输入：前端 `getCloseBehavior()` 返回值视为不可变快照，直接赋给 ref；不对对象做原地修改。
- 副作用归属：文件读写只在 Rust 设置模块；IPC 只在 `src/lib/settings.ts`；DOM 状态只在 `Settings.vue`。
- 语义归一：`'minimizeToTray' | 'quit'` 的边界校验交给 Rust serde；前端不做字符串猜测或修复式兜底，非法值不回显，回退默认由壳层完成。
- 拒绝引入函数式工具库或额外抽象。

## 21. Architecture Reuse and Shared Ownership Constraints

- 已查等价逻辑：仓库内无既有设置持久化、无既有托盘、无既有窗口关闭处理；`EngineState` 是既有 `Mutex` 状态惯例，`CloseBehaviorState` 复用该形态。
- Anti-DRY 矩阵：业务语义唯一（关闭行为）、分层唯一（Rust 壳）、生产使用点 1 个读取点（关闭事件）+ 2 个命令；变化稳定；变因 1 个（取值）。结论：**keep separate**，不抽取跨模块共享抽象。
- 单点归属：`settings.json` 文件只由 Rust 读写；前端不得直接读文件或 localStorage 缓存该值。
- 依赖方向：`Settings.vue` → `lib/settings.ts` → Tauri command → Rust 状态/文件。无反向依赖。
- 行为等价验证：无迁移 caller，无需等价性验证。
- JSDoc：`lib/settings.ts` 两个导出函数写 `@see` 指向对应 command 名称。

## 22. Locality and File-Extraction Constraints

| 候选 | owner | 生产调用方 | 决策 | 理由 |
|---|---|---|---|---|
| `src/lib/settings.ts` | 前端 IPC 封装层 | `Settings.vue`（1） | 独立文件 | 仓库既有边界惯例：所有 Tauri IPC 封装都在 `src/lib/*.ts`（`engine.ts`/`updater.ts`/`release.ts`），类型与命令映射需要独立可测/可复用边界；放组件内会破坏该惯例 |
| Rust `parse_close_behavior` 等 | 设置模块（架构设计定） | 2+（load / 单测） | 与设置模块同文件 | 纯函数与文件 IO 同属设置边界，同文件更可读 |
| Rust 托盘逻辑 | 关闭/窗口模块 | 1（setup） | 与设置模块同文件或 `lib.rs` 顶部函数 | 视 architecture-design 决定；不得新建「只有一个函数的 utils 文件」 |

## 23. Vue Component Extraction Constraints

- 候选：`CloseBehaviorSetting` 卡片组件 —— **keep inline**。
- 真实生产调用方：`1`。
- 非抽取理由：一次性设置卡、无独立交互生命周期，抽取会产生 props/emit 传参链且没有任何复用收益；`Settings.vue` 增加约 35 行，可读性可接受。
- 无 props/emits/slot 合同需求；状态 owner 保持 `Settings.vue`。

## 24. Design Constraints

- 单一职责：关闭事件处理只做「读设置 → 隐藏或退出」；托盘只做「双击 → 显示」。
- 可读性护栏：`run()` 中的 builder 链保持线性，回调内不超过两层 `match`/`if let`；复杂逻辑提取为具名函数。
- 禁止 speculative abstraction：不引入 trait、泛型设置框架、通用 `SettingsStore`。
- 显式状态转换：关闭行为枚举穷尽匹配，不允许 `_ =>` 吞掉分支。

## 25. Project Bootstrap and Scaffold Decision

不适用：不是新项目/应用/包/前端业务面创建请求，在既有 Tauri + Vue 工程内新增功能。

## 26. Change Axes and Pattern Decision

- **被改动的结构**：应用窗口关闭生命周期新增一个二值选择分支；新增一个系统托盘订阅；新增一处轻量设置持久化。
- **候选信号排查**：
  - 选择（selection by state）：**存在**——关闭分支按枚举二值选择。规模为 2 个稳定取值、单一调用点。
  - 适配（adapter）：不存在——IPC 参数与枚举直接对应，无需 mapper。
  - 创建（creation）：不存在。
  - 编排/流水线：不存在——单步。
  - 副作用协调：**弱存在**——退出需触发引擎停止，但由既有 `RunEvent::Exit` 承担，不新增协调层。
  - 状态依赖分支扩散：不存在——分支只在关闭事件一处。
  - 树处理/访问控制/缓存：不存在。
- **既有项目模式保持**：`tauri::command` + `Result<_, String>`；`Mutex` 状态；`isTauri()` + 动态 invoke。
- **决策**：`direct code`，depth **Level 1（局部轻量形态）**；pattern family `none`。
- **前端语法形态**：Rust `enum + match`、`fn`；TS `type` 联合 + `async function`；Vue 模板内联单选组。
- **被拒绝的候选**：Strategy / State 类抽象（仅 2 个稳定取值、1 个调用点，引入 trait/对象策略只会增加间接层）；Command 队列（切换是幂等单次写）。
- **仍适配的验证信号**：若未来取值 ≥ 3 且每个分支带后置动作（如「询问」+ 托盘菜单退出），再评估把分支抽成策略表；当前不预留。

## 27. Code Context and Impact Assumptions

- 代码图工具未使用：目标闭包明确（`lib.rs` 的 `run()`、`Settings.vue`、`src/lib`），直接读取与 `rg` 调用点检查足够，记录为不必要。
- 影响闭包：`run()` 的 builder 链（新增 `on_window_event`、`setup` 内托盘、`invoke_handler` 两个命令、`manage` 新状态）；`Cargo.toml` features；`Settings.vue` 模板 + script；新增 `lib/settings.ts`。
- 调用方影响：`Settings.vue` 无其他调用方；`lib/settings.ts` 仅被设置页使用；Rust 新命令仅被 `lib/settings.ts` 调用。
- 既有行为依赖：`RunEvent::Exit` → `stop_engine` 必须保持不变（G7 复用）。

## 28. API and Data Contracts

### 28.1 IPC 命令（应用自定义命令，非 HTTP）

| 项 | 内容 |
|---|---|
| contract source | 本次 spec（无后端契约，Rust 与 TS 同为本次作者） |
| 命令名 | `get_close_behavior` / `set_close_behavior` |
| 入参 | `set_close_behavior(behavior: "minimizeToTray" \| "quit")`；Tauri 参数名 `behavior` |
| 返回 | `get`: `"minimizeToTray" \| "quit"`；`set`: `void`，失败为 rejected promise + 字符串错误 |
| 错误语义 | 落盘失败 → Err 字符串；非法取值 → serde 反序列化错误（前端不产生非法值） |
| 使用方式 | 直接消费（无 adapter）；类型由 `src/lib/settings.ts` 定义 |
| 兼容 | 新增取值前必须先扩展 Rust 枚举与 TS 联合，保持两端同步 |

### 28.2 设置文件契约

- 路径：`{app_config_dir}/settings.json`
- Windows 实测：`app_config_dir` 与 `app_data_dir` 同解析为 `%APPDATA%\com.voicesmith.desktop`，因此该文件与引擎数据（`voice_smith.db`、`models/`、`outputs/` 等）位于同一目录根下；它是**独立文件**，不与引擎数据同名或互相覆盖，不属于同一份数据。
- Schema：
  ```json
  { "close_behavior": "minimizeToTray" }
  ```
- 字段：`close_behavior` 可选；缺失/未知/类型错误 → 默认 `minimizeToTray`。
- 写入：整体覆盖（单字段文件），UTF-8，无 BOM。
- 不迁移、不删除既有引擎数据；`settings.json` 被删除时回落默认行为。

## 29. Frontend / Server Responsibility Boundary

不适用：本次无服务端（sidecar HTTP API 不参与关闭行为与设置），全部为本地壳层职责。引擎仅作为被停止方，沿用既有逻辑。

## 30. Context and Dependency Sources

- `tsconfig.json`（`strict` 等编译选项）与 `src/lib/engine.ts` 的 invoke 惯例是前端实现前必须读取的闭包。
- `src-tauri/src/lib.rs` 的 `EngineState`（`Mutex` 用法）、`stop_engine`、`run()` 是 Rust 实现闭包。
- `src-tauri/Cargo.toml` 需启用 `tauri` 的 `tray-icon` feature（已确认 `Cargo.lock` 中 tauri 2.12.7 支持 `TrayIconEvent::DoubleClick`，Windows only）。
- `styles.css` 的 `.card` / `.field` / `.check` / `.field-hint` / `.banner` 为 UI 样式闭包，不新增全局样式类。

## 30.5 Edge Cases

| # | 场景 | 规定行为 |
|---|---|---|
| E1 | `settings.json` 不存在（首次安装） | 默认 `minimizeToTray`；不创建文件直到用户切换 |
| E2 | `settings.json` 非法 JSON / 截断 | 默认值 + 日志；启动与关闭均正常 |
| E3 | 文件中无 `close_behavior` 字段 | 默认值 |
| E4 | 文件中出现未知取值（如 `"ask"`） | 默认值 + 日志 |
| E5 | 落盘失败（磁盘满/权限/路径不可写） | 返回 Err，内存值不变，UI 回滚并显示「保存失败：…」 |
| E6 | 用户快速连续切换选项 | 最终生效值与最后一次选择一致（见 §16 异步正确性） |
| E7 | 关闭事件重复触发（双击关闭按钮） | 幂等：隐藏分支重复 `hide()` 无副作用；退出分支 `exit` 幂等 |
| E8 | 托盘图标创建失败 | 记录日志，不 panic；应用其余功能可用 |
| E9 | 托盘双击时主窗口已最小化 | `show()` + `unminimize()` + `set_focus()` 后可见可聚焦 |
| E10 | 浏览器内 `pnpm dev`（非 Tauri） | `get` 返回默认值；`set` 静默成功不落盘；控件不报错 |
| E11 | 加载设置 IPC 失败 | UI 保持默认值、控件仍可用（已置 loaded）、显示错误说明 |
| E12 | 引擎启动中/未就绪时退出 | 走既有 `stop_engine`，不新增分支 |
| E13 | 系统关机/注销 | 不在范围（Q5），依赖操作系统默认行为 |

## 31. Acceptance Criteria

| ID | 标准 | 证据 |
|---|---|---|
| AC1 | 设置页渲染「窗口与关闭」分组：标题、说明、`关闭窗口时` 单选组，两个选项文案逐字匹配 §14；首次安装默认选中「最小化到托盘」 | 代码审查 + 运行截图/描述 |
| AC2 | 选中「最小化到托盘」时点关闭：主窗口隐藏（桌面与任务栏均不可见），进程存活，通知区出现 VoiceSmith 图标；双击图标后主窗口显示并聚焦 | 人工 GUI 验收（Windows） |
| AC3 | 选中「直接退出」时点关闭：应用进程退出，引擎 sidecar 停止（`stop_engine` 路径执行，无残留进程） | 人工 GUI 验收 + 任务管理器/日志 |
| AC4 | 修改设置并重启应用后，设置值保持（`settings.json` 内容与 UI 一致） | 文件检查 + 重启验收 |
| AC5 | 关闭窗口全程无确认弹窗 | 人工验收 |
| AC6 | 删除/损坏 `settings.json` 后启动：应用正常启动，行为与 UI 均回落「最小化到托盘」 | 文件实验 + 单测 |
| AC7 | 写入失败（不可写目录）时不静默成功：UI 显示「保存失败：…」且选项回滚到真实生效值 | 单测（保存失败路径）+ 人工注入 |
| AC8 | 设置保存过程中连续切换，最终持久化值与最后选择一致 | 代码审查（串行/最后值语义）+ 人工快速切换 |
| AC9 | `cargo check` / `cargo test` / `pnpm build` 全部通过；`PRD.md:490` 与新行为一致 | 命令输出 + 文档 diff |

## 32. Human Review and Handoff

- 交付物：Rust 壳改动 + 前端设置项 + `lib/settings.ts` + PRD 对齐。
- 人工验收点：AC2/AC3/AC5 必须在真实 Windows 桌面运行 `pnpm tauri dev`（或安装包）手工执行，自动化无法替代托盘双击与窗口隐藏。
- 未覆盖声明：macOS/Linux 托盘差异不验证；DPI/多显示器托盘行为不验证。

## 33. Risks

| 风险 | 影响 | 缓解 |
|---|---|---|
| 托盘图标创建失败（无默认图标） | 默认链路无恢复入口，用户以为应用卡死 | `setup` 中失败记录日志并显式不 panic；`app.default_window_icon()` 来自 `bundle.icon`，已存在 |
| `app.exit(0)` 与窗口事件重入 | 双次退出或引擎未停 | 统一 `prevent_close` + `exit(0)`，`exit` 幂等；`RunEvent::Exit` 只停一次 |
| 隐藏后用户找不到退出入口 | 只能改设置再关闭（D3 已接受） | 选项提示明确说明；不擅自加菜单 |
| `settings.json` 写入失败 | 设置与真实行为不一致 | 先落盘后更新内存 + 失败回滚 + 可见错误 |
| 事件循环内读文件造成卡顿 | 关闭延迟 | 关闭事件只读内存值，不读文件 |
| `tray-icon` feature 缺失 | 编译失败 | `Cargo.toml` 显式启用，验证 `cargo check` |
| WebView 内开发模式（`pnpm dev` 无 Tauri） | 控件不可用 | `isTauri()` 守卫，非 Tauri 返回默认值并静默不写 |
