# Review：关闭行为与系统托盘

## 1. 评审范围与方式

- 交付单元：`tray-close-behavior`（请求级，非拆分）
- 独立读取：`git diff`（`PRD.md`、`Cargo.toml`、`lib.rs`、`Settings.vue`）+ 新增文件全文（`window.rs`、`settings.ts`）+ `spec` / `plan` / `verification`
- 评审方式：不采信 execution / verification 自述，独立从 diff 反向审计来源与缺陷；关键疑点用实验验证而非推理（见 §4）

## 2. Blocking Issues

### B1（已修复）无意义常量：单次使用的显然字面量被命名

- 位置：`window.rs` 顶部 `TRAY_ID` / `TRAY_TOOLTIP` / `MAIN_WINDOW_LABEL`
- 问题：三者各自只服务一次显然字面量（`"main-tray"`、`"VoiceSmith"`、`"main"`），读者需在文件顶部与 100 行外调用点之间跳转；属 clean-code policy 明确列出的「给一次性值换名」。
- 判定：maintainability-error → 回流 `execute`
- 修复：字面量内联到唯一调用点；`MAIN_WINDOW_LABEL` 的错误日志不再拼标签。保留 `SETTINGS_FILE`（`settings_path` + 单测共 2 处使用）。
- 复查：`cargo test --lib window::tests` 6/6、`cargo check` 0、`cargo build` 0；重跑实机 A/B 两分支，行为不变。修复后无残留常量。

结论：blocking issues **已清零**。

## 3. Non-Blocking Issues

| ID | 内容 | 处理建议 |
|---|---|---|
| N1 | `settings.json` 若被外部编辑器写入 BOM，`serde_json` 解析失败并回落默认值 | 记录为 follow-up：读取前 trim BOM 可提升鲁棒性；当前行为符合「损坏即默认」的既定契约，不影响验收 |
| N2 | 保存失败后若 `getCloseBehavior()` 再次失败，UI 会保留用户选择值并显示错误文案（真实值可能不同） | 双击故障概率极低，且 `.banner` 已明示「保存失败」；如后续要求更强一致性，可改为读取失败时禁用控件 |
| N3 | `<input>` 多行属性与 plan 示例的单行写法不同 | 纯格式，文案与行为一致，无需改动 |

## 4. 独立验证的关键疑点（实验结论）

| 疑点 | 方法 | 结论 |
|---|---|---|
| `v-model` 与 `@change` 的监听顺序是否导致 `handleCloseBehaviorChange` 读到旧值（若成立则切换会保存错误值） | 用 Vite 挂载一个最小探针组件（同构 `v-model` radio + `@change`），headless Edge `--dump-dom` 读取运行结果 | **不成立**：输出 `@change sees value=b`，处理函数读到的已是新值；现有实现正确 |
| 实机出现「关闭即退出」是否产品逻辑问题 | 检查是否存在并发实例；改用 pid 文件定位并清理历史实例后重复 A/B | **不是产品缺陷**：脚本 `Get-Process -First 1` 打到旧实例把 `WM_CLOSE` 发错对象；干净单实例下隐藏/退出两分支稳定 |
| 退出是否真的走 `app.exit(0)` 而非窗口被销毁 | 临时文件级日志记录 close 分支与 `RunEvent` | **确认走 `exit(0)`**：`close requested=Quit → quit branch: exit(0) → ExitRequested → Exit`；日志已移除 |
| 设置文件解析失败 | 检查写入字节 | PowerShell `-Encoding utf8` 带 BOM；产品按契约回落默认，属测试侧问题 |

## 5. 独立来源审计（不引用 verification 结论）

逐项从 diff 追溯至 `prd-snapshot.md` allowlist 与用户原话：

- 两个取值 / 默认值 / 两分支 / 托盘双击 / 无菜单 / 无确认 / 持久化 / 设置页新分组：全部对应 A1–A9、D1–D5、SRC-1、SRC-6。
- 所有 UI 文案（U1–U8）与 `spec §14` 逐字一致；tooltip 仅为产品名。
- 技术 hunk（`Cargo.toml` features、`lib.rs` 接线、`settings.ts` 的 `isTauri` 复用、`formatErrorMessage` 重构）均 `product-content delta: none`。
- 未发现无来源行为、相邻模块扩展或实现后补工件。

`source grounding assessment: pass`

## 6. Spec–Plan 对齐

- spec §15 与 plan §11–§12 行为颗粒度一致；实现与二者一致。
- 执行期对 plan 的偏离仅两处且已记录：`<input>` 多行属性（格式）、常量内联（review 修复）。均不改变行为契约。

## 7. 变更链路与清理

- `lib.rs` 只新增 6 处接线，`RunEvent::Exit → stop_engine` 未改。
- `Settings.vue` 4 处重复错误表达式全部替换为 `formatErrorMessage`，无残留；无新增组件、无新增 CSS、无新增 store。
- 诊断代码（`dbg_log` / `eprintln!("…[debug]…")` / `RunEvent` 打印）已全部移除，`git grep` 无残留。
- 无 orphan helper、unused import（`pnpm build` 在 `noUnusedLocals` 下通过）、无 stale 注释。

## 8. Verdicts

| Verdict | 结果 | 说明 |
|---|---|---|
| `self-healing loop assessment` | pass | 迭代 1 次（≤7），同一 blocker 1 次，已修复并复查 |
| `clean-code assessment` | pass | B1 修复后无常量噪声；函数 ≤ 20 行；命名精确 |
| `source grounding assessment` | pass | §5 |
| `design-pattern assessment` | pass | Level 1 direct code，无未批准模式层；无 fake extensibility |
| `expert frontend engineering assessment` | pass | 状态所有权、串行化、失败回滚、交互韧性有证据；实机覆盖两分支 |
| `field display semantics assessment` | pass | 文案逐字、默认态与禁用态正确 |
| `frontend architecture quality assessment` | pass | 单权威状态、依赖单向、复杂度预算未超、无临时路径 |
| `architecture reuse assessment` | pass | `isTauri` 复用、就地收敛 `formatErrorMessage`、无 dumping-ground |
| `production code quality assessment` | pass | type-first / fail-fast / strict null / 边界 UI 态 |
| `code review checklist assessment` | pass | 健壮性（全部失败路径显式处理）、可维护性（无巨函数/魔法值）、性能（无高频事件/订阅/定时器，关闭路径零 IO）、技术栈锚定（未新增依赖与样式方案） |
| `human review readiness assessment` | pass | diff 仅 6 文件；无无关改动/格式化/调试残留；证据齐备 |
| `functional-programming assessment` | pass | 纯函数 + 显式副作用边界 |
| `frontend styling assessment` | pass | 复用既有类，class 行内可读，无隐藏 |
| `API contract assessment` | pass | 命令/参数/schema 一致 |
| `TypeScript context assessment` | pass | 依根 `tsconfig.json`，未猜类型 |
| `user intent assessment` | pass | 字面与实质目标均达成，未采用禁止解释 |
| `change-chain integrity assessment` | pass | 前后链路复查完整 |
| `removal cleanup assessment` | pass | 4 处替换闭环 |
| `evidence coverage assessment` | pass | 编译/单测/类型/打包/实机/截图/链路；未覆盖项明示 |
| `doc-implementation parity assessment` | pass | PRD 与路径表述均与实现一致 |
| `engineering judgment assessment` | 不适用 | 非缺陷修复 |
| `destructive operation safety assessment` | 不适用 | 无删除/迁移 |
| `project scaffold assessment` | 不适用 | 非 greenfield |

## 9. Accepted Risks

1. ~~真实 UI 内点击 radio 触发保存未被实机点击验证~~ —— **已补验**（见 `verification/verification.md` §3.5）：UIA 驱动真实 WebView 点选单选，`settings.json` 随选择写入 `quit` / `minimizeToTray`，选中态与文件一致。
2. 托盘双击验证通过 `tray-icon` crate 的同一消息入口模拟，而非鼠标物理双击；该入口是 crate 收到系统双击后转为 `DoubleClick` 的唯一路径，等价性成立。
3. 托盘仅在 Windows 验证（`DoubleClick` 平台限制）。
4. 写入失败的实机错误提示未注入（需只读目录），由单测与代码审查覆盖。

## 10. Follow-up Items

- F1（低）：读取 `settings.json` 时容忍 UTF-8 BOM。
- F2（低）：保存失败且重读失败时，考虑禁用控件或强制显示「未知」状态。

## 11. Merge Readiness

- blocking issues：0
- 剩余风险：见 §9（均已声明）
- 结论：**merge-ready**，可进入 `complete`
