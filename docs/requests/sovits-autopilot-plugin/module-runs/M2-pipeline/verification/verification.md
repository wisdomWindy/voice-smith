# M2-pipeline Verification

## 验证项

| 项 | 证据 | 结果 |
| --- | --- | --- |
| JS 语法 | `node --check` api/jobs/run/index | pass |
| Pipeline mock | health → preprocess task → training → publish → synthesis | pass |
| 动态 rank | mock/真实请求 `lora_rank=16` | pass |
| 失败路径 | training failed 后不调用 synthesis，run=failed | pass |
| 真实预处理 | 使用 `/api/v1/tasks` 后台任务，长任务不再断连 | pass |
| 真实训练 | `train_bee11738e6d3`，S2 LoRA rank=16，status=succeeded | pass |
| 真实产物 | `models/autopilot_yk_1k4zb_38e6d3/..._e4_s400_l16.pth` | pass |
| 已有模型复用 | `run_mxdd7xx4_gwb7l`，相似度 0.9363，`reuse_existing`，未重新训练 | pass |
| 参考裁剪 | `auto_clip`，94.5s 起、5.5s | pass |
| 自适应清洗 | `cleanupDecision` 输出 separate/dereverb/deecho_agg | pass |

## 未验证

- 队列/底模下载的长时间真实运行；
- 1000 字以上长文本真实 E2E；
- ffmpeg 修复后的完整新训练 E2E 报告字段（同产物已复评）。

## 证据

- `node --test dsh-plugins/sovits-autopilot/test`：11 pass / 0 fail；
- 新训练：`train_bee11738e6d3`；复用：`run_mxdd7xx4_gwb7l`；
- 真实推理：`job_70ad0780cc26`，speaker_similarity=0.8315，naturalness=0.7285。
