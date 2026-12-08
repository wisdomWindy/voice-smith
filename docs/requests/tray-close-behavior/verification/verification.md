# Verification：关闭行为与系统托盘

## 1. 验证状态

| 项 | 值 |
|---|---|
| 结论 | **pass** |
| 验证时间 | 2026-12-08（Asia/Shanghai） |
| 环境 | Windows 真实桌面：`cargo build` 产物 + Win32 消息驱动 + Vite/Edge headless 渲染 |
| 剩余 blocker | 无 |
| 未覆盖声明 | 见 §10 |
| 用户实机验收 | 2026-12-08 用户在本机运行开发环境自行验收，结论「符合预期」（关闭→托盘、双击恢复、设置切换与持久化） |

## 2. Acceptance Coverage Mapping

| AC | 标准（摘要） | 验证方式 | 结果 | 证据 |
|---|---|---|---|---|
| AC1 | 设置页渲染「窗口与关闭」分组、两选项、默认选中「最小化到托盘」 | 真实渲染截图（同一 SFC + 全局样式） | pass | `evidence/settings-card.png` |
| AC2 | 关闭 → 窗口隐藏、进程存活、托盘出现、双击恢复 | 真实应用 + Win32 消息 | pass | §3.1 / §3.2 |
| AC3 | 选「直接退出」关闭 → 应用退出 | 持久化设置 + 重启 + 真实关闭 | pass | §3.3 |
| AC4 | 设置重启后保持 | 真实 UI 点选（UIA 驱动）+ 文件核对 + 重启后复核关闭分支 | pass | §3.3、§3.5 |
| AC5 | 关闭全程无确认弹窗 | 真实应用窗口树观察 | pass | §3.1（关闭后无可见对话框，窗口直接隐藏） |
| AC6 | 文件缺失/损坏回落默认 | 单测 + 首启实机（无文件按托盘分支） | pass | `load_defaults_when_file_missing`、`parse_falls_back_on_corrupt_or_unknown`；§3.1 |
| AC7 | 写入失败不静默成功 | 单测（`Err` 分支）+ 代码审查（`.banner` + 重同步） | pass（代码级） | `save_close_behavior` 失败路径；`Settings.vue:40-52` |
| AC8 | 连续切换以最后选择为准 | 代码审查（Promise 链串行） | pass（代码级） | `Settings.vue:54-57` |
| AC9 | 单测 / 编译 / 打包通过；PRD 对齐 | 命令执行 | pass | §4 |

## 3. 实机运行证据

过程记录见 `evidence/commands.md` §4；脚本 `evidence/gui-check.ps1`（启动前清理历史实例、pid 文件定位、无 BOM 写设置）。

### 3.1 默认分支：关闭 → 隐藏到托盘

```text
STARTED pid=28132  · MAIN WINDOW visible=True  · TRAY WINDOW created  · SETTINGS FILE: False
POST WM_CLOSE -> ok=True
PROCESS: responding=True        （进程存活）
MAIN WINDOW: not found (hidden) （窗口隐藏）
TRAY WINDOW: exists
```

### 3.2 恢复分支：托盘双击

```text
POST TrayIcon msg 6002/WM_LBUTTONDBLCLK -> ok=True
MAIN WINDOW: visible=True title='VoiceSmith · GPT-SoVITS 桌面工坊'
```

### 3.3 退出分支：持久化 `quit` + 重启

```text
WROTE (no BOM): %APPDATA%\com.voicesmith.desktop\settings.json = { "close_behavior": "quit" }
STARTED pid=45524 · SETTINGS FILE: True
POST WM_CLOSE -> ok=True
PROCESS EXITED after 1.5s
```

分支归因（临时日志，已移除）：

```text
A: restore=MinimizeToTray → close requested=MinimizeToTray → hide ok → 进程存活
B: restore=Quit           → close requested=Quit           → exit(0) → ExitRequested → Exit → 进程结束
```

### 3.4 截图

![设置页「窗口与关闭」卡片](evidence/settings-card.png)

### 3.5 真实 UI 点选 → 落盘（UIA 驱动，补齐此前的未覆盖项）

在真实运行的应用里（`pnpm dev` + debug 包，`VOICE_SMITH_RUNTIME` 未设置、引擎走仓库 venv），用 UI Automation 选中单选框并核对文件：

```text
--- 选择『直接退出』 ---
settings.json => { "close_behavior": "quit" }
--- 选择『最小化到托盘』 ---
settings.json => { "close_behavior": "minimizeToTray" }
--- 选中态 ---
  最小化到托盘 … selected=True
  直接退出 …     selected=False
```

结论：`v-model` → `@change` → `set_close_behavior` → `save_close_behavior` → `settings.json` 整条链路在真实 WebView 内跑通，选中态与文件内容一致。首启模态框用**临时**放开「稍后安装」的方式跳过（`SetupDialog.vue` 一行，验证后已还原，`git status` 确认无残留）。

## 4. 命令证据

| 命令 | 退出码 | 结果 |
|---|---|---|
| `cargo test --lib window::tests --offline` | 0 | 6 passed（含 TDD 红→绿） |
| `cargo check --offline` | 0 | 通过 |
| `cargo build --offline` | 0 | 产出可运行 exe |
| `pnpm build` | 0 | `vue-tsc --noEmit` + vite（85 modules） |

## 5. 从实际 diff 反向核对

| diff 内容 | 产品可见/业务语义 | 追溯 | 结论 |
|---|---|---|---|
| `Cargo.toml` `tray-icon` feature | 否 | 能力开关 | `none` |
| `lib.rs` 6 处接线 | 否 | 组合根惯例 | `none` |
| `window.rs` 两取值 + 默认 `MinimizeToTray` | 是 | A2/A3/D2/SRC-1 | authorized |
| `window.rs` 关闭两分支、无确认 | 是 | A4/A5/A8/D1/D4/SRC-1/SRC-6 | authorized |
| `window.rs` 托盘常驻 + 双击恢复 + tooltip | 是 | A6/A7/U9/D1/D3/SRC-1 | authorized |
| `window.rs`/`settings.ts` 持久化与命令 | 是（行为） | A9/SRC-1/SRC-4 | authorized |
| `Settings.vue` 文案 U1–U8 | 是（文案） | §14 逐字一致（截图核对） | authorized |
| `Settings.vue` 载入禁用/切换即存/失败回滚 | 是（交互） | A4/G15/§16/E6/E11 | authorized |
| `Settings.vue` `formatErrorMessage` + 4 处替换 | 否 | 行为等价重构 | `none` |
| `settings.ts` `isTauri` 复用 + 动态 import | 否 | 仓库 IPC 惯例 | `none` |
| `PRD.md` §11.2 一行 | 文档 | A10/D4 | authorized |

无 `removed` / `rollback-required` 条目；未发现实现后补来源。

## 6. Verdicts

| Verdict | 结果 | 依据 |
|---|---|---|
| `spec constraint compliance` / `spec constraint assessment` | pass | §13–§24 约束落地；实机确认两分支 |
| `source grounding compliance` / `source grounding assessment` | pass | §5 逐项追溯 |
| `design-pattern compliance` / `design-pattern assessment` | pass | Level 1 `direct code` |
| `self-healing loop compliance` / `self-healing loop assessment` | pass | 自愈迭代 1 次（≤7）：review 发现「无意义常量」→ 回流 execute 内联 → 重跑单测/编译/实机；同一 blocker 仅 1 次 |
| `user intent compliance` / `user intent assessment` | pass | literal + practical goal 成立；无 forbidden interpretation |
| `field display semantics compliance` / `field display semantics assessment` | pass | U1–U9 与截图一致 |
| `change-chain integrity` | pass | 前后链路 grep 复查全绿 |
| `removal cleanup compliance` / `removal cleanup assessment` | pass | 4 处重复表达式替换干净 |
| `expert frontend engineering compliance` / `expert frontend engineering assessment` | pass | 状态所有权/串行化/交互韧性有代码与实机证据 |
| `frontend architecture quality compliance` / `frontend architecture quality assessment` | pass | ADR-1…9 落地；路径表述已修正 |
| `production code quality compliance` / `production code quality assessment` | pass | type-first / fail-fast / strict null / 命名 / 边界 UI 态 |
| `human review readiness compliance` / `human review readiness assessment` | pass | diff 6 文件；无 debug/死代码残留（诊断代码已全部移除） |
| `functional-programming compliance` / `functional-programming assessment` | pass | 纯函数 + 显式副作用边界 |
| `architecture reuse compliance` / `architecture reuse assessment` | pass | `isTauri` 复用、`formatErrorMessage` 就地收敛 |
| `frontend styling compliance` / `frontend styling assessment` | pass | 复用既有类，未新增 CSS（截图） |
| `API contract conformance` | pass | 命令名/参数/返回值/schema 一致；读路径实机生效 |
| `TypeScript context compliance` / `TypeScript context assessment` | pass | 依 `tsconfig.json`；`pnpm build` 通过 |
| `evidence coverage compliance` / `evidence coverage assessment` | pass | 编译/单测/类型/打包/实机/截图/链路；未测量维度见 §10 |
| `doc-implementation parity compliance` / `doc-implementation parity assessment` | pass | `PRD.md:490` 对齐；路径表述修正（§7） |
| `destructive operation safety compliance` | 不适用 | 未删除/移动/迁移用户数据 |
| `project scaffold compliance` | 不适用 | 非 greenfield |
| `engineering judgment compliance` | 不适用 | 非缺陷修复；验证期的异常归因见 §8 |

## 7. 执行期发现与修正（文档事实错误）

| 项 | 内容 |
|---|---|
| 发现 | Tauri 2 在 Windows 上 `app_config_dir` 与 `app_data_dir` 同为 `%APPDATA%\com.voicesmith.desktop`；`settings.json` 与 `voice_smith.db` 等同目录 |
| 原表述 | `spec §28.2` / `ADR-3` 称「与 app_data_dir 分离」 |
| 影响 | 仅文档表述；行为无关（独立文件、无覆盖、可按默认值回落） |
| 处理 | 修正 `spec §28.2` 与 `ADR-3` 表述；不改代码/行为/验收 |

## 8. 验证期异常归因（非产品缺陷）

| 现象 | 根因 | 结论 |
|---|---|---|
| 个别运行「关闭即退出」 | 测试脚本按进程名取第一个实例，历史实例未清理导致 `WM_CLOSE` 发给旧实例 | 单实例化后 A/B 稳定；产品无缺陷 |
| 设置文件解析失败 | 脚本用 `Set-Content -Encoding utf8` 写入带 BOM 文件，`serde_json` 拒绝 | 产品按设计回落默认；BOM 容忍记为后续项（§10） |
| 强制结束残留 sidecar | `Stop-Process -Force` 不触发 `RunEvent::Exit` | 测试手法副作用；正常关闭路径会停引擎 |

## 9. Defect Inventory

验证阶段：无缺陷。review 阶段发现 1 项 maintainability blocker（无意义常量），已修复并复查，见 `review/review.md`。

## 10. 未覆盖声明

| 项 | 原因 | 替代证据 |
|---|---|---|
| 写入失败的实机错误提示 | 需构造只读目录 | 单测覆盖 `Err` + 代码审查（§3.5 已覆盖成功路径的整条链路） |
| BOM 设置文件 | 用户手工用带 BOM 编辑器写入时回落默认 | 记为 follow-up（非阻塞） |
| macOS / Linux 托盘、多 DPI 图标 | 平台差异 / 未测 | 不适用 / 使用多尺寸默认图标 |

## 11. Handoff

- 进入 `review` 做最终独立复核。
