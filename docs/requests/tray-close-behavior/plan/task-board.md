# Task Board：关闭行为与系统托盘

> 状态取值：`pending` / `in_progress` / `done` / `blocked`。执行模式：`serial` / `parallel-ok`。

## 总览

| ID | 任务 | 状态 | execute-readiness | 模式 | 依赖 |
|---|---|---|---|---|---|
| T1 | Rust 设置域（类型 + 容错读 + 写 + 单测） | done | ready | serial（与 T5 并行-ok） | 无 |
| T2 | Rust 状态与 IPC 命令 | done | ready | serial | T1 |
| T3 | Rust 关闭事件与系统托盘 | done | ready | serial | T1、T2 |
| T4 | 组合根接线与构建特性 | done | ready | serial | T1–T3 |
| T5 | 前端 IPC 适配模块 | done | ready | serial（与 T1–T4 并行-ok） | 无（命令名已由 spec 固定） |
| T6 | 设置页「窗口与关闭」卡片 | done | ready | serial | T5 |
| T7 | PRD 文档对齐 | done | ready | parallel-ok | 无 |
| T8 | 全量验证与自检 | done（含实机） | ready | serial | T1–T7 |

## T1 — Rust 设置域

| 字段 | 内容 |
|---|---|
| 目标文件/符号 | 新增 `src-tauri/src/window.rs`：`CloseBehavior`、`SettingsFile`、`parse_close_behavior`、`load_close_behavior`、`save_close_behavior`、`#[cfg(test)] tests` |
| 关联规格 | spec §15.4、§25、§28.2；G3/G8/G10/G12；ADR-3 |
| 业务规则 | R5、R6、R7 |
| 覆盖功能单元 | F5 的读取部分 |
| 页面/模块/容器 | Tauri 壳 · 设置持久化 |
| 来源锚定 | `confirmed-decision` D2、`source-backed` SRC-1 / SRC-4；product-content delta: none |
| 关键交互/状态 | 无 UI；写入整体覆盖；失败返回 Err |
| 数据合同 | `{ "close_behavior": "minimizeToTray" \| "quit" }`；字段缺失合法；未知值 → 默认 |
| 整洁性约束 | 常量集中在文件顶部；无 magic string；`eprintln!("VoiceSmith: …")` 统一前缀 |
| 生产代码质量 | 纯函数 `parse_close_behavior`；`Result<(), String>` 失败语义 |
| 代码评审预检 | 读取路径全部容错；无 panic；无 `unwrap()`（测试除外） |
| 函数式边界 | `parse_close_behavior` 纯函数；IO 集中在 load/save |
| 模式 | Level 1 direct code |
| 测试切入点 | `cargo test` 5 用例 |
| 验证命令 | `cargo test`（workdir `src-tauri`） |
| context budget | 只读 `Cargo.toml`、`lib.rs` 1–30 行 |
| 待确认项 | 无 |
| 完成条件 | 5 用例全绿；`cargo test` 无警告级告警 |

## T2 — Rust 状态与 IPC 命令

| 字段 | 内容 |
|---|---|
| 目标文件/符号 | `window.rs`：`CloseBehaviorState`、`current`、`set`、`settings_path`、`restore_close_behavior`、`get_close_behavior`、`set_close_behavior` |
| 关联规格 | spec §15.5、§23；G11；ADR-2、ADR-3 |
| 业务规则 | R5、R6 |
| 覆盖功能单元 | F1 的持久化部分、F5 |
| 来源锚定 | `code-fact-backed` G11/G12；product-content delta: none |
| 关键交互/状态 | 先写盘 → 成功 → 改内存；失败内存不变 |
| 数据合同 | 命令参数 `behavior`；返回 `minimizeToTray \| quit` |
| 整洁性约束 | 锁失败显式处理；无 `unwrap()`（测试除外） |
| 生产代码质量 | fail-fast；错误字符串为中文可读原因 |
| 代码评审预检 | 只有 2 个写入点（命令与 restore） |
| 函数式边界 | 状态封装在结构体；命令为薄壳 |
| 模式 | Level 1 direct code |
| 测试切入点 | `cargo check` + 已有单测 |
| 验证命令 | `cargo check` |
| context budget | 只读 `window.rs` 自身 + `lib.rs` 的 `EngineState` 惯例 |
| 待确认项 | 无 |
| 完成条件 | `cargo check` 通过 |

## T3 — Rust 关闭事件与系统托盘

| 字段 | 内容 |
|---|---|
| 目标文件/符号 | `window.rs`：`MAIN_WINDOW_LABEL`、`TRAY_ID`、`TRAY_TOOLTIP`、`handle_window_event`、`create_tray`、`show_main_window` |
| 关联规格 | spec §15.2、§15.3、§30 E7/E8/E9；G5/G6/G7/G9；ADR-4、ADR-5 |
| 业务规则 | R1、R2、R3、R4 |
| 覆盖功能单元 | F2、F3、F4 |
| 来源锚定 | `confirmed-decision` D1/D3/D4；`source-backed` SRC-1；product-content delta: U9（tooltip） |
| 关键交互/状态 | 无菜单、无单击；仅 DoubleClick 恢复；hide 失败窗口保持可见 |
| 数据合同 | 无 |
| 整洁性约束 | `handle_window_event` ≤ 20 行；每步失败记录日志 |
| 生产代码质量 | 不 panic；`exit(0)` 幂等 |
| 代码评审预检 | 不读设置文件；不复制停引擎逻辑 |
| 函数式边界 | 事件函数只做决策与调用，不做转换 |
| 模式 | Level 1 direct code（enum + match） |
| 测试切入点 | `cargo check` + 人工 AC2 |
| 验证命令 | `cargo check` |
| context budget | Tauri tray/window API 文档（本地 crate 源码已核对） |
| 待确认项 | AQ2（窗口标签）执行期验证 |
| 完成条件 | 编译通过；人工 AC2 通过（或记录未执行原因） |

## T4 — 组合根接线与构建特性

| 字段 | 内容 |
|---|---|
| 目标文件/符号 | `src-tauri/Cargo.toml`（`features = ["tray-icon"]`）；`lib.rs`（`mod window;`、`manage`、`on_window_event`、2 命令、`setup` 内 2 调用） |
| 关联规格 | spec §15、§19；ADR-1、ADR-9 |
| 业务规则 | R1、R3（接线后生效） |
| 覆盖功能单元 | F1–F5 的接线 |
| 来源锚定 | `code-fact-backed`；product-content delta: none |
| 关键交互/状态 | `restore` 先于 `create_tray`；`RunEvent::Exit` 保持不变 |
| 数据合同 | 无 |
| 整洁性约束 | 不改既有顺序；新增行集中 |
| 生产代码质量 | 不引入新依赖版本 |
| 代码评审预检 | `grep "window::" lib.rs` 只应出现接线 |
| 函数式边界 | 无 |
| 模式 | 组合根 direct wiring |
| 测试切入点 | `cargo check`、`cargo test` |
| 验证命令 | `cargo check`；`cargo test` |
| context budget | 只读 `lib.rs` 1300–1360 行 |
| 待确认项 | AQ1（capability）执行期验证 |
| 完成条件 | 编译 + 单测通过 |

## T5 — 前端 IPC 适配模块

| 字段 | 内容 |
|---|---|
| 目标文件/符号 | 新增 `src/lib/settings.ts`：`CloseBehavior`、`DEFAULT_CLOSE_BEHAVIOR`、`getCloseBehavior`、`setCloseBehavior` |
| 关联规格 | spec §23、§28.1；ADR-6 |
| 业务规则 | R5、R6（前端侧调用） |
| 覆盖功能单元 | F1 |
| 来源锚定 | `code-fact-backed`；product-content delta: none |
| 关键交互/状态 | 无状态；非 Tauri 返回默认 / 静默成功 |
| 数据合同 | 联合类型与 serde camelCase 逐字一致 |
| 整洁性约束 | 4 个导出；JSDoc `@see` |
| 生产代码质量 | 无 `any`；动态 import |
| 代码评审预检 | 不读 localStorage；不复制 `isTauri` |
| 函数式边界 | 纯适配，无业务规则 |
| 模式 | adapter 薄封装（Level 2 复用既有惯例） |
| 测试切入点 | `pnpm build` |
| 验证命令 | `pnpm build` |
| context budget | 只读 `engine.ts` 209–248 行、`updater.ts` 1–10 行 |
| 待确认项 | 无 |
| 完成条件 | 类型检查通过 |

## T6 — 设置页「窗口与关闭」卡片

| 字段 | 内容 |
|---|---|
| 目标文件/符号 | `src/views/Settings.vue`：新增 card、`closeBehavior`、`isCloseBehaviorLoaded`、`closeBehaviorError`、`saveQueue`、`formatErrorMessage`、`loadCloseBehavior`、`persistCloseBehavior`、`handleCloseBehaviorChange` |
| 关联规格 | spec §13、§14（U1–U8）、§15.1、§16、§30 E6/E10/E11；ADR-7 |
| 业务规则 | R5（UI 侧） |
| 覆盖功能单元 | F1 |
| 来源锚定 | `confirmed-decision` D5 + `source-derived` G13/G14；product-content delta: U1–U8（逐字） |
| 关键交互/状态 | 载入前 disabled；切换即存；失败 `.banner` + 重同步；无保存按钮/确认/toast |
| 数据合同 | `closeBehavior` 为 `minimizeToTray \| quit` 镜像 |
| 整洁性约束 | 仅复用既有类；不新增 CSS；新逻辑 ≤ 40 行 |
| 生产代码质量 | 原生 radio + label；`formatErrorMessage(err: unknown)` |
| 代码评审预检 | 4 处旧错误表达式全部替换；无残留 |
| 函数式边界 | `formatErrorMessage` 纯函数；副作用在 handler |
| 模式 | Level 1（组件内闭包队列） |
| 测试切入点 | `pnpm build` + 人工 AC1/AC7 |
| 验证命令 | `pnpm build` |
| context budget | 只读 `Settings.vue` 全文 + `styles.css` 相关类 |
| 待确认项 | 无 |
| 完成条件 | 类型检查通过 + 人工 AC1 通过（或记录未执行原因） |

## T7 — PRD 文档对齐

| 字段 | 内容 |
|---|---|
| 目标文件/符号 | `PRD.md` §11.2「关闭窗口二次确认」条目 |
| 关联规格 | G16 / A10 / AC9 |
| 业务规则 | — |
| 覆盖功能单元 | 文档一致性 |
| 来源锚定 | `confirmed-decision` D4；product-content delta: A10 |
| 关键交互/状态 | 无 |
| 数据合同 | 无 |
| 整洁性约束 | 仅 1 行变化 |
| 生产代码质量 | 不适用 |
| 代码评审预检 | `git diff PRD.md` 仅 1 行 |
| 函数式边界 | 不适用 |
| 模式 | 不适用 |
| 测试切入点 | `git diff` |
| 验证命令 | `git diff -- PRD.md` |
| context budget | 只读 `PRD.md` 486–495 行 |
| 待确认项 | 无 |
| 完成条件 | diff 仅 1 行且与实现一致 |

## T8 — 全量验证与自检

| 字段 | 内容 |
|---|---|
| 目标文件/符号 | 无代码改动；产出 `verification/verification.md`、`verification/evidence/` |
| 关联规格 | spec §9、§31 AC1–AC9 |
| 业务规则 | — |
| 覆盖功能单元 | 全量 |
| 来源锚定 | `code-fact-backed`；product-content delta: none |
| 关键交互/状态 | 无 |
| 数据合同 | 无 |
| 整洁性约束 | 证据必须为真实命令输出，不伪造 |
| 生产代码质量 | 不适用 |
| 代码评审预检 | 链路 grep 清单 1–6 |
| 函数式边界 | 不适用 |
| 模式 | 不适用 |
| 测试切入点 | `cargo test`、`cargo check`、`pnpm build`、人工步骤 |
| 验证命令 | 见 plan §33 |
| context budget | 仅命令输出 |
| 待确认项 | 人工 AC 是否能实际执行 |
| 完成条件 | 所有可执行项有真实输出；未执行项记录原因 |
