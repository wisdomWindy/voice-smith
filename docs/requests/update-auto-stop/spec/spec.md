# Spec：更新时自动停止应用与引擎

## 1. 交付单元

`update-auto-stop`（请求级）；上游 `request.md`、`artifacts/prd-snapshot.md`。

## 2. 背景

`installUpdate()` 调用 Tauri updater 的 `downloadAndInstall`。在 Windows 上，插件会在**启动安装器前退出应用**（`on_before_exit` 钩子），但应用从不通知 Rust 停止 sidecar。结果：`runtime` 被残留的 python 进程占用，安装器 `RMDir /r "$INSTDIR\runtime"` 静默失败，旧运行时留在原地。用户侧的观感就是“更新时要自己先去关掉软件”。

## 3. 行为合同

### C1 更新安装前停止引擎

- `src/lib/updater.ts::installUpdate` 改为分两步：
  1. `await update.download(cb)`（进度回调不变）；
  2. `await invoke('stop_engine_for_update')`；
  3. `await update.install()`；
  4. `await relaunch()`（Windows 上 `install()` 会退出进程，此行与原先一样通常不可达）。
- Rust 新增命令 `stop_engine_for_update(state)`：调用 `stop_engine`（`taskkill /T /F` 结束进程树 + `kill`/`wait`），无返回值。
- 不改变更新检查、下载、签名校验与重启逻辑。

> 执行期偏差：原计划使用 `UpdaterBuilder::on_before_exit`，但该 API 只在 Rust 侧 `UpdaterBuilder` 上暴露，插件公开的 `tauri_plugin_updater::Builder` 没有此方法（编译报 E0599）。改用「下载完成后、安装前」由前端调用命令，时机等价且更可控。

### C2 安装器 PREINSTALL：先关应用，再清理

`NSIS_HOOK_PREINSTALL` 依次执行：

1. `ExecWait '"$SYSDIR\taskkill.exe" /F /IM voice-smith.exe'`
2. `ExecWait '"$SYSDIR\taskkill.exe" /F /IM voicesmith-engine.exe'`
3. 读取 `"$INSTDIR\data\engine.pid"`（应用每次启动引擎时写入，无换行）；存在则 `ExecWait '"$SYSDIR\taskkill.exe" /F /T /PID <pid>'`，随后删除该文件。
4. `Sleep 800`
5. `RMDir /r "$INSTDIR\runtime.old"`
6. `RMDir /r "$INSTDIR\runtime"`
7. 若 `"$INSTDIR\runtime\python.exe"` 仍存在 → `Rename "$INSTDIR\runtime" "$INSTDIR\runtime.old"`
8. `RMDir /r "$INSTDIR\runtime-staging"`
9. `Delete "$INSTDIR\runtime-*.7z"`
10. `RMDir /r "$INSTDIR\upstream"`（保留既有行为）

不使用 `taskkill /T /IM voice-smith.exe`：应用内更新时安装器是应用的子进程，按树杀会误杀安装器自身；改用「按镜像名杀应用 + 按 pid 杀引擎树」组合。

### C3 引擎 pid 记录（Rust）

- `start_engine` 在 `spawn` 成功后写 `install_root()/data/engine.pid`（内容为纯数字 pid，无换行）。
- `stop_engine` 首行删除该文件（任何停止路径都清理）。
- 不改变引擎启动/停止的其他行为。

## 4. 边界与异常

| 场景 | 期望 |
|---|---|
| 引擎已停止 / 无子进程 | `stop_engine` 幂等，无副作用 |
| `on_before_exit` 触发时插槽为空 | 跳过，不影响退出 |
| `runtime` 删除成功 | 不执行改名旁置 |
| `runtime` 删除失败 | 改名旁置；改名失败则保留（下次启动由应用的 resil（`remove_dir_resilient`）继续处理） |
| `runtime-*.7z` 不存在 | `Delete` 无副作用 |
| 手动双击安装包（非应用内更新） | 行为不变（本轮不改手动路径） |

## 5. 验收

见 `artifacts/prd-snapshot.md` §4（AC1–AC4）。

## 6. Pattern 决策

Level 1 局部轻量形态：新增一个共享槽位 + 一个钩子闭包 + NSIS 脚本加固；不引入 trait / 服务层。拒绝方案：在 JS 里先调 `stop_engine` 再安装（下载期间引擎一直停着，且与插件退出时机之间仍有竞态）。

## 7. 测试策略

- `cargo check`：钩子签名与生命周期正确。
- `cargo test --lib`：既有 17 个用例不回归。
- 安装器脚本：本地无法在无签名密钥的情况下打包 NSIS，由 CI 的 `release-all` 安装器构建验证；脚本命令均为 NSIS 标准命令 + 模板已有 `${If} ${FileExists}` 用法。
- `pnpm build`：前端不受影响。
