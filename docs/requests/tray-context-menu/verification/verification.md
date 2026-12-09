# Verification：托盘右键菜单

## 1. 状态

| 项 | 值 |
|---|---|
| 结论 | **pass** |
| 环境 | Windows 真实桌面：debug 构建 + Win32 消息触发右键 + 真实鼠标点击 |
| 剩余 blocker | 无 |

## 2. Acceptance Coverage

| AC | 标准 | 验证方式 | 结果 | 证据 |
|---|---|---|---|---|
| AC1 | 右键出现菜单，文案「显示主窗口」「退出」 | 触发右键 → 截取 `#32768` 菜单窗口 | pass | `evidence/tray-menu.png`（两项文案逐字一致） |
| AC2 | 点「显示主窗口」→ 可见且聚焦 | 先 WM_CLOSE 隐藏，再点菜单第一项 | pass | `IsWindowVisible=True`；前台窗口句柄 = 主窗口 `0x1911D6` |
| AC3 | 点「退出」→ 进程退出、引擎停止 | 点菜单第二项 | pass | `process alive = False`；无 `sidecar\app.py` 残留 |
| AC4 | 双击仍恢复；左键不弹菜单 | 分别发送 `WM_LBUTTONUP` / `WM_LBUTTONDBLCLK` | pass | 左键：无 `#32768` 窗口；双击：`visible=True` |
| AC5 | 编译 / 测试 / 前端构建 | 命令 | pass | `cargo check` 0、`cargo test --lib` 17 passed、`pnpm build` 0 |

## 3. 命令证据

| 命令 | 结果 |
|---|---|
| `cargo check --offline` | 通过 |
| `cargo test --lib --offline` | 17 passed |
| `pnpm build` | 通过 |
| `cargo build --offline` | 产出可运行 debug exe |

## 4. 实机记录（摘要）

```text
pid=3456 tray=0x180F84
post WM_RBUTTONUP -> True
#32768 menu window: 0x540B6E pid=3456 visible=True   （截图：显示主窗口 / 退出）
[点「显示主窗口」] main visible=True foreground=0x1911D6
[点「退出」]       process alive=False，无 sidecar 残留

pid=31000 左键单击 -> menu window exists=False
           双击     -> main visible=True
```

## 5. Verdicts

| Verdict | 结果 |
|---|---|
| `spec constraint compliance` / `assessment` | pass |
| `source grounding compliance` / `assessment` | pass（A1–A4，文案逐字） |
| `design-pattern compliance` / `assessment` | pass（Level 1，`match` 分发，无新抽象） |
| `self-healing loop compliance` / `assessment` | pass（0 次编码回流；UIA 读不到原生菜单项后改用截图 + 真实点击，未反复试错） |
| `production code quality compliance` / `assessment` | pass |
| `human review readiness compliance` / `assessment` | pass |
| `functional-programming compliance` / `assessment` | pass（菜单事件为薄分发） |
| `change-chain integrity` | pass（双击/单击行为未变；`show_main_window` 复用） |
| `evidence coverage compliance` / `assessment` | pass（截图 + 窗口句柄 + 进程状态 + 前后台窗口） |
| `frontend styling` / `TypeScript` | 不适用 |
