# Request：更新时自动停止应用与引擎

## 请求标识

- `request_id`: `update-auto-stop`
- 类型：直接变更（更新生命周期）
- 交付单元：请求级（非拆分）

## 来源

用户 2026-12-09：「软件更新的时候就不能让软件自动停止正在运行的软件吗」

## 目标

在应用内更新（Settings → 安装更新）时，由应用在安装器启动前自动停止引擎及其子进程，并让安装器能可靠清理旧的 `runtime` / `runtime-staging` / 下载残留；用户不需要手动退出应用或手动结束进程。

## 完成信号

- 点击「安装 x.y.z」后：引擎进程被停止（含子进程树），应用退出，安装器完成替换，更新后应用自动重启。
- 安装器 `PREINSTALL` 阶段即使 `runtime` 仍被短暂占用，也不会把旧运行时留在原地（改名旁置兜底）。
- 安装器同时清理 `runtime-staging` 与 `runtime-*.7z` 下载残留。
- 不需要用户手动结束 `voice-smith.exe` / `python.exe`。

## 非目标

- 不做单实例限制。
- 不改变手动双击安装包时的“应用正在运行”确认行为（保留系统/安装器提示）。
- 不改变更新检查与下载逻辑、不改 `latest.json` 协议。

## 影响面

- `src-tauri/src/lib.rs`：updater 插件构建（`on_before_exit`）+ 共享 `AppHandle` 槽位。
- `src-tauri/windows/installer-hooks.nsh`：`NSIS_HOOK_PREINSTALL` 加固。
- 前端 `src/lib/updater.ts` 不变。
