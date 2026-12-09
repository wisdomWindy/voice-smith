# Review：托盘右键菜单

## 1. 发现

- blocking：无
- non-blocking：N1 菜单为原生 Win32 弹出菜单，UIA 不暴露子项，自动化只能靠截图 + 坐标点击（已在验证中说明）；N2 菜单项文案目前内联在 `tray_menu()`，仅两处、各用一次，按常量规则不再抽常量。

## 2. 复核要点

| 检查 | 结论 |
|---|---|
| 文案是否逐字一致 | 是：截图为「显示主窗口」「退出」 |
| 左键是否仍不弹菜单 | 是：`show_menu_on_left_click(false)` + 实测无 `#32768` |
| 双击是否仍恢复 | 是：实测 `visible=True` |
| 「退出」是否复用既有退出路径 | 是：`app.exit(0)` → `RunEvent::Exit` → `stop_engine` |
| 菜单构建失败是否影响托盘 | 否：仅日志，托盘继续创建 |
| 是否引入未批准菜单项 | 否（仅两项） |
| 是否有调试残留 | 无 |
| 是否改动关闭行为设置 | 否 |

## 3. Verdicts

| Verdict | 结果 |
|---|---|
| `self-healing loop assessment` | pass |
| `clean-code assessment` | pass（`tray_menu` 独立函数，职责单一） |
| `source grounding assessment` | pass |
| `design-pattern assessment` | pass |
| `production code quality assessment` | pass |
| `code review checklist assessment` | pass |
| `human review readiness assessment` | pass（diff 1 文件 + 请求工件） |
| `change-chain integrity assessment` | pass |
| `destructive operation safety assessment` | 不适用 |

## 4. Merge Readiness

- blocking：0
- 结论：merge-ready。相对 `tray-close-behavior` 的 D3 属**需求变更**，本请求工件已记录取代关系。
