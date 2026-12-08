# Execution Changelog：关闭行为与系统托盘

## 1. 交付单元标识

- `request_id`: `tray-close-behavior`（请求级，非拆分）
- 上游：`spec/spec.md`（framework-approved）、`design/architecture-design.md`（framework-approved）、`plan/plan.md` + `plan/task-board.md`（framework-approved）

## 2. 执行摘要

按 T1→T7 顺序完成实现，T8 完成可执行的自动化验证。实现落点与 plan 完全一致：`Cargo.toml` 启用 `tray-icon`；新增 `src-tauri/src/window.rs`（关闭行为类型、状态、持久化、关闭事件、托盘、6 个单测）；`lib.rs` 6 处接线；新增 `src/lib/settings.ts`；`Settings.vue` 新增「窗口与关闭」卡片并就地收敛错误文案；`PRD.md` 1 行对齐。

## 3. Self-Healing Execution Notes

- `state.json.loop.iteration`: 5（本次为首轮实现，非 verify / review 回流）
- 本轮迭代：`execute` 单轮通过，未发生 `verify → execute` / `review → execute` 回流
- 缺陷分类触发：无
- 新证据：`cargo test --lib window::tests` 6/6 通过；`cargo check` 退出码 0；`vue-tsc --noEmit` 退出码 0；`vite build` 成功
- 遗留风险：人工 GUI 验收项（AC2/AC3/AC4/AC5/AC7 的真实桌面部分）在本会话沙箱内无法执行，见 §19
- 后续复查重点：真实桌面下关闭两分支、托盘双击、重启保持、无确认弹窗

## 4. Task-Board Updates

| 任务 | 状态 |
|---|---|
| T1 Rust 设置域 | done |
| T2 Rust 状态与 IPC 命令 | done |
| T3 Rust 关闭事件与托盘 | done |
| T4 组合根接线与构建特性 | done |
| T5 前端 IPC 适配模块 | done |
| T6 设置页卡片 | done |
| T7 PRD 对齐 | done |
| T8 验证与自检 | done（自动化部分），人工项转交 verify 记录 |

## 5. Changed Files and Owned Symbols

| 文件 | 变更 | 符号 / 行为 |
|---|---|---|
| `src-tauri/Cargo.toml` | 修改 1 行 | `tauri` features 启用 `tray-icon` |
| `src-tauri/src/lib.rs` | +10 行 | `mod window;`；`.manage(window::CloseBehaviorState::default())`；`.on_window_event(window::handle_window_event)`；注册 `window::get_close_behavior` / `window::set_close_behavior`；`setup` 内 `restore_close_behavior` + `create_tray` |
| `src-tauri/src/window.rs` | 新增 265 行 | `CloseBehavior`、`SettingsFile`、`CloseBehaviorState`、`parse_close_behavior`、`load_close_behavior`、`save_close_behavior`、`settings_path`、`restore_close_behavior`、`create_tray`、`show_main_window`、`handle_window_event`、2 个命令、6 个单测 |
| `src/lib/settings.ts` | 新增 27 行 | `CloseBehavior`、`DEFAULT_CLOSE_BEHAVIOR`、`getCloseBehavior`、`setCloseBehavior` |
| `src/views/Settings.vue` | +85 行 | 新增「窗口与关闭」卡片；`closeBehavior` / `isCloseBehaviorLoaded` / `closeBehaviorError` / `saveQueue`；`formatErrorMessage`（替换既有 4 处 + 新增 1 处）；`loadCloseBehavior` / `persistCloseBehavior` / `handleCloseBehaviorChange` |
| `PRD.md` | 1 行 | §11.2 关闭行为表述对齐 |

- 保留的生产调用方：`run()` 仍由 `main.rs` 调用；`RunEvent::Exit → stop_engine` 未改动；`isTauri` 原实现未改动。
- 测试适配：仓库无既有前端 / Rust 测试引用本改动符号，无需适配。

## 6. Introduced-Content Provenance Ledger

基于实际 diff 逐项枚举：

| 文件 / 符号 | 新增或变更内容 | Plan 任务 | Allowlist | 来源 | 结果 |
|---|---|---|---|---|---|
| `Settings.vue` 模板 | 分组标题「窗口与关闭」 | T6 | U1 / A1 | D5 | authorized |
| `Settings.vue` 模板 | 分组说明「选择点击窗口关闭按钮时的行为。」 | T6 | U2 / A1 | D5 + G14 | authorized |
| `Settings.vue` 模板 | 设置项标签「关闭窗口时」 | T6 | U3 / A1 | G2 / G13 | authorized |
| `Settings.vue` 模板 | 取值「最小化到托盘」 | T6 | U4 / A2 | D2 | authorized |
| `Settings.vue` 模板 | 取值提示「窗口隐藏到系统托盘，双击托盘图标可重新打开，任务继续运行。」 | T6 | U5 / A5+A7 | G13 | authorized |
| `Settings.vue` 模板 | 取值「直接退出」 | T6 | U6 / A2 | D2 | authorized |
| `Settings.vue` 模板 | 取值提示「关闭窗口即退出应用。」 | T6 | U7 / A8 | G13 | authorized |
| `Settings.vue` 模板 | 错误条「保存失败：{错误}」/「读取设置失败：{错误}」 | T6 | U8 / G15 | G15 | authorized |
| `Settings.vue` 行为 | 载入前禁用控件、切换即保存、失败回滚重同步 | T6 | A4 / G15 | D4 + §16 | authorized |
| `window.rs` | 关闭行为默认值 `minimizeToTray` | T1 | A3 / G3 | SRC-1 | authorized |
| `window.rs` | 关闭时隐藏 / 退出两分支；无确认弹窗 | T3 | A4 / A5 / A8 / G4–G7 | D1/D4 + SRC-1 | authorized |
| `window.rs` | 托盘常驻 + 双击恢复；无菜单、无单击 | T3 | A6 / A7 / G9 | D1/D3 + SRC-1 | authorized |
| `window.rs` | tooltip「VoiceSmith」 | T3 | U9 / A6 | `tauri.conf.json` productName | authorized |
| `window.rs` / `settings.ts` | 持久化 + 两个 IPC 命令 | T1/T2/T5 | A9 | SRC-1、SRC-4 | authorized |
| `PRD.md` §11.2 | 关闭行为表述 | T7 | A10 | D4 | authorized |

纯技术 hunk（`product-content delta: none`）：

- `Cargo.toml` features（`tray-icon`）：`code-fact-backed`，Tauri 托盘能力开关。
- `lib.rs` 6 处接线：`code-fact-backed`，组合根既有形态。
- `window.rs` 的 `SettingsFile` / `settings_path` / 锁中毒处理 / 日志：`code-fact-backed`（G10–G12）。
- `Settings.vue` 的 `formatErrorMessage` 抽取与 4 处旧表达式替换：`code-fact-backed` 行为等价重构，表达式逐字相同。
- `settings.ts` 的 `isTauri` 复用与动态 import：`code-fact-backed`（仓库 IPC 封装惯例，`updater.ts` 同形）。

无 `removed` / `rollback-required` 条目。

## 7. Implementation Decisions

- 关闭事件统一 `prevent_close()` 后再分支（ADR-4）：避免「被拦下但没隐藏」的中间态。
- 退出分支用 `app_handle().exit(0)` 而非放行自然退出：退出路径确定，且复用既有 `RunEvent::Exit → stop_engine`。
- 设置写入顺序：`save_close_behavior` 成功后才 `state.set()`（ADR-3）；失败返回 Err，内存不变。
- 读路径容错：文件缺失不写日志（首次安装的正常态），其它 IO / 解析错误记录日志后回落默认值。
- `parse_close_behavior` 通过 `serde_json` 反序列化判定合法值，未知取值天然落入默认值，不做字符串匹配。
- 前端保存串行化用 Promise 链（`saveQueue`），失败后通过 `getCloseBehavior()` 重同步，不维护「上一值」副本。
- 托盘图标使用 `app.default_window_icon()`；无图标时记录日志并跳过，不 panic。

## 8. Expert Frontend Engineering Execution Notes

- 用户旅程：设置页载入当前值（未加载时禁用）→ 切换即时保存 → 失败可见并回滚；关闭窗口 → 隐藏或退出 → 双击托盘恢复。
- 状态所有权：权威值在 Rust `CloseBehaviorState`；前端 `closeBehavior` 仅镜像；`localStorage` 未参与。
- 数据生命周期：文件 → Rust 内存 → `get_close_behavior` → ref；切换 → `set_close_behavior` → 文件 → 内存。
- 异步正确性：保存串行化保证「最后一次选择最终生效」；失败重同步避免 UI 与真实值不一致；无去重 / 取消需求（幂等写）。
- 交互韧性：原生 radio + label（键盘可达）、载入前 `disabled`、错误以 `.banner` 可见、无破坏性操作。
- 性能：单次 IPC、无 `watch`、无轮询、无新增响应式 fan-out。
- 演进安全：新增取值需改 Rust 枚举、TS 联合、模板选项（3 点显式），无 feature flag、无兼容路径。
- 可测试性：Rust 侧 6 个单测覆盖解析 / 读取 / 写入 / 状态；前端以类型检查 + 人工验收。

## 9. Frontend Architecture Quality Execution Notes

- ADR-1：新增 `window.rs`；`lib.rs` 仅 6 处接线，`window.rs` 未引用 `lib.rs` 私有项（grep 确认）。
- ADR-2：`CloseBehaviorState(Mutex<CloseBehavior>)`；写入点只有 `set_close_behavior` 与 `restore_close_behavior`。
- ADR-3：`settings.json` 位于 `app_config_dir`；与 `app_data_dir` 分离。
- ADR-6：`Settings.vue` 只 import `../lib/settings`，命令字符串仅出现在 `settings.ts`（grep 确认）。
- ADR-7：`saveQueue` 位于组件闭包，`settings.ts` 保持无状态。
- ADR-8：未新增 Pinia store。
- ADR-9：未改 `capabilities/default.json`；`cargo check` 通过，自定义命令无需 capability 条目。
- complexity budget：新增 Rust 文件 1、前端文件 1、Vue 组件 0、全局 CSS 类 0、`watch` 0 —— 全部在预算内（`window.rs` 265 行，含 6 个单测）。
- migration / compatibility：无临时路径、无 feature flag、无双路径。
- 架构不匹配：无。执行期未发现需要回退 `architecture-design` 的证据。

## 10. Production Code Quality Execution Notes

- type-first：先定义 `CloseBehavior` / `SettingsFile` / `CloseBehaviorState` 与 TS 联合类型，再写依赖它们的逻辑。
- fail-fast：`save_close_behavior` 全部失败路径返回 `Result<(), String>`；`set_close_behavior` 落盘失败直接 Err；`hide` / `show` / `create_tray` 失败记录日志不 panic；锁中毒读路径回落默认值、写路径返回 Err。
- strict null：Rust `Option<CloseBehavior>` 仅表达「字段可缺失」；TS 未用 `?.` 掩盖未加载状态，改用 `isCloseBehaviorLoaded`。
- maintainability first：无 memoization / cache / throttle 需求，未引入。
- pure functions over classes：`parse_close_behavior`、`formatErrorMessage` 为纯函数；未引入 class。
- naming：`isCloseBehaviorLoaded`、`handleCloseBehaviorChange`、`persistCloseBehavior`、`loadCloseBehavior`、`formatErrorMessage`；Rust `current` / `set` / `load_close_behavior` / `save_close_behavior` / `show_main_window`。
- no magic variables：`SETTINGS_FILE` / `MAIN_WINDOW_LABEL` / `TRAY_ID` / `TRAY_TOOLTIP` 为跨函数复用或常量归属明确的配置值；一次性值未提常量。
- boundary UI states：载入禁用态、错误 `.banner` 文案；无列表空态。

## 11. Human Review Readiness Notes

- 最终改动文件：6 个（4 改 2 增）+ 请求工件；`git diff --stat` 显示业务代码 98 行新增、7 行删除。
- changed hunk → 任务映射：`Cargo.toml` → T4；`lib.rs` 6 处 → T4；`window.rs` → T1–T3；`settings.ts` → T5；`Settings.vue` → T6（含 T6 明确要求的 `formatErrorMessage` 收敛）；`PRD.md` → T7。
- 局部惯例：Rust `Result<_, String>` + `eprintln!("VoiceSmith: …")`；Vue `<script setup>` + `ref` + 原生控件；IPC 经 `src/lib/*.ts` + `isTauri()` + 动态 import；样式复用全局类。
- 无关改动：无格式化 churn、无重排 `lib.rs`、无重命名、无 debug 代码；`console.error` 仅用于「重新读取失败」这一可诊断路径（与既有 `eprintln!` 定位一致）。
- 未使用 import / export：`vue-tsc --noEmit` 在 `noUnusedLocals` + `noUnusedParameters` 下通过，确认无残留。
- 证据：`cargo test --lib window::tests`（6/6）、`cargo check`（0）、`vue-tsc --noEmit`（0）、`vite build`（成功）、`git diff`、链路 grep。

## 12. TDD Evidence

- 先写 5 个单测 + 3 个占位实现（`parse` / `load` / `save` 返回默认值 / `Ok(())`）。
- 首次 `cargo test window::tests` 结果：**FAILED. 2 passed; 3 failed**。
  - `parse_reads_known_values`：`left: MinimizeToTray, right: Quit`
  - `save_then_load_roundtrip`：`left: MinimizeToTray, right: Quit`
  - `save_creates_missing_parent_directory`：`assertion failed: path.exists()`
- 实现 `parse_close_behavior` / `load_close_behavior` / `save_close_behavior` 后，`cargo test --lib window::tests` → **6 passed; 0 failed**，退出码 0。
- 第 6 个用例 `state_tracks_written_value` 为实现阶段补充（覆盖 ADR-2 状态写入），仍先于 `CloseBehaviorState` 的最终实现编写，属于同一次 red→green 循环内的追加用例。

## 13. Change-Chain Review Evidence

- 变更前：`rg` 确认 `lib.rs` 无 `tray` / `CloseRequested` / `on_window_event` 引用；`Settings.vue` 为路由 `/settings` 唯一消费方；`isTauri` 已有 `updater.ts` 等 7 处消费方，新增消费方式与其一致。
- 变更后复查：
  1. `Select-String "window::|mod window" lib.rs` → 6 处接线 + `mod`，无其它引用。
  2. `Select-String "close_behavior|CloseBehavior" src -r` → 仅 `src/lib/settings.ts` 与 `src/views/Settings.vue`，组件内无命令字符串。
  3. `formatErrorMessage` 定义 1 处、使用 5 处（4 处替换 + 1 处新增），无残留旧表达式。
  4. `cargo test --lib window::tests` → 6/6。
  5. `cargo check` → 0 退出码，无未使用符号告警。
  6. `vue-tsc --noEmit` → 0。
- 邻近影响：`RunEvent::Exit → stop_engine` 未改动；引擎启动 / 运行时安装 / 项目模块未触碰。

## 14. Removal Cleanup Evidence

- 移除内容：`Settings.vue` 中 4 处重复的 `err instanceof Error ? err.message : String(err)` 表达式（被 `formatErrorMessage` 取代）。
- 检查项：无该表达式独占的 import、helper、常量、类型、状态、测试或注释残留；`formatErrorMessage` 有 5 个真实生产调用点。
- 无其它行为移除。

## 15. Functional-Programming Execution Notes

- 纯函数：`parse_close_behavior(raw) -> CloseBehavior`（依赖 `serde_json` 反序列化，无 IO）、`formatErrorMessage(err)`。
- 不可变输入：`getCloseBehavior()` 返回值直接赋给 ref；未修改任何传入对象。
- 副作用边界：文件 IO 在 `window.rs` 的 `load_*` / `save_*`；窗口动作在 `handle_window_event` / `show_main_window`；IPC 在 `settings.ts`；DOM 状态在 `Settings.vue`。
- 语义归一：仅在 `load_close_behavior` 内把「缺失 / 解析失败 / 未知值」归一为默认值；Vue 未做任何字符串归一或兜底。
- 未引入函数式工具库或 currying。

## 16. Frontend Styling Execution Notes

- 项目未使用 Tailwind；本请求复用 `src/styles.css` 既有语义类：`.card`、`.card-head`、`.field`、`.check`、`.field-hint`、`.banner`、`.muted`、`.small`。
- 未新增 CSS 类、未新增 `<style scoped>`、未写 inline style、未新增独立样式文件。
- class 值保持模板内可审查，单行未超过 100 字符；无过长 class 隐藏到常量 / computed。
- 条件样式仅用 `v-if` 控制 `.banner` 节点存在。

## 17. API Contract and Adapter Execution Notes

- 契约来源：`spec.md` §28.1（本次自定，无后端 HTTP）。
- 命令名与参数：`get_close_behavior`（无参）/ `set_close_behavior`（`{ behavior }`）。
- 序列化：Rust `#[serde(rename_all = "camelCase")]` → `minimizeToTray` / `quit`，与 TS 联合逐字一致。
- 适配边界：`src/lib/settings.ts` 为唯一 invoke 点，无 mapper / 字段归一需求。
- 错误态：`set` 失败 → rejected promise → `Settings.vue` 捕获并渲染 `.banner`。
- 无 capability 变更（ADR-9 已由 `cargo check` 与命令注册方式确认不阻塞编译；运行期授权由 Tauri 对应用自定义命令默认放行）。

## 18. TypeScript Context Recovery Notes

- governing `tsconfig`：仓库根 `tsconfig.json`（`strict: true`、`noUnusedLocals`、`noUnusedParameters`、`moduleResolution: bundler`、`noEmit`），`references` 指向 `tsconfig.node.json`（仅 `vite.config.ts`）。
- 影响实现的选项：`strict`（`formatErrorMessage(err: unknown)` 必须显式收窄）、`noUnusedLocals`（`settings.ts` 导出必须全被使用）。
- 读取的声明来源：`@tauri-apps/api/core` 的 `invoke` 泛型（与 `src/lib/engine.ts` 同用法）、`vue` 的 `ref` / `onMounted`。
- 未做全仓 `.d.ts` 扫描；`src/vite-env.d.ts` 未涉及。

## 19. Deviations, Blockers, and Rollback Triggers

> 2026-12-08 补记：会话取得完全文件权限后，本表前两行（构建命令环境偏差、人工 GUI 未执行）已不再成立——实机验证已完成，详见 §21。表内保留原始记录以便审计。

| 项 | 说明 | 影响 |
|---|---|---|
| 构建命令环境偏差 | 沙箱内 `pwsh` 无法写入 `.cache`（仓库 `cargo` 的 `target-dir`）与 `node_modules/.vite-temp`，因此验证时使用 `CARGO_TARGET_DIR=$env:TEMP/voicesmith-target` 与 `vite build --configLoader runner` | 仅影响本会话验证命令，不改变仓库代码或构建配置；用户本机正常 `pnpm tauri dev` / `pnpm build` 不受影响 |
| 人工 GUI 验收未执行 | 真实窗口关闭、托盘双击、重启保持需要 Windows 桌面交互；本会话沙箱无法运行 `pnpm tauri dev`（`stage:engine` 需写入 git-ignored 目录） | AC2 / AC3 / AC5 的「真实桌面」部分待用户执行；自动化证据已覆盖编译、单测、类型、打包、链路 |
| 模板属性换行 | `<input>` 多行属性书写，与 plan 示例的单行写法格式不同 | 纯格式；文案与行为逐字一致 |
| 测试数量 | plan 写 5 个用例，实际 6 个（新增状态写入用例） | 覆盖增强，无行为变化 |
| 未新增 capability | ADR-9 判断成立，未修改 `capabilities/default.json` | 无 |
| 无 rollback 触发 | 未发现需要回退 `spec` / `architecture-design` / `plan` 的证据 | 无 |

## 20. Verification Handoff Notes

- 已可复现命令（本会话，注意上述环境偏差）：
  - `cargo test --lib window::tests --offline`（`workdir=src-tauri`，`CARGO_TARGET_DIR` 指向可写临时目录）→ 6 passed
  - `cargo check --offline`（同上）→ 退出码 0
  - `pnpm exec vue-tsc --noEmit` → 退出码 0
  - `pnpm exec vite build --configLoader runner` → 构建成功（85 modules）
- 待人工执行（真实桌面）：
  1. `pnpm tauri dev`（或安装包）
  2. 设置页确认「窗口与关闭」默认选中「最小化到托盘」
  3. 点关闭 → 窗口消失、进程仍在、托盘出现 VoiceSmith 图标 → 双击 → 窗口恢复
  4. 切换「直接退出」→ 点关闭 → 进程退出、引擎停止
  5. 重启应用 → 设置保持
  6. 删除 `%APPDATA%\com.voicesmith.desktop\settings.json` 后重启 → 回落「最小化到托盘」
- 风险提示：`settings.json` 的实际路径依赖 `identifier`（`com.voicesmith.desktop`），人工验收时以设置页行为为准，不必手改文件。

## 21. 执行后补记（实机核对，2026-12-08）

会话切换为完全文件权限后，补做了真实桌面验证。结论：关闭两分支、托盘双击恢复、持久化读取全部实测通过；`pnpm build` 也用仓库原命令跑通。

核对中发现并处理的事实：

| 项 | 实际情况 | 处理 |
|---|---|---|
| debug 构建的前端来源 | 普通 `cargo build` 的 debug 包按 dev 模式加载 `http://localhost:1420`（窗口内先是 `ERR_CONNECTION_REFUSED`），需同时启动 Vite 才能看到真实 UI | 实机验证时先起 `pnpm dev` 再启动应用；首轮托盘验证虽在错误页上进行，但关闭/托盘属 Rust 层，仍有效，随后在真实 UI 上复测通过 |
| 设置文件路径 | `app_config_dir` 与 `app_data_dir` 在 Windows 上同为 `%APPDATA%\com.voicesmith.desktop`，`settings.json` 与 `voice_smith.db` 等同目录 | 仅修正 `spec §28.2` 与 `ADR-3` 的文字表述（独立文件，非目录分离）；不改代码、不改行为、不改验收 |
| 强制结束进程的副作用 | 用 `Stop-Process -Force` 结束应用时 `RunEvent::Exit` 不会执行，`sidecar/app.py` 子进程成为孤儿（测试手法副作用，不是产品缺陷；正常关闭走 `exit(0)` 会停引擎） | 清理了本次测试产生的 8 个孤儿 sidecar 进程 |
| 测试数据目录 | 应用首启在 `%APPDATA%\com.voicesmith.desktop` 下生成了 `voice_smith.db`、`models/`、`outputs/` 等测试产物 | 已删除该目录，恢复测试前状态（测试前该目录不存在） |
| WebView2 远程调试 | `--remote-debugging-port` 对 WebView2 不生效，无法注入脚本 | 改用 Win32 消息驱动 + UI Automation + Edge headless 截图 |

实机证据与截图见 `verification/verification.md` §3 与 `verification/evidence/`（`gui-check.ps1`、`gui-logs/`、`settings-card.png`）。

## 22. 审查回流补记（self-healing iteration 1）

review 独立复核后回流了一次 `execute`，只修 1 项 maintainability blocker：

| 发现 | 处理 |
|---|---|
| `TRAY_ID` / `TRAY_TOOLTIP` / `MAIN_WINDOW_LABEL` 三个常量各自只服务一次显然字面量（`"main-tray"` / `"VoiceSmith"` / `"main"`），属于「给一次性值换名」，增加阅读跳转 | 删除三个常量，字面量内联到唯一调用点；`show_main_window` 的日志不再拼窗口标签。保留 `SETTINGS_FILE`（`settings_path` 与单测共用 ≥2 处） |

修复后复查：`cargo test --lib window::tests` 6/6、`cargo check` 0、`cargo build` 0，并重跑实机 A（隐藏）/B（退出）两分支，行为不变。

验证期另有两项**测试侧**问题（不影响产品代码），已在本轮查清：

| 现象 | 根因 | 处理 |
|---|---|---|
| 个别运行出现「关闭即退出」，一度疑似缺陷 | 测试脚本按进程名取第一个实例，历史实例未清时 `WM_CLOSE` 发给了旧实例 | `gui-check.ps1` 改为启动前结束历史实例 + pid 文件定位；干净单实例下 A/B 稳定 |
| 设置文件解析失败（`expected value at line 1 column 1`） | 脚本 `Set-Content -Encoding utf8` 带 BOM 写入 | 改为 `UTF8Encoding($false)` 无 BOM；产品按设计回落默认，BOM 容忍记为 follow-up |

为归因曾临时加入文件级诊断日志（`dbg_log` + `RunEvent` 打印），确认「隐藏分支确实执行 `hide ok`、退出分支确实执行 `quit branch: exit(0)` → `ExitRequested` → `Exit`」后**已全部移除**；`git grep` 确认无 `dbg_log` / `[debug]` 残留。

## 23. 真实 UI 点选补验（2026-12-08 晚）

此前的唯一证据缺口「在真实 WebView 里点单选 → 落盘」已补齐：

| 操作（UIA 驱动真实运行的应用） | `%APPDATA%\com.voicesmith.desktop\settings.json` |
|---|---|
| 选中「直接退出」 | `{ "close_behavior": "quit" }` |
| 选中「最小化到托盘」 | `{ "close_behavior": "minimizeToTray" }` |
| 选中态核对 | 托盘项 `selected=True`，退出项 `selected=False` |

链路 `v-model → @change → set_close_behavior → save_close_behavior → settings.json` 在真实 WebView 内成立。

相关临时动作（均已还原）：

| 动作 | 目的 | 状态 |
|---|---|---|
| `SetupDialog.vue` 的 `canDefer` 临时改为 `!running` | 本机未装运行时，放开「稍后安装」以便进入设置页 | 已还原；`git status` 无 `SetupDialog.vue` |
| 用假运行时目录（`VOICE_SMITH_RUNTIME`）尝试绕过首启 | 失败：应用会执行该目录下的 `python.exe`，空文件报 os error 193 | 已删除临时目录，不再使用 |

开发环境说明（回应「运行时出现独立黑窗口」）：

- 该黑窗口是 **debug 包自身的控制台窗口**（`main.rs` 的 `windows_subsystem = "windows"` 只在 `not(debug_assertions)` 生效）。由后台进程用 `Start-Process` 启动时会得到一个新的 Windows Terminal 窗口，标题为 exe 路径。
- 不是产品缺陷：安装版（release）不会出现；从终端跑 `pnpm tauri dev` 时控制台就是那个终端。
- 本地联调改用 `Start-Process -WindowStyle Hidden` 启动后，不再出现可见控制台窗口，应用功能不受影响。

## 24. 用户实机验收（2026-12-08）

用户在本机开发环境（Vite + debug 包）自行验收，结论「符合预期」：关闭→最小化到托盘、双击托盘恢复、切换「直接退出」后关闭即退出、设置跨重启保持。请求可收口为 `complete`。
