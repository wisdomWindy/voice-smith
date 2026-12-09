# Spec：托盘右键菜单

## 1. 交付单元

`tray-context-menu`；上游 `request.md`、`artifacts/prd-snapshot.md`。取代 `tray-close-behavior` 的 D3。

## 2. 行为合同

### C1 菜单构建

- 在 `create_tray` 中构建原生菜单，含两项（顺序固定）：
  - id `tray-show`，文案 **「显示主窗口」**
  - id `tray-quit`，文案 **「退出」**
- 菜单通过 `TrayIconBuilder::menu(&menu)` 挂到托盘。
- `show_menu_on_left_click(false)`：左键单击不弹菜单，保持现有双击恢复。

### C2 菜单事件

| 菜单项 | 行为 |
|---|---|
| `tray-show` | `show_main_window(app)`：`show()` + `unminimize()` + `set_focus()`（与双击一致） |
| `tray-quit` | `app.exit(0)` → `RunEvent::Exit` → `stop_engine`（复用既有退出路径） |
| 其它 id | 忽略 |

### C3 失败降级

- 菜单构建失败：记录日志，仍然创建托盘（无菜单），不影响双击恢复。
- 不改变托盘创建失败的处理（无图标 → 记录日志并跳过）。

## 3. 边界

| 场景 | 期望 |
|---|---|
| 窗口已隐藏 | 「显示主窗口」可见并可聚焦 |
| 窗口已可见 | 「显示主窗口」仅聚焦，不报错 |
| 引擎运行中 | 「退出」停止引擎后退出 |
| 引擎未运行 | 「退出」直接退出 |

## 4. 非目标

其它菜单项、图标/tooltip 改动、关闭行为设置改动、前端改动。

## 5. Pattern 决策

Level 1 局部轻量形态：`MenuBuilder` + `match` 分发；不引入命令/策略抽象。菜单文案集中为两个 `&str` 常量在 `create_tray` 内使用一次——按常量规则保持内联。

## 6. 测试

- `cargo check`：菜单 API 签名。
- 实机：启动 debug 应用，向托盘消息窗口发送右键消息（`WM_USER_TRAYICON` + `WM_RBUTTONUP`）唤起菜单，用 UI Automation 读取菜单项文案并触发「显示主窗口」/「退出」。
- `cargo test --lib`、`pnpm build` 不回归。
