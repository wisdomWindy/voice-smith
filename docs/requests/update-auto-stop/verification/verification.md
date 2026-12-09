# Verification：更新时自动停止应用与引擎

## 1. 状态

| 项 | 值 |
|---|---|
| 结论 | **pass**（附 §4 未执行声明） |
| 环境 | `cargo check` / `cargo test --lib` / `pnpm build` |
| 剩余 blocker | 无 |

## 2. Acceptance Coverage

| AC | 标准 | 验证 | 结果 | 证据 |
|---|---|---|---|---|
| AC1 | 应用内更新时，安装前引擎（含子进程）已停止 | 代码审查（调用顺序 + 复用 `taskkill /T /F`） | pass（代码级） | `updater.ts`：`download` → `invoke('stop_engine_for_update')` → `install`；`lib.rs::stop_engine` |
| AC2 | PREINSTALL 后旧 `runtime` 不再原地保留 | 代码审查 | pass（代码级） | `installer-hooks.nsh`：`RMDir /r runtime` + `${If} ${FileExists} runtime\python.exe` → `Rename runtime runtime.old` |
| AC3 | 清理 `runtime-staging` 与 `runtime-*.7z` | 代码审查 | pass（代码级） | 同上脚本 |
| AC4 | 编译 / 测试 / 前端构建 | 命令 | pass | 见 §3 |
| AC5 | 安装器在复制文件前关闭正在运行的应用（含手动双击安装包） | 代码审查 | pass（代码级） | `installer-hooks.nsh`：`taskkill /F /IM voice-smith.exe` + `voicesmith-engine.exe` |
| AC6 | 安装器按 pid 结束引擎树，不误杀其他 Python | 代码审查 | pass（代码级） | 应用写 `data/engine.pid`；hook 读 pid → `taskkill /F /T /PID` |

## 3. 命令证据

| 命令 | 结果 |
|---|---|
| `cargo check --offline` | 通过（退出码 0） |
| `cargo test --lib --offline` | `17 passed; 0 failed` |
| `pnpm build` | `vue-tsc --noEmit` + vite 通过 |

## 4. 未执行

| 项 | 原因 | 替代证据 |
|---|---|---|
| 真实端到端更新演练 | 需要「已安装旧版 + 已发布新版」两套安装包；1.0.1 尚在发布流水线中 | 调用顺序与命令签名由编译验证；NSIS 脚本由 CI 安装器构建验证 |
| 本地 NSIS 打包 | `createUpdaterArtifacts=true` 需签名私钥，本地无密钥 | 交由 `release-all` 的 `installers` job 验证脚本语法 |

## 5. Verdicts

| Verdict | 结果 |
|---|---|
| `spec constraint compliance` / `assessment` | pass |
| `source grounding compliance` / `assessment` | pass（A1–A4） |
| `design-pattern compliance` / `assessment` | pass（Level 1，无新抽象层） |
| `self-healing loop compliance` / `assessment` | pass（1 次编译失败 → 换等价时机，未反复） |
| `engineering judgment compliance` / `assessment` | pass（观察到 `on_before_exit` 不可用 → 采用可编译且时机等价的方案） |
| `production code quality compliance` / `assessment` | pass |
| `human review readiness compliance` / `assessment` | pass |
| `functional-programming compliance` / `assessment` | pass（命令为薄封装，副作用在既有 `stop_engine`） |
| `evidence coverage compliance` / `assessment` | pass（明确未测维度） |
| `change-chain integrity` | pass（`stop_engine` 现有 3 个调用点不变；新增第 4 个调用点） |
| `frontend styling` / `TypeScript context` | 不适用 / pass（`pnpm build` 覆盖类型） |
