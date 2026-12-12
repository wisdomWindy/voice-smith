# Verification：安装闪黑窗修复

## 1. 状态

| 项 | 值 |
|---|---|
| 结论 | pass |
| 验证方式 | 生成安装脚本审查 + 实际 NSIS 构建 |

## 2. 证据

| 检查 | 结果 |
|---|---|
| `nsExec.dll` 存在 | `C:\Users\yangjianlin\AppData\Local\tauri\NSIS\Plugins\x86-unicode\nsExec.dll` |
| hooks 内容 | `nsExec::ExecToLog` × 3，每次后接 `Pop $0` |
| `installer.nsi` 引入方式 | 第 32 行 `!include "...\windows\installer-hooks.nsh"`；第 677–678 行 `!ifmacrodef NSIS_HOOK_PREINSTALL` → `!insertmacro` |
| 构建 | `tauri build --bundles nsis`（临时关闭 updater 签名）成功，`VoiceSmith_2.0.0_x64-setup.exe` 294.6 MiB |
| 其余 `ExecWait` | 仅剩升级时运行旧版卸载器（GUI），以及 WebView2 安装器（GUI），都不创建控制台 |

## 3. 未测

- 人眼观察闪窗消失：无法自动化观测亚秒级窗口；以「NSIS 不再创建控制台」为等价证据，需用户安装一次确认。

## 4. Verdicts

| Verdict | 结果 |
|---|---|
| `engineering judgment` | pass（定位到具体 `ExecWait`，不是猜测） |
| `evidence coverage` | pass（插件存在 + 生成脚本 + 构建成功） |
| `doc-implementation parity` | pass |
