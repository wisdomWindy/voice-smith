# Source Snapshot：更新时自动停止应用与引擎

## 1. Verbatim Source Evidence Index

| ID | 来源 | 原文 / 事实 |
|---|---|---|
| S1 | 用户（2026-12-09） | 「软件更新的时候就不能让软件自动停止正在运行的软件吗」 |
| S2 | 用户截图（2026-12-09，安装 1.0.1 时） | 安装器弹窗：**「Error opening file for writing: D:\program\voice-smith\VoiceSmith\voice-smith.exe」**（应用仍在运行，exe 被锁） |
| C1 | `src/lib/updater.ts:83-92` | `downloadAndInstall(...)` 后接 `relaunch()`；安装行为由 Tauri updater 插件接管 |
| C2 | `tauri-plugin-updater 2.14.1` 源码 | Windows 上安装器启动前应用退出，并提供 `UpdaterBuilder::on_before_exit(Fn())` 钩子 |
| C3 | `src-tauri/windows/installer-hooks.nsh` | `NSIS_HOOK_PREINSTALL` 仅 `RMDir /r "$INSTDIR\runtime"` 与 `RMDir /r "$INSTDIR\upstream"`，失败静默 |
| C4 | 本机实测（2026-12-09） | 强制结束应用后 `sidecar/app.py` 子进程残留；`Child::kill()` 只杀直接子进程 |
| C5 | `src-tauri/src/lib.rs::stop_engine` | 已在 1.0.1 修复中改为 `taskkill /T /F` 结束进程树 |

## 2. Closed-World Scope Allowlist

| ID | 内容 | 标签 |
|---|---|---|
| A1 | 更新安装前自动停止引擎（含子进程树） | `source-backed`（S1） |
| A2 | 安装器 PREINSTALL 清理失败时把旧 `runtime` 改名旁置 | `source-derived`（S1 的“自动停”目标 + C3 静默失败事实） |
| A3 | 安装器清理 `runtime-staging` 与 `runtime-*.7z` | `source-derived`（避免更新后残留旧下载包，与 A2 同类清理闭包） |
| A4 | 更新后自动重启（沿用插件默认 `restart_after_install=true`） | `source-backed`（既有行为，不新增） |
| A5 | 安装器在复制文件前关闭正在运行的应用与引擎（手动双击安装包同样生效） | `source-backed`（S2） |
| A6 | 应用启动时记录引擎 pid，安装器按 pid 结束引擎进程树（不误杀其他 Python） | `code-fact-backed`（A5 的实现约束） |

## 3. 非目标

单实例、手动安装确认流程、更新检查/下载协议、UI 文案改版。

## 4. 可观察验收

- AC1：应用内更新时，退出前引擎进程（含 python 子进程）已不存在。
- AC2：安装器 PREINSTALL 后 `$INSTDIR\runtime` 不再保留旧内容（被删除或被改名旁置）。
- AC3：安装器清理 `runtime-staging` 与 `runtime-*.7z`。
- AC4：`cargo check` / `cargo test` / `pnpm build` 通过；不影响手动安装路径。
