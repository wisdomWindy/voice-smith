# Task Board：运行时安装清理失败

| ID | 任务 | 状态 | 说明 |
|---|---|---|---|
| T1 | 新增 `remove_dir_all_tracked` / `clear_readonly` / `remove_dir_resilient` + 5 个单测 | done | 代码 + 单测 |
| T2 | `stop_engine` 结束进程树（`taskkill /T /F`）+ `kill`/`wait` | done | 代码审查 |
| T3 | 替换 4 类清理调用点（runtime / staging ×2 / deps） | done | 起始严格清理，收尾 best-effort |
| T4 | 安装失败时清理已下载 pack | done | `install_result` 包装 |
| T5 | 验证：`cargo test --lib`、`cargo check`、`pnpm build`、链路复查 | done | 17 tests passed |
