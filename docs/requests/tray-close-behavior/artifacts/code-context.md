# Code Context：关闭行为与系统托盘

## 工具状态

- code graph：未安装 / 未使用。判定理由：影响闭包为 3 个已知文件 + 1 个新增文件，直接读取与 `rg` 调用方检查即可覆盖；`workflow-efficiency.md` 允许在结构影响不material 时记录该决定。

## 变更目标与功能链路

| 目标 | 功能链路 | 用户入口 |
|---|---|---|
| `src-tauri/src/lib.rs::run()` | `main.rs::main` → `voice_smith_lib::run()` → builder → `setup` → 事件循环 | 应用启动 / 窗口关闭 |
| `src/views/Settings.vue` | `router.ts:85-88` → 路由 `/settings` → 视图 | 左侧导航「设置」 |
| `src/lib/settings.ts`（新增） | `Settings.vue` → `lib/settings.ts` → `invoke` | 设置页交互 |

## 引用关系（变更前实测）

| 符号 | 引用位置 | 结论 |
|---|---|---|
| `run()` | `src-tauri/src/main.rs` 唯一调用 | 可在内部新增接线，签名不变 |
| `RunEvent::Exit` 分支 | `lib.rs:1348-1353` | 唯一停引擎入口，必须保留 |
| `Settings.vue` | `src/router.ts:9,87` | 唯一消费方（路由） |
| `isTauri` | `engine.ts` 内 5 处 + `updater.ts`、`stores/engine.ts`、`App.vue`、`Datasets.vue`、`Projects.vue`、`Tasks.vue`、`Voices.vue` | 既有跨模块公共环境判断；`updater.ts` 已 `import { isTauri } from './engine'`，新增 `settings.ts` 复用同一导入方式 |
| `styles.css` 类 | `.card` / `.card-head` / `.field` / `.check` / `.field-hint` / `.banner` / `.muted` / `.small` | 只复用，不新增 |
| `Settings.vue` 的错误表达式 | 第 25、33、49、72 行 `err instanceof Error ? err.message : String(err)` | 4 处重复；本次新增第 5 处，按 Anti-DRY 就地收敛为同文件 `formatErrorMessage` |

## 变更前链路证据

- `lib.rs` 无任何 `tray` / `CloseRequested` / `on_window_event` 引用（`rg` 结果为空）。
- `Cargo.toml` 的 `tauri` features 为空数组；`Cargo.lock` 已包含 `tray-icon 0.25.1`（无需联网新增依赖）。
- `src-tauri/target/` 不存在（首次编译，`cargo check` 需完整构建）。
- `package.json` 无 test 脚本；前端无单测基础设施 → 前端验证策略为 `pnpm build`（`vue-tsc --noEmit`）+ 人工验收（已记录于 `spec/clarifications.md` C10）。

## 变更后链路复查清单

1. `grep -n "window::" src-tauri/src/lib.rs` → 只有 `mod`、`manage`、`on_window_event`、2 个命令、`setup` 内 2 次调用。
2. `grep -n "get_close_behavior\|set_close_behavior" src -r` → 仅出现在 `src/lib/settings.ts`。
3. `grep -n "formatErrorMessage" src/views/Settings.vue` → 定义 1 处 + 使用 5 处，无残留旧表达式。
4. `cargo test` → `window.rs` 单测全绿。
5. `cargo check` → 无警告级循环依赖 / 未使用符号。
6. `pnpm build` → 类型检查通过。
7. 人工：关闭两分支 + 托盘双击 + 重启保持（AC2–AC5）。
