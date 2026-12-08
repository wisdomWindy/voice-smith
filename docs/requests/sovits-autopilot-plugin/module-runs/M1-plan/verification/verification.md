# M1-plan Verification

## 验证项

| 项 | 证据 | 结果 |
| --- | --- | --- |
| JS 语法 | `node --check` index.js/all lib | pass |
| 单元测试 | `node --test dsh-plugins/sovits-autopilot/test/plan.test.mjs`，4/4 | pass |
| 真实音频探测 | 40s 16kHz mono fixture，duration=40、channels=1、sample_rate=16000 | pass |
| 缺失文件 | 不存在路径返回 `status=skipped`，不抛出 | pass |
| 无 GPU 计划 | `training_feasibility=unsupported`，rank=null，给出 notify 建议 | pass |
| V4 模型发现 | 本机 assets_ready=true；发现 1 个完整 SoVITS+GPT 模型 | pass |
| Host 工具注册 | 安装后 `sovits_autopilot_plan` 调用成功，返回 plan_id/plan_path | pass |
| Plan 持久化 | 写入 `%LOCALAPPDATA%/VoiceSmith/soVITS-autopilot/plans/*.json` | pass |
| 未执行训练/推理 | 代码只读源音频、写 Plan | pass |

## 未验证

- 伴奏/混响精细分类（M1 标记 unknown，符合 spec）；
- 训练/推理执行（M2/M3 范围）；
- 长文本实际合成（M3 范围）。

## 证据

- `node --test` 输出：4 pass / 0 fail；
- `sovits_autopilot_plan` 返回：
  - `plan_id=plan_mxdadrmi_ce1241ba`
  - `status=ready`
  - `duration_sec=40`
  - `assets_ready=true`
  - `training.rank=8`
  - `training.order=[sovits,gpt]`
