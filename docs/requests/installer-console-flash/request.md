# Bugfix：安装时闪黑窗口

## 现象

用户报告：安装 VoiceSmith 时总会弹出一个黑色控制台窗口，随即瞬间消失。

## 根因

`apps/desktop/src-tauri/windows/installer-hooks.nsh` 的 `NSIS_HOOK_PREINSTALL` 用 `ExecWait` 调用 `$SYSDIR\taskkill.exe`：

- `/F /IM voice-smith.exe`
- `/F /IM voicesmith-engine.exe`
- 按 `data\engine.pid` 的 `/F /T /PID`

NSIS 的 `ExecWait` 不隐藏控制台，每次调用都会创建一个 `conhost` 窗口并立刻关闭，形成闪窗。安装/升级时这两三个调用必然执行，所以“总是”出现。

## 修复

改用 NSIS 自带的 `nsExec::ExecToLog`（隐藏窗口并把输出写进安装日志），每次调用后 `Pop $0` 取返回码：

```nsis
nsExec::ExecToLog '"$SYSDIR\taskkill.exe" /F /IM voice-smith.exe'
Pop $0
```

Tauri 自带的 NSIS 目录里确认存在 `Plugins\x86-unicode\nsExec.dll`，构建通过说明插件解析成功。

## 验收

- `makensis` 构建成功（`VoiceSmith_2.0.0_x64-setup.exe`，294.6 MiB）。
- 生成的 `installer.nsi` 通过 `!include` 引入 hooks 并 `!insertmacro NSIS_HOOK_PREINSTALL`，hooks 内容为 `nsExec::ExecToLog`。
- 安装器不再创建控制台窗口（taskkill 输出进入安装日志）。

## 非目标

- 不改安装流程、清理逻辑、快捷方式逻辑。
- 不改应用内运行时安装路径（那里所有 `Command::new` 都已带 `CREATE_NO_WINDOW`）。
