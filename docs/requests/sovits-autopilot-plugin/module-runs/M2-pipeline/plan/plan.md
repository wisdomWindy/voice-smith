# M2-pipeline Plan

## 文件/任务

1. `lib/api.mjs`：fetch + token + timeout + JSON error。
2. `lib/jobs.mjs`：create/update/get/list/cancel，单 running。
3. `lib/run.mjs`：preprocess/train/publish/synthesize 状态机。
4. `index.js`：`sovits_autopilot_run`、`run_status`、`run_report`、`cancel`；status 兼容 plan/run。
5. VoiceSmith：`TrainingRequest.lora_rank`、`training.py` 动态 rank。
6. `test/pipeline.test.mjs`：mock HTTP server 验证完整顺序与失败/取消。
7. 安装/调用 run（无 API 时验证明确错误）；更新 state/verification/review。

## 验证

- `node --test` all plugin tests；
- mock server 断言 request body 包含 `lora_rank`；
- 无 API 调用返回 `AUT-2001`；
- sidecar 单测/编译通过。
