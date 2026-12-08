# Source Snapshot：关闭行为与托盘恢复

> 本文件直接变更请求的规范化来源快照。下游 `spec` / `plan` / `verify` / `review` 的可实现内容必须能追溯到这里的标签与索引。

## 1. Verbatim Source Evidence Index

| ID | 来源 | 原文（逐字） | 用途 |
|---|---|---|---|
| SRC-1 | 用户直接指令（2026-12-08） | 「用户可以设置当前软件关闭的行为，默认最小化到任务栏，然后在任务栏双击图标显示软件窗口」 | 主授权来源 |
| SRC-2 | `PRD.md:490`（11.2 交互原则） | 「长任务可最小化到托盘；关闭窗口二次确认，不误杀。」 | 既有约定，本次由 D4 取代 |
| SRC-3 | `PRD.md:528`（12.1 分层） | 「Tauri 壳：窗口、托盘、单实例、原生文件对话框、更新检查（默认关闭）、sidecar 生命周期、崩溃重启。」 | 托盘归属 Tauri 壳 |
| SRC-4 | `PRD.md:532`（12.1 分层） | 「存储：Python 侧 SQLite（WAL）+ 本地文件；Rust 只存窗口/主题等轻量设置。」 | 关闭行为设置属 Rust 轻量设置 |
| SRC-5 | 代码事实 `src-tauri/Cargo.toml` | `tauri = { version = "2", features = [] }` | 未启用 `tray-icon`，需改依赖声明 |
| SRC-6 | 代码事实 `src-tauri/src/lib.rs:1348-1353` | `run(|app_handle, event| { if let tauri::RunEvent::Exit = event { … stop_engine(…) } })` | 退出时停引擎的既有归属点 |

## 2. Source Summary

用户在 VoiceSmith 桌面端设置页配置「关闭窗口」的行为。默认不退出，而是隐藏到系统托盘；用户双击托盘图标即可重新显示主窗口。当前应用关闭即退出（无托盘、无 `CloseRequested` 处理），因此这是一个新增的窗口生命周期能力加一个前端设置项。

## 3. Key Business Goals

- 关闭动作从「只能退出」变成「用户可选：隐藏到托盘（默认）／ 直接退出」。
- 默认路径保住长任务：关闭只隐藏窗口，进程与引擎 sidecar 继续运行。
- 提供明确的恢复手势：双击托盘图标显示主窗口。

## 4. 确认决策（confirmed-decision）

| ID | 问题 | 决策 | 授权来源 |
|---|---|---|---|
| D1 | 「最小化到任务栏」的语义 | **系统托盘**（Windows 右下角通知区图标）；关闭时隐藏窗口，只留托盘图标 | 用户在本次会话选择 |
| D2 | 关闭行为的可选项集合 | **两个**：`最小化到托盘`（默认）／ `直接退出`；不加「每次询问」 | 用户在本次会话选择 |
| D3 | 托盘图标交互 | **仅双击显示窗口**；不加右键菜单，不加单击行为 | 用户在本次会话选择 |
| D4 | 与 `PRD.md:490`「关闭窗口二次确认」的关系 | 新行为**取代**二次确认：关闭时直接按设置执行，不弹确认 | 用户在本次会话选择 |
| D5 | 设置项位置 | 设置页**新增「窗口与关闭」分组** | 用户在本次会话选择 |

## 5. Closed-World 产品范围允许清单

只有以下条目被授权实现；未列出的一律视为 `missing-source` 或 `out-of-scope`。

| ID | 条目 | 标签 | 授权 |
|---|---|---|---|
| A1 | 设置页新增「窗口与关闭」分组，内含一项「关闭窗口时」设置 | `confirmed-decision` | D5 |
| A2 | 该设置有且仅有两个取值：`最小化到托盘`、`直接退出` | `confirmed-decision` | D2 |
| A3 | 首次安装/未设置时默认取值为 `最小化到托盘` | `source-backed` | SRC-1「默认最小化到任务栏」 |
| A4 | 用户点击关闭按钮 / Alt+F4 时，按当前设置执行，不弹二次确认 | `confirmed-decision` | D4；SRC-2 |
| A5 | `最小化到托盘` 分支：隐藏主窗口（从桌面与任务栏消失），进程与引擎 sidecar 继续运行 | `confirmed-decision` | D1 |
| A6 | 系统托盘存在 VoiceSmith 图标 | `confirmed-decision` | D1；SRC-3 |
| A7 | 双击托盘图标 → 主窗口显示并聚焦、可交互 | `source-backed` | SRC-1「双击图标显示软件窗口」 |
| A8 | `直接退出` 分支：应用退出，引擎 sidecar 停止 | `source-backed` + `code-fact-backed` | SRC-6 既有 Exit 处理 |
| A9 | 设置值持久化，应用重启后仍生效 | `source-backed` | SRC-1「用户可以设置」；SRC-4 Rust 轻量设置 |
| A10 | `PRD.md:490` 与新行为对齐（移除「关闭窗口二次确认」表述） | `confirmed-decision` | D4（doc-implementation parity） |

## 6. Explicit Behavior Constraints

### 6.1 设置控件

| 字段 | 约束 | 标签 |
|---|---|---|
| 分组标题 | 「窗口与关闭」 | `confirmed-decision`（D5） |
| 设置项名称 | 「关闭窗口时」 | `source-derived`（D5 + SRC-1 语义，仅命名，不新增语义） |
| 控件形态 | 两个互斥取值的单选式选择（radio / 分段选择）；不得为自由输入 | `source-derived`（D2 只有两个取值） |
| 取值文案 | `最小化到托盘`、`直接退出` | `source-derived`（D2） |
| 默认值 | `最小化到托盘` | `source-backed`（SRC-1） |
| 生效时机 | 修改即生效并持久化，无需「保存」按钮、无需重启 | `source-derived`（SRC-1 无保存步骤；关闭动作需读到最新值） |
| 失败反馈 | 写入失败时必须给出可见错误提示，且不静默回退 | `code-fact-backed`（前端写入需经 IPC，错误必须可见） |

### 6.2 关闭事件

| 条件 | 行为 | 标签 |
|---|---|---|
| 设置为 `最小化到托盘` 且触发关闭 | 阻止默认销毁，隐藏主窗口；进程、托盘、引擎保持 | `confirmed-decision`（D1/D4） |
| 设置为 `直接退出` 且触发关闭 | 允许退出，走既有 `RunEvent::Exit` → `stop_engine` | `source-backed`（A8） |
| 关闭事件发生时 | 不弹二次确认 | `confirmed-decision`（D4） |
| 设置文件缺失/损坏/非法值 | 回落到 `最小化到托盘`，不得因读设置失败而无法关闭 | `source-derived`（A3 默认值 + 设置可写前提） |

### 6.3 托盘

| 条件 | 行为 | 标签 |
|---|---|---|
| 应用运行期间 | 通知区存在一个 VoiceSmith 图标 | `confirmed-decision`（D1/A6） |
| 双击图标 | 显示主窗口（若被最小化则还原）并聚焦 | `source-backed`（A7） |
| 窗口可见时 | 托盘图标仍在（不隐藏、不销毁） | `source-derived`：图标必须存在于窗口隐藏时才能被双击恢复；常驻是同一实现的最小形态，不产生新的产品语义 |
| 右键 / 单击图标 | **不实现任何行为** | `confirmed-decision`（D3） |

## 7. Workflow / State Rules

```text
启动
  └─ 载入关闭行为设置（缺失/非法 → 最小化到托盘）
      └─ 创建托盘图标（常驻）
          └─ 用户关闭窗口
              ├─ 最小化到托盘 → 隐藏主窗口 → 进程/引擎存活 → 双击托盘 → 显示并聚焦
              └─ 直接退出       → 退出应用 → RunEvent::Exit → stop_engine
```

- 状态所有权：关闭行为是**单一值**，必须只有一处权威来源，且关闭事件能同步读到它（`architecture-design` 决定具体归属与持久化位置）。
- 不存在 loading 态、空态、禁用态：设置为本地即时生效。
- 不存在成功提示：切换即时生效，无需 toast（`missing-source`，不实现）。

## 8. 相关模块与页面

| 位置 | 现状 | 本次涉及 |
|---|---|---|
| `src-tauri/src/lib.rs` | `run()` 无窗口事件、无托盘 | 是 |
| `src-tauri/Cargo.toml` | `tauri` features 为空 | 是（`tray-icon`） |
| `src-tauri/capabilities/default.json` | 仅插件权限 | 预计否（应用自定义命令不受 capability 约束，spec 需确认） |
| `src/views/Settings.vue` | 单个「引擎与更新」card | 是（新增分组） |
| `src/lib/*.ts` | 已有 `isTauri()` + 动态 invoke 约定 | 是（新增封装） |
| `src/App.vue` / `src/stores` | 无窗口相关逻辑 | 否 |
| `PRD.md:490` | 旧约定 | 是（文档对齐） |

## 9. 开放问题 / Missing Source

| ID | 内容 | 处置 |
|---|---|---|
| Q1 | 关闭到托盘时是否显示气泡/提示文案 | `missing-source` → 不实现（out-of-scope） |
| Q2 | 托盘图标菜单是否有「退出」项 | 已确认不做（D3） |
| Q3 | 托盘图标在窗口可见期间是否隐藏 | 记录为 `source-derived`：常驻；不视为新增产品语义 |
| Q4 | 设置持久化的文件位置与格式 | 非产品语义，交由 `architecture-design` 决定（受 SRC-4 约束：Rust 侧轻量设置） |
| Q5 | 关闭行为设置是否同步影响「系统关机/注销」路径 | `missing-source` → 不实现，仅处理用户主动关闭窗口 |

## 10. Out-of-Scope（明确不做）

- 托盘右键菜单、单击行为、托盘菜单项。
- 关闭提示气泡、托盘 tooltip 文案定制。
- 开机自启、单实例、最小化按钮行为变更。
- 关闭确认弹窗的任何保留形态（D4 已取代）。
- 更新检查、主题、数据目录等其他设置。
- 引擎启动/停止协议改动。
- 多窗口、macOS/Linux 特有托盘差异适配（本次目标平台为 Windows，见 `PRD.md` 打包目标；非 Windows 行为不作为验收项）。
