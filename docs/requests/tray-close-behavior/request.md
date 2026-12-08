# Request：VoiceSmith 关闭行为与托盘恢复

## 请求标识

- `request_id`: `tray-close-behavior`
- 类型：直接变更请求（direct change）
- 交付单元：请求级（非拆分）

## 来源

用户直接指令（2026-12-08）：

> 用户可以设置当前软件关闭的行为，默认最小化到任务栏，然后在任务栏双击图标显示软件窗口

上游补充来源：

- `PRD.md:490`「长任务可最小化到托盘；关闭窗口二次确认，不误杀。」（本次被确认决策 D4 取代）
- `PRD.md:528`「Tauri 壳：窗口、托盘、单实例、…」
- `PRD.md:532`「存储：… Rust 只存窗口/主题等轻量设置。」

确认决策记录见 `artifacts/prd-snapshot.md` 的「确认决策」章节（D1–D5）。

## 业务摘要

当前 Tauri 壳关闭窗口即退出，用户没有选择权；长任务运行中关闭窗口会连带停止引擎 sidecar。本次让用户可以在设置页选择关闭行为，默认隐藏到系统托盘并保持进程与引擎存活，双击托盘图标恢复主窗口。

## 目标陈述

1. 设置页提供「关闭行为」设置，两个取值：`最小化到托盘`（默认）、`直接退出`。
2. 点击主窗口关闭按钮（含 Alt+F4）时按该设置执行：隐藏窗口到系统托盘，或退出应用。
3. 系统托盘存在 VoiceSmith 图标，双击图标恢复并聚焦主窗口。
4. 该设置在应用重启后仍然生效。

## 初始完成信号（done signal）

- 默认值下点击关闭：主窗口从桌面与任务栏消失，进程与引擎继续运行，通知区出现 VoiceSmith 图标；双击该图标，主窗口重新出现且可交互。
- 把设置改为「直接退出」后点击关闭：应用进程退出，引擎 sidecar 随之停止（复用现有 `RunEvent::Exit` 处理）。
- 修改设置后重启应用，设置值保持；未写过设置的全新安装，默认值为「最小化到托盘」。
- 关闭时不再出现二次确认弹窗。

## 触发条件

用户点击主窗口标题栏关闭按钮，或使用 Alt+F4 / 系统关闭命令。

## 初始上下文来源

- `src-tauri/src/lib.rs`（`run()`，1313–1354 行；当前只有 `RunEvent::Exit` 停引擎，无托盘、无 `CloseRequested` 处理）
- `src-tauri/Cargo.toml`（`tauri = { version = "2", features = [] }`，未启用 `tray-icon`）
- `src-tauri/tauri.conf.json`（单窗口 `main`，无托盘配置）
- `src-tauri/capabilities/default.json`（只声明插件权限）
- `src/views/Settings.vue`（现有「引擎与更新」单个 card）
- `src/lib/engine.ts`（`isTauri()` 守卫 + 动态 `import('@tauri-apps/api/core')` 的 invoke 约定）
- `PRD.md` 第 11、12 章

## 人工交接点

- `intake`：已就 5 项产品决策（托盘语义 / 选项集合 / 托盘交互 / 关闭确认取舍 / 设置位置）完成确认，无遗留阻塞。
- `spec`、`plan`：框架自动审批，不请求用户确认。
- 若执行中发现需要新增托盘右键菜单、单击行为、气泡提示、开机自启等范围外能力，必须回到 `intake` 重新确认，不得就地补做。

## 影响面

- Tauri 壳：窗口生命周期（`CloseRequested`）、系统托盘、关闭行为设置的读取与持久化。
- 前端：设置页新增「窗口与关闭」分组与选择控件；新增前端调用封装。
- 构建配置：`Cargo.toml` 启用 `tray-icon` feature。
- 文档：`PRD.md:490` 需与新行为对齐（doc-implementation parity，授权来源为确认决策 D4）。

## 参与模块

| 模块 | 角色 | 归属 |
|---|---|---|
| Tauri 壳（`src-tauri`） | 关闭事件、托盘图标、设置持久化与默认值 | 本次实现 |
| Vue 设置页（`src/views/Settings.vue`） | 设置项呈现与写入 | 本次实现 |
| 前端调用封装（`src/lib`） | 调用壳命令、类型定义 | 本次实现 |
| Python sidecar / 引擎 | 不改动；仅在「直接退出」时按既有逻辑停止 | 复用 |

## 非目标

- 托盘右键菜单、单击托盘图标行为。
- 关闭到托盘时的气泡/提示文案。
- 开机自启、单实例限制、最小化按钮行为、系统托盘图标自定义。
- 主题、更新检查等其他设置项。
- 修改引擎启动/停止机制。

## 速度档位与路由信号

- `speed_profile`: `S2 scoped` —— 跨 Rust 壳与 Vue 前端，新增托盘资源、关闭事件处理与轻量设置持久化，涉及状态所有权；但功能边界清晰、无 PRD 拆分。
- `page_design_required = false`：仅在现有设置页新增一个分组与一项选择控件，沿用既有 `card` / `form` 结构与样式体系，不改版式与交互结构。
- `architecture_design_required = true`：设置值必须被 Rust 关闭事件同步读取，需要确定持久化位置、所有权、前端读写命令边界与默认值回落策略。

## 为什么跳过 requirement-analysis / requirement-splitting

本请求是用户给出的稳定直接变更指令，产品语义已在 `intake` 前关注确认门（D1–D5）内闭合，范围单一且不涉及 PRD 模块拆分，因此按 `workflow-efficiency.md` 快路径跳过 PRD-only 的 `requirement-analysis` 与 `requirement-splitting`，`module_flow` 保持 `null`。
