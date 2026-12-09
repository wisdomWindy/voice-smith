# Plan：运行时安装清理失败

## 1. 交付单元

`runtime-install-lock`（请求级）；上游 `spec/spec.md`、`artifacts/bugfix-source.md`。

## 2. 任务总览

| ID | 任务 | 文件 | 依赖 |
|---|---|---|---|
| T1 | 新增 `remove_dir_all_tracked` + `remove_dir_resilient` + 单测（TDD） | `src-tauri/src/lib.rs` | 无 |
| T2 | `stop_engine` 结束进程树并等待退出 | `src-tauri/src/lib.rs` | 无 |
| T3 | 替换 4 处清理调用点 | `src-tauri/src/lib.rs` | T1 |
| T4 | 安装失败时清理已下载 pack | `src-tauri/src/lib.rs` | 无 |
| T5 | 验证与复查 | — | T1–T4 |

## 3. T1 — 清理辅助函数

- 目标：`remove_dir_all_tracked(path) -> Result<(), (PathBuf, io::Error)>`（递归、记录首个失败路径）、`clear_readonly(path)`、`remove_dir_resilient(path, label) -> Result<(), String>`。
- 实现顺序（TDD）：先写 4 个单测（不存在 / 正常嵌套 / 只读文件 / 独占打开文件），确认红；再实现；转绿。
- 约束：仅 `std::fs`；不新增依赖；不 panic；不使用 `unwrap`（测试除外）。
- 验收：`cargo test --lib runtime_cleanup` 全绿。

## 4. T2 — 进程树停止

- 目标：`stop_engine` 在 Windows 上先 `taskkill /PID <pid> /T /F`，再 `kill()` + `wait()`，最后最多轮询 5 秒确认退出。
- 约束：`taskkill` 用 `CREATE_NO_WINDOW`，输出丢弃；失败不影响后续兜底。
- 验收：`cargo check` 通过；`restart_engine` 调用点无需改动。

## 5. T3 — 调用点替换

- `remove_runtime_dir` → `remove_dir_resilient(runtime, "旧运行时")`
- `install_runtime_base` staging → `remove_dir_resilient(staging, "运行时解压临时目录")?`
- `install_runtime_deps` target → `remove_dir_resilient(target, &format!("{kind} 依赖目录"))?`
- `install_legacy_pack` staging → 同上
- 验收：4 处替换后成功路径行为不变（代码审查 + 编译）。

## 6. T4 — 失败清理 pack

- 把 `install_runtime_blocking` 下载后的安装段包成闭包结果；`Err` 时删除 `packs` 中仍存在的文件并返回原错误。
- 约束：删除失败忽略；成功路径保持现有删除逻辑。

## 7. T5 — 验证

- `cargo test --lib`（新增用例 + 既有 6 个 tray 用例）
- `cargo check`
- `pnpm build`
- 代码链路复查：`grep` 确认没有遗留 `let _ = fs::remove_dir_all`
- 实机：本机 `runtime/` 当前无锁，可跑一次失败路径的单测；完整安装不复跑（需 3.9 GB 重下载）

## 8. 风险与回退

- 风险：`taskkill` 时机导致 `child.wait()` 报错 → 已兜底忽略。
- 回退：改动集中于 `lib.rs` 的 6 个函数，可单独 revert。
