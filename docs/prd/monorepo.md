# VoiceSmith Monorepo 改造 PRD

| 项目 | 内容 |
| --- | --- |
| 产品 | VoiceSmith（GPT-SoVITS 桌面配音工坊） |
| 形态 | 仓库结构改造（单包 → monorepo） |
| 版本 | PRD v1.0 |
| 日期 | 2026-12-11 |
| 状态 | 已确认决策，待进入技术方案 |
| 关联 | 现有 1.0.4 发布产物、`release-all` / `runtime-channel` 流水线 |

## 0. 已确认决策

| # | 决策 | 对 PRD 的影响 |
| --- | --- | --- |
| 1 | **标准分层**：`apps/desktop`（Vue + `src-tauri`）、`packages/shared`、`packages/dsh-plugins/*`、`services/sidecar`；`vendor/` 与 `scripts/` 留在根 | 目标结构按此固定；引擎源码与发布脚本不包化 |
| 2 | **pnpm workspaces + Turborepo** | 需要 `pnpm-workspace.yaml`、`turbo.json`、CI 缓存；任务编排从根脚本改为 Turbo |
| 3 | **单一版本**：根版本（当前 1.0.4）驱动所有包与发布 | 需要版本同步脚本；`__APP_VERSION__` / 安装包命名 / tag 全部取自根版本 |
| 4 | **一次性搬家**：一个改动全量移动目录并同步改所有引用 | 迁移步骤按单次原子提交设计，每步列全 |
| 5 | 非目标：不改功能、不改 Rust 逻辑（路径除外）、不改 Python 代码、不改发布产物格式 | 验收只看「结构与链路等价」 |

## 1. 背景

当前仓库是**单包结构**：前端源码在 `src/`，Rust 壳在 `src-tauri/`，Python 服务在 `sidecar/`，DSH 插件在 `dsh-plugins/`，引擎源码快照在 `vendors/…`，构建与发布脚本在 `scripts/`，全部共享一个根 `package.json` 和一套相对路径假设。

具体问题：

1. **职责边界只靠目录约定**：根 `package.json` 同时装着应用依赖（vue/pinia/@tauri-apps/*）和仓库工具（typescript/vite/`@tauri-apps/cli`），无法区分「应用运行时依赖」和「仓库开发依赖」。
2. **没有依赖图**：DSH 插件是独立包（`@local/sovits-autopilot`），却和应用共享同一份 `node_modules` 语义；无法表达「谁依赖谁」。
3. **路径硬编码散落各处**：Tauri 配置、Rust 的 `project_root()`、`stage-engine.mjs`、`.cargo` 配置、5 个 CI/release 工作流都写死了根目录相对路径（详见 §2.2），任何目录调整都要全仓同步。
4. **构建没有缓存与增量**：`pnpm build` 每次全量跑 `vue-tsc + vite`；多包后无法只构建受影响的包。

改造目标：把「应用 / 共享契约 / 插件 / 服务」拆成可独立构建、可声明依赖的工作区包，用 Turbo 编排任务；**发布产物、升级路径、运行时渠道完全不变**。

## 2. 现状基线

### 2.1 目录与体量

| 目录 | 内容 | 体量 |
| --- | --- | --- |
| `src/` | Vue 应用源码（views/components/lib/stores） | 小 |
| `src-tauri/` | Rust 壳（`lib.rs` 约 1700 行）、`tauri.conf.json`、icons、resources、`windows/installer-hooks.nsh` | 1 MB |
| `sidecar/` | Python 服务（`app.py` 76 KB 等）、`requirements*.txt`、`7zr.exe`、`.venv`（本地） | 7.5 GB（含 venv） |
| `dsh-plugins/sovits-autopilot/` | DSH 插件包（`@local/sovits-autopilot`，纯 JS + vendor/jieba） | 37 MB |
| `vendor/GPT-SoVITS/` | 引擎源码快照（不含权重） | 49 MB |
| `scripts/` | 打包/发布/自检脚本（`stage-engine.mjs`、`build-*.ps1`、`publish-release.ps1` 等） | 小 |
| `docs/` | PRD、requests、release 文档 | 5 MB |

### 2.2 路径耦合清单（改造必须逐项处理）

| # | 位置 | 现状 | 目标 |
| --- | --- | --- | --- |
| P1 | `src-tauri/tauri.conf.json` → `build.frontendDist` | `../dist` | 保持（`apps/desktop/dist`） |
| P2 | 同上 → `bundle.resources` | `"../sidecar/7zr.exe": "7zr.exe"` | `"../../../services/sidecar/7zr.exe"` |
| P3 | 同上 → `beforeDevCommand` / `beforeBuildCommand` | `pnpm stage:engine && pnpm dev` / `... build` | 改走工作区根脚本：`pnpm -w run stage:engine && pnpm dev`（同 build） |
| P4 | 根 `.cargo/config.toml` | `target-dir = ".cache/tauri-target"` | 保留在根；需验证从 `apps/desktop` 运行 cargo 时仍解析到根 `.cache` |
| P5 | `src-tauri/src/lib.rs::project_root()` | `CARGO_MANIFEST_DIR` 的父目录（= 仓库根），dev 下用于定位 `sidecar/`、`vendor/`、`data/` | 改为 `workspace_root()`：向上查找 `pnpm-workspace.yaml`，找不到再回退到三级父目录；**release 路径不变**（仍用 exe 目录） |
| P6 | `lib.rs` dev 路径 | `sidecar/.venv`、`sidecar/app.py`、`vendor/GPT-SoVITS`、`sidecar/voicesmith-engine` | 分别改为 `services/sidecar/...`、`vendor/GPT-SoVITS`（vendor 不动） |
| P7 | `scripts/stage-engine.mjs` | `sourceRoot = repoRoot/vendor/GPT-SoVITS`；`resourceRoot = repoRoot/src-tauri/resources` | `resourceRoot = repoRoot/apps/desktop/src-tauri/resources`（`scripts/` 仍在根，repoRoot 计算不变） |
| P8 | `vite.config.ts` | 从**本地** `package.json` 读 version 注入 `__APP_VERSION__` | 改为读**工作区根** `package.json`（单版本真源），否则应用版本会与发布版本脱节 |
| P9 | `tsconfig.json` | `include: ["src/**/*"]`，根级 | 迁到 `apps/desktop/tsconfig.json`，`include` 不变；新增 `tsconfig.base.json` 供各包 extends |
| P10 | `.gitignore` | `src-tauri/target/`、`sidecar/.venv/`、`dist`、`dist-assets/`、`.cache/` 等 | 按新路径更新（`apps/desktop/src-tauri/target/`、`services/sidecar/.venv/` 等），新增 `.turbo/` |
| P11 | `.github/workflows/ci.yml` | `vendor/...`、`python -m compileall -q sidecar`、`--manifest-path src-tauri/Cargo.toml` | 路径改为 `services/sidecar`、`apps/desktop/src-tauri/Cargo.toml` |
| P12 | `release-all.yml` | `working-directory: sidecar`、`sidecar/requirements*.txt`、`sidecar/dist/...`、`.cache/tauri-target/...` | `services/sidecar/...`；`.cache/tauri-target` 需实测确认不变 |
| P13 | `release.yml` | `.cache/tauri-target/release/bundle/...` 复制安装包 | 同上（目标目录若变则同步） |
| P14 | `macos-runtime.yml` | `working-directory: sidecar`、`sidecar/dist/voicesmith-engine` | `services/sidecar/...` |
| P15 | `scripts/build-*.ps1`、`publish-release.ps1` | 直接引用 `sidecar/`、`src-tauri/`、`vendor/` | 逐一改为新路径 |
| P16 | `package.json`（根） | 应用依赖 + 开发依赖混装、脚本 `dev/build/tauri` | 拆分为根（turbo/typescript + 编排脚本）与 `apps/desktop`（应用依赖 + `dev/build/tauri`） |
| P17 | `dsh-plugins/sovits-autopilot/package.json` | `@local/sovits-autopilot`，无 scripts | 迁到 `packages/dsh-plugins/sovits-autopilot`，保持包名与内容 |

### 2.3 发布链路依赖（改造后必须保持等价）

| 工作流 | 触发 | 关键假设 |
| --- | --- | --- |
| `ci.yml` | push / PR | 路径 `vendor/`、`sidecar/`、`src-tauri/` |
| `release.yml` | tag `v*` / 手动 | 从 `.cache/tauri-target/release/bundle` 收集安装包 |
| `release-all.yml` | 手动（版本号） | 从源码构建 installers + runtime，`working-directory: sidecar` |
| `release-packs.yml` | 手动（自托管 runner） | 调 `scripts/publish-release.ps1` |
| `macos-runtime.yml` | 手动 | `working-directory: sidecar`，`sidecar/dist/voicesmith-engine` |
| `runtime-channel.yml` | 手动 | 只下载/上传 release 资产，**无本地路径依赖** |

## 3. 目标结构

```text
voice-smith/
├── apps/
│   └── desktop/                 # 桌面应用（前端 + Tauri 壳）
│       ├── index.html
│       ├── src/                 # Vue 源码（原 src/）
│       ├── public/
│       ├── vite.config.ts
│       ├── tsconfig.json
│       ├── package.json         # name: @voicesmith/desktop；依赖 vue/pinia/@tauri-apps/*
│       └── src-tauri/           # 原 src-tauri/（Rust、tauri.conf.json、icons、resources、windows）
├── packages/
│   ├── shared/                  # 跨包共享的契约与常量（见 §4.3）
│   │   ├── package.json         # name: @voicesmith/shared
│   │   └── src/
│   └── dsh-plugins/
│       └── sovits-autopilot/    # 原 dsh-plugins/sovits-autopilot（包名不变）
├── services/
│   └── sidecar/                 # 原 sidecar/（Python、requirements、7zr.exe；.venv 本地忽略）
├── vendor/                      # 引擎源码快照（不包化）
├── scripts/                     # 构建/发布脚本（不包化）
├── docs/                        # PRD、requests、release
├── .github/workflows/
├── .cargo/config.toml           # 保留在根
├── pnpm-workspace.yaml          # 新增
├── turbo.json                   # 新增
├── tsconfig.base.json           # 新增（可选，供包 extends）
├── package.json                 # 根：private、version=1.0.4、turbo/typescript + 编排脚本
└── PRD.md / README.md
```

## 4. 包职责与依赖规则

### 4.1 包清单

| 包 | 路径 | 类型 | 职责 |
| --- | --- | --- | --- |
| `@voicesmith/desktop` | `apps/desktop` | 私有应用 | Vue 界面 + Tauri 壳；唯一产出安装包 |
| `@voicesmith/shared` | `packages/shared` | 私有库 | 跨包共享的 TS 契约与常量 |
| `@local/sovits-autopilot` | `packages/dsh-plugins/sovits-autopilot` | 私有插件 | DSH 插件，包名与内容不变 |
| sidecar | `services/sidecar` | Python 服务 | 推理/训练/预处理 HTTP 服务；不在 JS 工作区图内 |
| vendor | `vendor/GPT-SoVITS` | 源码快照 | 引擎源码，由 `stage:engine` 复制进安装包 |

### 4.2 依赖规则

```text
apps/desktop ──► packages/shared          （允许）
packages/dsh-plugins/* ──► packages/shared（允许，若真实需要）
packages/shared ──✗──► apps/* / plugins/* （禁止：shared 不得反向依赖）
apps/desktop ──✗──► plugins 私有代码       （禁止）
plugins ──✗──► apps/desktop                （禁止）
sidecar（Python）──✗──► 任何 JS 包          （禁止）
```

### 4.3 `packages/shared` 的首版内容（需评审确认）

只放**真实被 ≥2 个包引用**的稳定契约。首版候选：

- 发布渠道常量：`RUNTIME_CHANNEL_TAG` / 清单 URL 构造（`apps/desktop` 使用；插件将来若需要下载资源可复用）。
- 应用与 sidecar 之间的 IPC/HTTP 契约类型（当前分散在 `src/lib/engine.ts` 的 type 定义中）。

> 若评审认为首版只有单一消费者，`packages/shared` 可先建空包（仅 `package.json` + `src/index.ts` 导出占位），**不强行制造共享代码**；把 `release.ts` 留在 `apps/desktop/src/lib/` 也符合规则。此点列入 §14 开放问题。

## 5. 工具链（pnpm workspaces + Turborepo）

### 5.1 工作区

```yaml
# pnpm-workspace.yaml
packages:
  - apps/*
  - packages/*
  - packages/dsh-plugins/*
```

- 根 `package.json`：`private: true`、`version: 1.0.4`、`devDependencies: { turbo, typescript }`，脚本仅编排与发布辅助。
- `apps/desktop/package.json`：`@voicesmith/desktop`，依赖 vue / pinia / vue-router / @tauri-apps/*，脚本 `dev` / `build` / `typecheck` / `tauri`。
- 根脚本（示例）：`dev` = `turbo run dev --filter=@voicesmith/desktop`；`build` = `turbo run build`；`tauri` = `pnpm --filter @voicesmith/desktop tauri`。

### 5.2 Turbo 任务

| 任务 | 包 | 配置 |
| --- | --- | --- |
| `build` | desktop | `dependsOn: ["^build"]`，`outputs: ["dist/**"]` |
| `typecheck` | desktop | `dependsOn: ["^build"]`，无输出 |
| `dev` | desktop | `cache: false`、`persistent: true` |
| `stage:engine` | 根（非包） | 保留为根脚本；Turbo 不接管（输入 `vendor/**`、输出 `apps/desktop/src-tauri/resources/upstream/**`） |

- 缓存目录 `.turbo/` 加入 `.gitignore`。
- CI 增加 Turbo 缓存步骤（`actions/cache` 缓存 `.turbo` 与 `node_modules/.cache`）；首版可先只开本地缓存，远端缓存列入后续优化。
- 插件当前无 build/test 脚本，首版不强行造任务；若后续加 `node --test`，在 turbo 中补 `test` 任务。

### 5.3 Tauri 与 Turbo 的边界

Tauri 构建（`pnpm tauri build`）**不纳入 Turbo 任务图**：它依赖 cargo、NSIS 与签名密钥，产物在 `.cache/tauri-target`，与 JS 任务缓存语义不同。根脚本 `build:app` 继续直接调用 Tauri CLI，发布工作流保持不变。

## 6. 版本策略（单一版本）

- **唯一真源**：根 `package.json` 的 `version`（当前 1.0.4）。
- 新增 `scripts/sync-version.mjs`：把根版本写入
  1. `src-tauri/tauri.conf.json` → `version`
  2. `src-tauri/Cargo.toml` → `[package] version`
  3. `apps/desktop/package.json` → `version`（仅供展示，非真源）
  4. 可选：`Cargo.lock` 的 `voice-smith` 包版本（`cargo check` 会自动同步）
- `vite.config.ts` 的 `__APP_VERSION__` 必须读**根** `package.json`（P8）。
- 发布工作流仍从根版本生成 tag/安装包命名；`latest.json` 协议不变。
- 各包不单独发版；`@voicesmith/shared`、`@local/sovits-autopilot` 的 `version` 与根保持一致（脚本同步）。

## 7. 路径适配清单

见 §2.2 的 P1–P17，作为实施阶段的 checklist；每项必须改完并在验收中 grep 确认。

**额外注意**：

1. `lib.rs::project_root()` 在 **release** 下被 `install_root()` 的 debug 分支使用，release 分支用 `current_exe()` 的父目录；改造只影响 dev，必须保证 release 行为字节级不变。
2. `.cargo/config.toml` 的 `target-dir` 是否仍落在仓库根 `.cache`，取决于 cargo 解析相对路径的基准目录（cargo 配置文件中相对路径相对于 `config.toml` 所在 `.cargo` 目录的父目录）。实施时用 `cargo metadata --format-version 1` 验证 `target_directory`，若不符合则改为根 `package.json` 显式传 `CARGO_TARGET_DIR`。
3. `stage-engine.mjs` 的目标目录 `apps/desktop/src-tauri/resources/upstream/` 必须仍被 `tauri.conf.json` 的 `resources` 收录（`"resources/upstream/": "upstream/"` 不变）。

## 8. 发布流水线影响

| 工作流 | 需要改 | 不变 |
| --- | --- | --- |
| `ci.yml` | 路径：`sidecar` → `services/sidecar`；`src-tauri` → `apps/desktop/src-tauri` | 检查项与顺序 |
| `release-all.yml` | `working-directory`、`requirements` 路径、`sidecar/dist` 路径 | 产物名、`latest.json` 生成、`finalize` 校验 |
| `release.yml` | 安装包收集路径（取决于 `.cache/tauri-target` 是否变化） | release 正文与流程 |
| `macos-runtime.yml` | `working-directory`、冻结引擎产物路径 | 产物名 |
| `release-packs.yml` | 仅 `publish-release.ps1` 内部路径 | 触发方式 |
| `runtime-channel.yml` | 无 | 全部 |

**硬性要求**：改造后 `release-all` 必须能对同一版本产出与 1.0.4 **同名、同结构**的资产集合（安装包、`.sig`、`.app.tar.gz`、runtime 清单与分片）；`latest.json` 的 `platforms` 键与 URL 格式不变。

## 9. 迁移步骤（一次性搬家）

按顺序执行，最后**一个原子提交**（或少数几个可独立回滚的提交），禁止中途推送半成品：

1. **建骨架**：`pnpm-workspace.yaml`、`turbo.json`、根 `package.json`（拆依赖）、`tsconfig.base.json`、`.gitignore` 更新。
2. **移动目录**（`git mv` 保留历史）：
   - `src/`、`index.html`、`public/`、`vite.config.ts`、`tsconfig*.json` → `apps/desktop/`
   - `src-tauri/` → `apps/desktop/src-tauri/`
   - `sidecar/` → `services/sidecar/`
   - `dsh-plugins/sovits-autopilot/` → `packages/dsh-plugins/sovits-autopilot/`
3. **改 tauri.conf**：`resources` 路径（P2）、`beforeDev/BuildCommand`（P3）、确认 `frontendDist`。
4. **改 Rust**：`workspace_root()` + dev 路径（P5/P6），补单测（`workspace_root` 能在 repo 内正确解析、在缺失标记时回退）。
5. **改 Vite/TS**：`__APP_VERSION__` 读根版本（P8）；tsconfig 迁移（P9）。
6. **改脚本**：`stage-engine.mjs`（P7）、`build-*.ps1`、`publish-release.ps1`（P15）。
7. **改 CI/发布工作流**（P11–P14）。
8. **改文档**：`README.md`、`docs/**` 中指向旧路径的引用（仅路径，不改内容语义）。
9. **全链路验证**（见 §10），通过后再合并/发布。

## 10. 验收标准

| ID | 标准 | 验证方式 |
| --- | --- | --- |
| AC1 | 工作区安装成功：根执行 `pnpm install`，各包 `node_modules` 正确软链，`pnpm ls -r --depth -1` 列出 3 个包 | 命令输出 |
| AC2 | `pnpm turbo run build` 成功；二次执行命中缓存（`FULL TURBO`） | 命令输出前后对比 |
| AC3 | `pnpm --filter @voicesmith/desktop typecheck` 通过（等价原 `vue-tsc --noEmit`） | 退出码 0 |
| AC4 | `cargo check --manifest-path apps/desktop/src-tauri/Cargo.toml` 与 `cargo test --lib` 通过，且 `workspace_root()` 新单测通过 | 命令输出 |
| AC5 | `cargo metadata` 的 `target_directory` 仍在仓库根 `.cache/tauri-target`（或已显式设置） | 命令输出 |
| AC6 | 开发启动冒烟：`pnpm tauri dev` 能起窗口、托盘、右键菜单；引擎能按新路径找到 `services/sidecar/app.py` 与 `.venv` | 人工冒烟 |
| AC7 | 安装包构建：`pnpm tauri build --bundles nsis` 产出安装包（本地有签名密钥时），且安装包内 `7zr.exe`、`upstream/` 均存在 | 产物检查 |
| AC8 | 发布链路静态校验：全仓 grep 无旧路径残留（`../sidecar`、`src-tauri/resources` 旧引用、`sidecar/requirements`、`dsh-plugins/sovits-autopilot` 旧路径） | `rg` 输出为空 |
| AC9 | 版本一致：根、`tauri.conf.json`、`Cargo.toml`、`apps/desktop/package.json` 均为 1.0.4；`sync-version.mjs` 幂等 | 脚本二次运行无 diff |
| AC10 | 文档与注释中的路径引用已更新（`README`、`docs/release/*`、脚本头注释） | 抽查 + grep |

## 11. 风险

| 风险 | 影响 | 缓解 |
| --- | --- | --- |
| 路径遗漏 | dev 能跑、CI 发布失败（或反之） | P1–P17 逐项 checklist + AC8 全仓 grep + 一次 release-all 干跑（可用 1.0.5-rc 临时版本，不发布） |
| `git mv` 大范围重命名 | review 噪声大、历史追溯困难 | 用 `git mv` 保留历史；提交说明列出目录映射；必要时分 2–3 个提交（骨架 / 迁移 / 路径适配） |
| cargo target-dir 解析变化 | 安装包收集路径错、CI 找不到产物 | AC5 显式验证；必要时改用 `CARGO_TARGET_DIR` 环境变量 |
| Turbo 缓存与 Tauri 产物脱节 | 误以为缓存了安装包 | 明确 Tauri 不在 Turbo 图内；根脚本注释说明 |
| `__APP_VERSION__` 取错版本 | 应用显示/更新比较错误 | AC9 + 手动检查设置页版本号 |
| `.venv` / `node_modules` 路径变化 | 本地开发首次需重装 | 迁移说明里写清「重装依赖」步骤 |
| Rust dev 路径改动影响 release | 生产路径回归 | `install_root()` release 分支保持；补单测覆盖 debug/release 分支选择逻辑（不依赖真实 exe 路径） |

## 12. 非目标

- 不改任何用户可见功能、UI、文案。
- 不改 Rust 业务逻辑（仅路径解析与单测）。
- 不改 Python 业务代码（仅目录与 requirements 路径引用）。
- 不改发布产物格式、版本号、`latest.json` 协议、`v5-runtime` / `v5-assets` 渠道。
- 不拆包发布到 npm，不引入 Nx。
- 不动 `vendor/GPT-SoVITS` 内容。

## 13. 里程碑

| 里程碑 | 内容 | 出口条件 |
| --- | --- | --- |
| M1 骨架与路径适配 | §9 步骤 1–6 | AC1–AC6 通过 |
| M2 CI 与发布链路 | §9 步骤 7 | AC7–AC8 通过 |
| M3 验收与文档 | §9 步骤 8–9 | AC9–AC10 通过，可发布 1.0.5 |

## 14. 开放问题

| # | 问题 | 建议 |
| --- | --- | --- |
| Q1 | `packages/shared` 首版放什么？是否可先为空包 | **已决议（2026-12-11）**：保留包，只放发布渠道常量与清单 URL 构造；若 1.0.5 前仍只有 `apps/desktop` 一个消费者则降级回应用内。详见 `docs/requests/monorepo-migration/design/shared-package-decision.md` |
| Q2 | 是否在 CI 开 Turbo 远端缓存 | 首版只开本地缓存；多包后再评估 |
| Q3 | `dsh-plugins` 是否需要独立发布流程 | 本期不需要，仅纳入工作区 |
| Q4 | 是否把 `services/sidecar` 也纳入 Turbo 任务图（如 `compileall`、`pytest`） | 可加 `test:sidecar` 根脚本；Turbo 不管 Python |
| Q5 | 迁移是否分多个 PR 提交 | 一次性搬家已确认；建议同分支 3 个提交（骨架 / 移动 / 适配），整体一起合并 |
