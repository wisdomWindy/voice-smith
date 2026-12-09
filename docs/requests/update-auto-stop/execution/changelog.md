# Execution Changelog：更新时自动停止应用与引擎

## 1. 变更文件

| 文件 | 变更 |
|---|---|
| `src-tauri/src/lib.rs` | 新增命令 `stop_engine_for_update`，注册进 `generate_handler!`；`start_engine` 在 spawn 后写 `data/engine.pid`；`stop_engine` 首行删除该文件 |
| `src/lib/updater.ts` | `downloadAndInstall` 拆成 `download` → `invoke('stop_engine_for_update')` → `install` → `relaunch` |
| `src-tauri/windows/installer-hooks.nsh` | PREINSTALL：先 `taskkill /F /IM voice-smith.exe` 与 `voicesmith-engine.exe`；按 `data/engine.pid` 结束引擎树；清 `runtime.old` / `runtime`（失败改名旁置）/ `runtime-staging` / `runtime-*.7z` |
| `docs/releases/v1.0.2.md` | 新增 1.0.2 发布说明 |

## 2. 执行期决策 / 偏差

- 计划中的 `UpdaterBuilder::on_before_exit` 不可用（插件公开 `Builder` 未暴露，编译 E0599）→ 改为前端在 `download` 与 `install` 之间调用命令，时机等价。
- 用户随后报告手动运行 1.0.1 安装包时报 `Error opening file for writing … voice-smith.exe`（应用驻留托盘锁住 exe）→ 在同一请求内补充「安装器先关应用」：`taskkill /F /IM voice-smith.exe`（不加 `/T`，避免误杀作为应用子进程的安装器自身）。
- 引擎是应用的子进程，`/IM` 杀父不会带走它；因此新增 `data/engine.pid`，安装器按 pid `taskkill /F /T /PID` 精确结束引擎树，避免误杀机器上其他 Python（本机确有 SVC Studio、feiyu-voice、豆包等多个 python.exe）。
- 保留 `restart_after_install` 默认 true：安装器完成后自动重启应用。

## 3. Introduced-Content Provenance Ledger

| 内容 | 类型 | 授权 | 结论 |
|---|---|---|---|
| 新增 IPC 命令 `stop_engine_for_update` | 技术实现 | `code-fact-backed`（A1） | `product-content delta: none` |
| `installUpdate` 执行顺序调整 | 技术实现 | A1 | `none` |
| 安装器清理 `runtime.old` / `runtime-staging` / `runtime-*.7z` | 技术实现 | A2/A3（清理闭包） | `none` |

无用户可见文案变更。

## 4. 验证

- `cargo check` 通过（含 `State<EngineState>` 命令签名）。
- `cargo test --lib` 17 passed（无回归）。
- `pnpm build` 通过（`update.download` / `update.install` 类型存在）。
- NSIS 脚本未本地打包验证：`bundle.createUpdaterArtifacts=true` 需要签名私钥，本地无法出包；由 CI 的 `release-all` 安装器构建验证。

## 5. 未执行 / 限制

- 未做真实「1.0.1 → 1.0.2」的端到端更新演练（需要已发布的前一版与安装包）。
- 手动双击安装包时仍走 Tauri 安装器自带的“应用正在运行”提示（本次不改）。
