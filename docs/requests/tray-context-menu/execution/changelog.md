# Execution Changelog：托盘右键菜单

## 1. 变更文件

| 文件 | 变更 |
|---|---|
| `src-tauri/src/window.rs` | `create_tray` 增加菜单：`tray_menu()` 构建「显示主窗口」（id `tray-show`）与「退出」（id `tray-quit`）；`show_menu_on_left_click(false)`；`on_menu_event` 分发到 `show_main_window` / `app.exit(0)`；菜单构建失败仅记录日志、托盘照常创建 |

## 2. Introduced-Content Provenance Ledger

| 内容 | 类型 | 授权 | 结论 |
|---|---|---|---|
| 菜单项文案「显示主窗口」 | 用户可见文案 | S2（截图文案逐字） | authorized |
| 菜单项文案「退出」 | 用户可见文案 | S2 | authorized |
| 右键弹出菜单 | 交互 | S1/S2 | authorized |
| 左键不弹菜单、双击仍恢复 | 交互（保持既有） | S3（`tray-close-behavior` 既有行为） | authorized |

无其它产品内容变更。

## 3. 实现决策

- 菜单用 `MenuBuilder` + `MenuItemBuilder`，id 为字符串常量 `tray-show` / `tray-quit`。
- `show_menu_on_left_click(false)`：保持“只有双击恢复、左键不弹菜单”的既有手感（已实测）。
- 「退出」复用 `app.exit(0)` → `RunEvent::Exit` → `stop_engine`，不新增停引擎路径。
- 菜单构建失败降级：托盘仍创建，仅失去右键菜单（不阻塞应用启动）。

## 4. 验证

实机（debug 构建 + Win32 消息 + 真实鼠标点击）：

- 右键托盘：`#32768` 菜单窗口出现（pid 为应用自身），截图文本为「显示主窗口」「退出」。
- 点「显示主窗口」：主窗口 `IsWindowVisible=True`，前台窗口 = 主窗口句柄。
- 点「退出」：进程退出，无残留 `sidecar\app.py`。
- 左键单击：无菜单窗口出现。
- 双击：主窗口恢复（回归通过）。

## 5. 限制

- 菜单为原生 Win32 弹出菜单，UIA 不暴露其子项；因此用“打印菜单窗口截图 + 真实鼠标点击坐标”验证，未做 UIA 断言。
