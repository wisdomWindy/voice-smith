# Plan：托盘右键菜单

| ID | 任务 | 文件 | 状态 |
|---|---|---|---|
| T1 | `create_tray` 构建菜单（两项、固定顺序、`show_menu_on_left_click(false)`） | `src-tauri/src/window.rs` | pending |
| T2 | 菜单事件：`tray-show` → `show_main_window`；`tray-quit` → `app.exit(0)` | 同上 | pending |
| T3 | 菜单构建失败降级为「无菜单托盘」并记录日志 | 同上 | pending |
| T4 | 验证：`cargo check` / `cargo test --lib` / `pnpm build` + 实机右键菜单 | — | pending |

## 约束

- 文案逐字：「显示主窗口」「退出」。
- 不改双击处理与 `Click` 忽略逻辑。
- 不新增前端代码。
