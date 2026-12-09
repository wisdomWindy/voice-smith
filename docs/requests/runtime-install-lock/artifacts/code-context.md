# Code Context：运行时安装清理失败

## 工具状态

- code graph：未使用。影响闭包集中在 `src-tauri/src/lib.rs` 的运行时安装与引擎生命周期函数，直接阅读 + 调用点搜索足够；按 `workflow-efficiency.md` 记录该决定。

## 受影响符号与调用关系

| 符号 | 调用方 | 说明 |
|---|---|---|
| `stop_engine(&EngineState)` | `start_engine`、`restart_engine`、`RunEvent::Exit`、`install_runtime_blocking` | 只 `child.kill()` + `wait()`；Windows 下子进程树不受控 |
| `remove_runtime_dir(&Path)` | `install_runtime_base`、`install_legacy_pack` | `fs::remove_dir_all` 直接失败，错误无路径 |
| `install_runtime_base(seven, pack, runtime, staging)` | `install_runtime_blocking`（bundle 分支） | 先 `let _ = remove_dir_all(staging)` 再解压 → 残留混入 |
| `install_runtime_deps(seven, pack, runtime, kind)` | `install_runtime_blocking` ×2 | `let _ = remove_dir_all(target)` 忽略失败 |
| `install_legacy_pack(...)` | `install_runtime_blocking`（legacy 分支） | 同样调用 `remove_runtime_dir` |
| `install_runtime_blocking(app, state, url, sha256)` | `install_runtime`（async 命令） | 下载完成后 `stop_engine` → 安装；失败不清理 pack |
| `download_component(...)` | `install_runtime_blocking` | 每次从头下载（C5，不在本次范围） |

## 本机现场（2026-12-09）

- 安装目录 `D:\program\voice-smith\VoiceSmith`，`runtime\` 仅 Python base（77 文件，无 `sidecar/`、`deps/`、`.voicesmith-runtime`）
- `runtime-staging\` 残留 `python/`、`sidecar/`
- 根目录残留 `runtime-base.7z` / `runtime-core.7z` / `runtime-torch.7z`（合计约 3.9 GB）
- 2 个 `voice-smith.exe` 实例（14:50 启动）；无 single-instance 保护
- 复查时 `runtime\` 可重命名 → 失败当时的占用已释放（暂时性占用特征）

## 关键代码事实

- `fs::remove_dir_all` 的 `io::Error` 在 Windows 上只给 `拒绝访问。 (os error 5)`，**不含路径**，现有文案因此无法定位。
- 只读文件也会导致 `remove_dir_all` 返回 access denied（Windows 语义）→ 可通过清除 `FILE_ATTRIBUTE_READONLY` 自愈。
- 进程存活且映像映射在目录内时，目录**不可重命名**；此时只能报告为「被占用」。
- `std::process::Child::kill` 仅终止直接子进程。

## 变更后复查清单

1. `cargo test --lib` 覆盖新增的清理辅助函数（只读文件、正常目录、缺失目录、旁置路径）。
2. `cargo check` 无警告级问题。
3. 成功安装路径：`install_runtime_blocking` 正常分支行为不变（代码审查 + 单测覆盖辅助函数语义）。
4. `install_runtime` 命令的错误字符串仍是可直接展示的中文。
