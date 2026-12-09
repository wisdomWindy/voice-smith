# Plan：更新时自动停止应用与引擎

## 任务

| ID | 任务 | 文件 | 状态 |
|---|---|---|---|
| T1 | `run()` 增加共享 `Arc<Mutex<Option<AppHandle>>>`，`setup` 写入 | `src-tauri/src/lib.rs` | pending |
| T2 | updater 插件改用 `Builder::new().on_before_exit(...)` 停止引擎 | `src-tauri/src/lib.rs` | pending |
| T3 | PREINSTALL 加固（旁置兜底 + 清理 staging / 下载包） | `src-tauri/windows/installer-hooks.nsh` | pending |
| T4 | `cargo check` / `cargo test` / `pnpm build` 验证 | — | pending |

## 约束

- 不改 `src/lib/updater.ts`。
- 不改变手动安装路径。
- `on_before_exit` 中不得 panic；锁失败静默跳过。
- 不改 `restart_after_install`（保持默认 true，更新后自动重启）。

## 验证

见 `spec/spec.md` §7。
