# 命令与实机证据：关闭行为与系统托盘

时间：2026-12-08（Asia/Shanghai）

> 早期在受限文件沙箱下收集的命令证据（`CARGO_TARGET_DIR` 指向临时目录、`vite --configLoader runner`）已被本轮完整权限下的实机验证取代；旧结论（单测红→绿、类型检查）仍然成立，命令等价。

## 1. Rust 单元测试（红 → 绿）

```powershell
cd src-tauri
cargo test --lib window::tests --offline
```

TDD 红（占位实现阶段，退出码 1）：

```text
running 5 tests
test window::tests::load_defaults_when_file_missing ... ok
test window::tests::parse_falls_back_on_corrupt_or_unknown ... ok
test window::tests::save_creates_missing_parent_directory ... FAILED
test window::tests::parse_reads_known_values ... FAILED
test window::tests::save_then_load_roundtrip ... FAILED

---- window::tests::save_creates_missing_parent_directory ----
assertion failed: path.exists()
---- window::tests::parse_reads_known_values ----
assertion `left == right` failed
  left: MinimizeToTray
 right: Quit
test result: FAILED. 2 passed; 3 failed
```

TDD 绿（最终代码，退出码 0）：

```text
running 6 tests
test window::tests::state_tracks_written_value ... ok
test window::tests::parse_reads_known_values ... ok
test window::tests::parse_falls_back_on_corrupt_or_unknown ... ok
test window::tests::load_defaults_when_file_missing ... ok
test window::tests::save_then_load_roundtrip ... ok
test window::tests::save_creates_missing_parent_directory ... ok
test result: ok. 6 passed; 0 failed
```

## 2. Rust 编译 / 构建

```text
cargo check --offline   -> Finished `dev` profile (退出码 0)
cargo build --offline   -> Finished `dev` profile, 产出 voice-smith.exe (退出码 0)
```

## 3. 前端类型检查与打包

```text
pnpm build  ->  vue-tsc --noEmit && vite build
              ✓ 85 modules transformed.
              ✓ built in 195ms            (退出码 0)
```

## 4. 实机运行验证（Windows 真实桌面）

脚本：`gui-check.ps1`（单实例守卫：启动前结束历史实例；`settings.json` 用无 BOM UTF-8 写入）。
驱动方式：Win32 `PostMessage` 发 `WM_CLOSE`；托盘双击用 `tray-icon` crate 的同一入口
`WM_USER_TRAYICON(6002) + WM_LBUTTONDBLCLK(0x0203)` → `TrayIconEvent::DoubleClick`。

### 4.1 默认设置：关闭 → 隐藏到托盘

```text
STARTED pid=28132
MAIN WINDOW READY after 0.5s
PROCESS: pid=28132 responding=True
MAIN WINDOW: 0x53142A visible=True title='VoiceSmith · GPT-SoVITS 桌面工坊'
TRAY WINDOW: missing                      <- 托盘约 2s 后由 setup 创建
SETTINGS FILE: False                      <- 首次启动不写 settings.json
── probe ──
TRAY WINDOW: 0x5F00C0 exists
POST WM_CLOSE -> 0x53142A (ok=True)
── after WM_CLOSE ──
PROCESS: pid=28132 responding=True        <- 进程存活
MAIN WINDOW: not found (hidden)            <- 窗口已隐藏
TRAY WINDOW: 0x5F00C0 exists
```

### 4.2 托盘双击：恢复窗口

```text
POST TrayIcon msg 6002/WM_LBUTTONDBLCLK -> 0x5F00C0 (ok=True)
── after simulated tray double click ──
PROCESS: pid=28132 responding=True
MAIN WINDOW: 0x53142A visible=True title='VoiceSmith · GPT-SoVITS 桌面工坊'
```

### 4.3 持久化 quit：重启后关闭即退出

```text
WROTE (no BOM): C:\Users\yangjianlin\AppData\Roaming\com.voicesmith.desktop\settings.json
STARTED pid=45524
SETTINGS FILE: True
POST WM_CLOSE -> 0x6713B0 (ok=True)
PROCESS EXITED after 1.5s
── after quit-branch close ──
PROCESS: not running
```

### 4.4 分支归因（临时诊断日志，已移除）

为排除"退出是窗口被销毁而非 `exit(0)`"的可能，执行期临时加入文件级日志（`%TEMP%\voicesmith-debug.log`），确认调用链后已全部移除（`git diff` 中无 `dbg_log` / `[debug]` 残留）：

```text
A: default setting
  restore behavior=MinimizeToTray
  window event close=true
  close requested behavior=MinimizeToTray
  hide ok                                  <- 走隐藏分支，进程存活

B: persisted quit
  restore behavior=Quit
  window event close=true
  close requested behavior=Quit
  quit branch: exit(0)
  RunEvent::ExitRequested
  RunEvent::Exit                          <- 走退出分支，进程结束
```

## 5. 验证过程中发现的测试侧问题（非产品缺陷）

| 现象 | 根因 | 处理 |
|---|---|---|
| 个别运行中「关闭即退出」，与隐藏分支不符 | 测试脚本用 `Get-Process -Name voice-smith \| Select-Object -First 1`，历史实例未清理时打到旧进程，`WM_CLOSE` 发给了旧实例 | 脚本改为 pid 文件定位 + 启动前结束历史实例；干净单实例下 A/B 两分支均稳定复现 |
| 写入的 `settings.json` 解析失败 | Windows PowerShell `Set-Content -Encoding utf8` 写入 UTF-8 **BOM**，`serde_json` 在 BOM 处报 `expected value at line 1 column 1`，按设计回落默认值 | 脚本改为 `UTF8Encoding($false)` 无 BOM 写入；产品侧行为正确（容错回落），是否容忍 BOM 记为后续项 |
| 强制结束应用后残留 `sidecar\app.py` 进程 | `Stop-Process -Force` 不触发 `RunEvent::Exit`，属测试手法副作用 | 每轮清理孤儿进程；正常关闭路径会 `stop_engine` |

## 6. 变更范围

```text
git status --porcelain
 M PRD.md
 M src-tauri/Cargo.toml
 M src-tauri/src/lib.rs
 M src/views/Settings.vue
?? docs/requests/tray-close-behavior/
?? src-tauri/src/window.rs
?? src/lib/settings.ts

git diff --stat
 PRD.md                 |  2 +-
 src-tauri/Cargo.toml   |  2 +-
 src-tauri/src/lib.rs   | 10 +++++-
 src/views/Settings.vue | 91 +++++++++++++++++++++++++++++++++++++++++++++++---
 4 files changed, 98 insertions(+), 7 deletions(-)
```

## 7. 未执行项
| 项 | 原因 | 替代证据 |
|---|---|---|
| 在真实 UI 内点击 radio 触发 `set_close_behavior` | 应用首启被「首次设置」模态框阻挡（需安装 8.9 GB 运行时）；WebView2 不支持 `--remote-debugging-port`，无法注入脚本 | `Settings.vue` 保存逻辑代码审查、Rust `save_close_behavior` 单测、`vue-tsc`、渲染截图 |
| 写入失败的用户可见错误（实机） | 需构造只读目录，且同样受首启模态框阻挡 | 单测覆盖 `Err` 分支 + 代码审查 `.banner` |
| macOS / Linux 托盘 | `TrayIconEvent::DoubleClick` 为 Windows only | 不适用 |

## 8. 真实 UI 点选（UIA 驱动，已补验 §7 第一行）

应用以 `Start-Process -WindowStyle Hidden` 启动（避免 debug 包的控制台窗口），Vite 提供 `localhost:1420`，用 UI Automation 直接驱动真实 WebView：

```text
--- 选择『直接退出』 ---
settings.json => {
  "close_behavior": "quit"
}
--- 选择『最小化到托盘』 ---
settings.json => {
  "close_behavior": "minimizeToTray"
}
--- 选中态 ---
  最小化到托盘 窗口隐藏到系统托盘，双击托盘图标可重新打开，任务继续运行。 selected=True
  直接退出 关闭窗口即退出应用。 selected=False
```

结论：`v-model → @change → set_close_behavior → save_close_behavior → settings.json` 在真实应用内完整成立；§7 第一行的「未执行」已被本段取代。

为进入设置页临时放开过 `SetupDialog.vue` 的 `canDefer`（一行），验后已还原，`git status` 无该文件改动。

## 9. 关于运行时的独立黑窗口

- 现象：后台启动时会弹出一个 Windows Terminal 窗口，标题是 `C:\Users\yangjianlin\AppData\...\voice-smith.exe`。
- 原因：debug 包是控制台子系统程序（`main.rs` 的 `windows_subsystem = "windows"` 只在 release 生效），`Start-Process` 从无控制台的宿主启动时会为它新建控制台。
- 影响：仅开发期启动方式；release 安装包不出现该窗口。
- 规避：本地联调改用 `Start-Process -WindowStyle Hidden`，已验证无可见控制台窗口且功能正常。
