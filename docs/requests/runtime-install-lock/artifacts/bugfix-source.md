# Bugfix Source：首次设置安装运行时报「无法清理旧运行时」

## 1. Verbatim Defect Evidence Index

| ID | 来源 | 原文 / 事实 |
|---|---|---|
| B1 | 用户截图（2026-12-09，VoiceSmith 1.0.0 首次设置） | 错误条：**「无法清理旧运行时，可能仍被 VoiceSmith 占用；请重启应用后重试: 拒绝访问。 (os error 5)」** |
| B2 | 同截图 | 阶段显示 **「解压 Python 运行时」**，进度 **38%**；该行右侧显示 **「失败」** |
| B3 | 同截图 | 「离线资产包（模型与工具）约 5.5 GB」状态为 **「待安装」**；底部按钮为 **「重试」** |
| B4 | 同截图 | 说明行：「本次需下载 约 8.9 GB；安装后约占用 9 GB，建议预留 15 GB 以上磁盘空间。」 |
| B5 | 用户指令（2026-12-09） | 「处理这个问题」 |

## 2. Observed Behavior

- 在「首次设置」弹窗点安装（或失败后点「重试」）后，流程在解压运行时阶段失败。
- 失败原因固定为「无法清理旧运行时」+ `拒绝访问。 (os error 5)`。
- 用户被要求「请重启应用后重试」；没有说明是哪个目录/文件被占用，也没有自动恢复路径。
- 失败后安装目录留下大量中间产物（见 §5）。

## 3. Expected Behavior

- 运行时安装应能在存在上次失败残留、或旧运行时目录内有文件被短暂占用时自行恢复：停止占用方（本应用引擎及其子进程）→ 重试清理 → 必要时把旧目录改名旁置 → 继续安装。
- 若确实无法清理（例如另一个 VoiceSmith 实例正在使用同一运行时），错误信息必须指出**具体路径**与可执行的处置建议，而不是只给 `os error 5`。
- 安装失败不应把上一次的 staging 残留混入新安装。

## 4. Reproduction Scope

- 触发入口：`/`（首启 SetupDialog）→「同意并一键安装」或「重试」。
- 前置条件：安装目录下存在 `runtime` 或 `runtime-staging` 残留，且其中文件被占用（本机现场见 §5）或带只读属性。
- 受影响模块：`src-tauri/src/lib.rs` 的运行时安装链路（`install_runtime_blocking` → `install_runtime_base` → `remove_runtime_dir`）。
- 平台：Windows（`os error 5` / `拒绝访问`）。

## 5. 本机失败现场（2026-12-09 采集）

安装目录：`D:\program\voice-smith\VoiceSmith`

| 观察 | 事实 |
|---|---|
| `runtime\` | 仅 Python base 的 77 个文件（`python.exe`、`python311.dll`、`Lib\` 等），**没有** `sidecar\`、`deps\`、`.voicesmith-runtime` |
| `runtime-staging\` | 残留 `python\` 与 `sidecar\`（时间戳 2026-12-08 18:50） |
| 安装根目录 | 残留 `runtime-base.7z`(15 MB)、`runtime-core.7z`(473 MB)、`runtime-torch.7z`(3.4 GB) |
| 进程 | 同时存在 2 个 `voice-smith.exe`（PID 7348/8684，均 14:50 启动） |
| 复查时目录状态 | `runtime\` 可被重命名 → 报错当时的占用已释放（说明是**暂时性占用**或已退出的进程） |
| 代码 | `Cargo.toml` 无 single-instance 插件（应用没有单实例保护） |

## 6. 代码事实（用于定位根因，不构成产品授权）

| ID | 位置 | 事实 |
|---|---|---|
| C1 | `lib.rs::remove_runtime_dir` | 直接 `fs::remove_dir_all(runtime)`；失败只包一层文案，**不带具体路径**，无重试、无旁置、无只读属性处理 |
| C2 | `lib.rs::stop_engine` | `child.kill()` + `child.wait()` 只作用于直接子进程；Windows 下 sidecar 派生的子进程不在其中 |
| C3 | `lib.rs::install_runtime_base` | `let _ = fs::remove_dir_all(staging);` 忽略失败，随后 `extract_7zr` 解压到同一目录 → 旧残留会与新包混合 |
| C4 | `lib.rs::install_runtime_blocking` | `stop_engine` 在下载完成后、安装前调用一次；失败时已下载的 pack 不清理 |
| C5 | `lib.rs::download_component` | 每次先 `remove_file(pack)` 再从头下载（重试会重新下载 3.9 GB 压缩包） |
| C6 | `lib.rs::install_runtime_deps` | `let _ = fs::remove_dir_all(&target);` 同样忽略失败 |

## 7. Closed-World Fix Scope Allowlist

| ID | 允许的修复内容 | 授权 |
|---|---|---|
| F1 | 清理旧运行时目录时增加重试与只读属性处理，能自愈暂时性占用 | B1（obs）→ expected |
| F2 | 仍无法删除时，把旧目录改名旁置后继续安装，并尽力异步清理 | 同上 |
| F3 | 停止引擎时同时结束其子进程并等待退出，确保占用方消失 | 根因修复（C2），属于实现约束 |
| F4 | 清理失败时报错包含具体被占用路径与处置建议 | B1 的「无定位信息」问题 |
| F5 | staging / deps 清理失败不再静默忽略（避免旧残留混入） | C3/C6 |
| F6 | 安装失败时清理本次下载的 pack（避免 3.4 GB 残留） | C4（磁盘副作用） |

## 8. Non-Goals（不做）

- 不引入单实例限制（属于新功能，PRD 有提但未实现；本次只记录建议）。
- 不改变安装入口、文案结构或「先下载 8.9 GB」的产品流程。
- 不实现下载断点续传 / pack 复用（C5，属独立优化）。
- 不调整运行时包内容、清单格式或 RUNTIME_REVISION。
- 不修改前端 `SetupDialog` 行为。

## 9. 回归敏感区

- 成功安装路径（正常首次安装必须不受影响）。
- 引擎停止语义（`stop_engine` 也被 `restart_engine` 和 `RunEvent::Exit` 使用）。
- `RUNTIME_REVISION` 校验与 `runtime_status` 判定。
- 安装失败时的错误文案（前端直接展示）。
