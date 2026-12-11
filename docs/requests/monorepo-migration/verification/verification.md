# Verification：Monorepo 改造

## 1. 状态

| 项 | 值 |
|---|---|
| 结论 | **pass**（AC7 的完整安装包构建由 CI 覆盖，本地以 `--no-bundle` 替代） |
| 环境 | Windows 11，pnpm 11.28.5，Node 22，Rust stable，Tauri 2.12.7 |
| 提交 | `1591120` |
| 剩余 blocker | 无 |

## 2. Acceptance Coverage

| AC | 标准 | 验证方式 | 结果 | 证据 |
|---|---|---|---|---|
| AC1 | 工作区安装成功，包被正确识别 | `pnpm install` + `pnpm ls -r --depth -1` | pass | 列出 `voice-smith`、`@voicesmith/desktop`、`@local/sovits-autopilot`、`@voicesmith/shared` |
| AC2 | `turbo build` 成功且可缓存 | `pnpm build` 两次 | pass | 首次 1 task 成功；二次 `1 cached` + `>>> FULL TURBO` |
| AC3 | 类型检查通过 | `pnpm typecheck` | pass | 退出码 0 |
| AC4 | Rust 编译与测试通过（含新单测） | `cargo check` / `cargo test --lib` | pass | check 0；**18 passed**（17 旧 + `workspace_root_finds_monorepo_root`） |
| AC5 | cargo target_dir 仍在仓库根 `.cache` | `cargo metadata` | pass | `target_directory = <root>\.cache/tauri-target` |
| AC6 | 开发态冒烟：窗口、托盘、右键菜单、引擎 | Vite 1420 + debug exe + Win32 消息 | pass | 见 §3 |
| AC7 | 安装包构建 | 本地 NSIS + `tauri build --no-bundle` | pass | 见 §4：安装包 294.6 MiB，`7zr.exe` + 255 个 `upstream` 文件进入安装脚本 |
| AC8 | 旧路径无残留 | 全仓 grep（排除历史工件） | pass | 0 命中；修复 1 处注释 |
| AC9 | 版本单一真源 | `pnpm sync:version` 两次 | pass | 第二次输出 `already at 1.0.4`；4 个清单均为 1.0.4 |
| AC10 | 文档路径更新 | 抽样 + 全仓 grep | pass | README 目录树、packaging/ADR/release 文档已更新；`docs/prd/monorepo.md` 保持历史原样 |

## 3. 开发态冒烟证据（AC6）

```text
vite 1420 listening: True
窗口类: tray_icon_app, Tauri Window, Tao Thread Event Target, ConsoleWindowClass, IME, MSCTFIME UI
右键托盘后: menu 0x1A0C0E visible=True          # 托盘菜单仍可用（1.0.3 行为回归通过）
sidecar.log:
  VoiceSmith engine ready on http://127.0.0.1:8087
  engine source: <root>\vendor\GPT-SoVITS
  asset store:   %APPDATA%\com.voicesmith.desktop\assets
  Uvicorn running on http://127.0.0.1:8087
data/engine.pid: 存在                             # install_root() = workspace_root()（debug）
```

结论：Rust dev 路径解析已指向 `services/sidecar`，引擎正常启动；进程与引擎在验证后已全部停止。

## 4. 发布链路

| 项 | 结果 |
|---|---|
| `beforeBuildCommand`（`pnpm -w run stage:engine && pnpm build`） | 通过（`tauri build --no-bundle` 内部执行） |
| release 产物路径 | `.cache/tauri-target/release/voice-smith.exe`（与工作流期望一致） |
| `resources` 映射（`../../../services/sidecar/7zr.exe`） | 目标文件存在 |
| `frontendDist`（`../dist`） | `apps/desktop/dist` 存在 |
| 完整 NSIS + `.sig` | 本地无签名私钥，未执行签名；由 `release-all` 覆盖 |

### 4.1 本地 NSIS 安装包证据

以 `--config` 临时关闭 `createUpdaterArtifacts`（不生成签名，仅验证打包）：

```text
bundle/nsis/VoiceSmith_1.0.4_x64-setup.exe  294.61 MiB
installer.nsi:
  File /a "/oname=7zr.exe" "...\apps\desktop\src-tauri\..\..\..\services\sidecar\7zr.exe"
  oname=upstream 指令: 255 条（GPT_SoVITS 全量源码）
  总 File 指令: 260
```

结论：`resources` 映射在新目录结构下正确，安装包体积与已发布的 1.0.4（293.9 MB）一致。

### 4.2 CI 干跑（`release-all`，`dry_run=true`，版本 `1.0.5-rc1`）

| 运行 | 结果 | 处置 |
|---|---|---|
| #1 `48772792251` | 三个 installers job 失败：`pnpm/action-setup@v4` 与 `packageManager` 版本冲突（`Multiple versions of pnpm specified`） | 移除 workflow 中写死的 `version: 11`，让 action 读取 `packageManager` |
| #2 `48776057510` | 7 个构建 job **全绿**；`finalize` 的「Verify installer and runtime artifacts」通过；`Dry run summary` 失败（`gh release view --json draft` 字段名错误） | 汇总步骤改用 `gh api ... | grep`（草稿 release 没有 tag，按 tag 查询会 404） |
| #3 `48779481788` | 7 个构建 job 绿；`runtime-macos (macos-15, macos-arm64)` 在 15 分钟处被基础设施取消（无日志、`BlobNotFound`），`finalize` skipped | 判为 runner 侧偶发；同一 job 在 #2 已成功 |

结论：
- 新路径（`services/sidecar`、`apps/desktop/src-tauri`）在 `prepare` / `installers` / `runtime-windows` / `runtime-macos` / `assets-manifests` 中均可用。
- `dry_run` 模式行为正确：release 保持草稿、未生成 `latest.json`、`latest` 仍为 `v1.0.4`。
- 干跑产生的草稿 release（23 个资产，约 4.2 GB）已删除，仓库只剩 `v1.0.4`、`v5-runtime`、`v5-assets`、`v5-engine`。

## 5. 有意未测维度

- macOS 安装包 / 运行时（本地为 Windows；CI 干跑已跑过 macOS installers 与 runtime-macos，结果为绿）。
- 干净机器首次安装流程（需要安装包，交由发布后实测）。
- `release-all` 的 `finalize` 在 dry run 下没有一次完整绿：`#2` 走到汇总步骤才失败（字段名，已修），`#3` 因依赖 job 被 runner 取消而 skipped。真正的 `finalize`（发布 + `latest.json`）留待 1.0.5 正式发布验证。

## 6. Verdicts

| Verdict | 结果 |
|---|---|
| `spec constraint compliance` / `assessment` | pass（C1–C7 全部满足） |
| `source grounding compliance` / `assessment` | pass（A1–A6） |
| `design-pattern compliance` / `assessment` | pass（Level 2：沿用 pnpm/Turbo 惯例，无自定义框架） |
| `production code quality compliance` / `assessment` | pass（`workspace_root` 单一职责 + 单测；无死代码） |
| `functional-programming compliance` / `assessment` | pass（`sync-version` 为纯映射；无共享可变状态） |
| `change-chain integrity` / `assessment` | pass（`runtimeManifest`/`assetsManifest` 调用点已改并验证；`release.ts` 残留导出已清理） |
| `evidence coverage compliance` / `assessment` | pass（命令输出 + 日志 + 窗口句柄 + 版本核对） |
| `doc-implementation parity compliance` / `assessment` | pass（README/文档路径与实现一致；未实施项已标注） |
| `destructive operation safety` / `assessment` | pass（`git mv` 移动，无 junction/硬链接；`.venv` 为真实目录；移动后可用性已验证） |
| `self-healing loop compliance` / `assessment` | pass（2 次实现内回流：venv 修复、before 命令 cwd 验证） |
| `frontend styling` / `TypeScript context` / `API contract` | 不适用 / pass（读了 `tsconfig` 并保持 `include` 语义） |
