# M1-plan Plan

## 文件

1. `dsh-plugins/sovits-autopilot/package.json`
2. `dsh-plugins/sovits-autopilot/cordis.patch.yml`
3. `dsh-plugins/sovits-autopilot/index.js`
4. `dsh-plugins/sovits-autopilot/lib/audio.mjs`
5. `dsh-plugins/sovits-autopilot/lib/hardware.mjs`
6. `dsh-plugins/sovits-autopilot/lib/models.mjs`
7. `dsh-plugins/sovits-autopilot/lib/plan.mjs`
8. `dsh-plugins/sovits-autopilot/lib/store.mjs`
9. `dsh-plugins/sovits-autopilot/locale/{en,zh}.json`
10. `dsh-plugins/sovits-autopilot/docs/DETAIL.md`
11. `dsh-plugins/sovits-autopilot/icon.svg`
12. `dsh-plugins/sovits-autopilot/test/plan.test.mjs`

## 任务

1. 建包与 patch；`defineTool` 注册 plan/projects/status。
2. 实现 audio probe：ffprobe JSON、silence detect、结论。
3. 实现 hardware probe：nvidia-smi、内存、磁盘、可行性。
4. 实现 models inventory：V4 底模 + 完整模型扫描。
5. 实现 pure buildPlan 与 store。
6. 写 fixture 测试：有效/缺失/无 GPU。
7. 安装 bundle，调用 plan 验证。
8. 更新 state/verification/review。

## 验证

- `node --test dsh-plugins/sovits-autopilot/test/plan.test.mjs`
- `node --check` 所有 JS
- 安装后调用 `sovits_autopilot_plan`
