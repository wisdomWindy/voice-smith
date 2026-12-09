# Request：首次设置安装运行时报「无法清理旧运行时」

## 请求标识

- `request_id`: `runtime-install-lock`
- 类型：缺陷修复（bugfix）
- 交付单元：请求级（非拆分，`module_flow=null`）

## 来源

用户在 2026-12-09 使用 VoiceSmith 1.0.0（已发布版本）首次设置时截图报告，原文见 `artifacts/bugfix-source.md` 的 verbatim evidence index（B1）。截图中的错误文案：

> 无法清理旧运行时，可能仍被 VoiceSmith 占用；请重启应用后重试: 拒绝访问。 (os error 5)

## Bugfix 目标

让「首次设置 → 同意并一键安装」在存在残留/被占用的旧运行时目录时仍能完成运行时安装，或在确实无法自动恢复时给出可执行的精确定位信息，而不是在解压阶段直接失败并要求用户重启应用。

## 初始 done signal

- 构造「旧运行时目录中存在被占用文件」与「目录内文件带只读属性」两类现场，安装流程能自行恢复并完成（不再抛 `os error 5` 直接失败）。
- 无法自动恢复时，错误信息包含**具体被占用的路径**与处理建议，而不是只有 `拒绝访问。 (os error 5)`。
- 安装前停止引擎时，能确保其子进程一并退出（避免残留进程继续占用运行时目录）。
- 失败重试不会因为上一次留下的 staging 残留而混入旧文件。
- `cargo test` / `cargo check` / `pnpm build` 通过；不改变已发布版本的其他行为。

## 触发条件

用户在「首次设置」中点击「同意并一键安装」（或安装失败后点「重试」），且安装目录下已存在 `runtime` / `runtime-staging` 残留。

## 初始上下文来源

- 缺陷截图与用户报告（见 `artifacts/bugfix-source.md`）
- 本机失败现场：`D:\program\voice-smith\VoiceSmith`（详见 `artifacts/code-context.md`）
- `src-tauri/src/lib.rs` 的运行时安装链路
- 已发布 1.0.0 对应的安装包与运行时清单

## 人工交接点

- 本阶段已完成缺陷语义归一（observed / expected / 范围 / 非目标），无遗留歧义。
- 修复阶段不请求用户确认；若发现需要改变产品行为（例如引入单实例限制、改变安装入口文案），必须回到本阶段确认。

## 影响面

- `src-tauri/src/lib.rs`：`stop_engine`、`remove_runtime_dir`、`install_runtime_base`、`install_legacy_pack`、`install_runtime_deps`、`install_runtime_blocking`
- 不涉及前端视图（错误文案由 Rust 返回，前端已直接展示）

## 参与模块

| 模块 | 角色 |
|---|---|
| Rust 运行时安装（`lib.rs`） | 本次修复主体 |
| 引擎子进程生命周期（`EngineState` / `stop_engine`） | 本次修复（进程树停止） |
| 前端 SetupDialog | 不变，只展示错误文案 |
| 已发布运行时包 / 清单 | 不变 |
