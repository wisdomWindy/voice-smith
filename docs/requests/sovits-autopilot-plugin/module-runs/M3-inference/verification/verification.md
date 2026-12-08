# M3-inference Verification

## 验证项

| 项 | 证据 | 结果 |
| --- | --- | --- |
| 长文本切分 | 1430 字真实 E2E 切成 3 段（598/598/234），逐段合成并拼接 | pass |
| 长文本时长 | 最佳候选 203.051s，48kHz，单声道，未削波 | pass |
| 说话人相似度 | 真实长文本候选=0.9059 | pass |
| 自然度 | SQUIM 长音频按 30s 分块；复评分 naturalness=0.7039 | pass |
| 重音/语调 | 长文本 prosody=0.9993；intonation=0.9982，stress=1.0，rhythm=1.0 | pass |
| 参考对比 | 参考相似度=0.8918 | pass |
| 候选排序 | 2 候选；自动选 c2 | pass |
| 报告 | candidates + best_candidate_id + quality + prosody_metrics | pass |

## 真实 E2E 证据

- 长文本 run：`run_mxddeena_9f0ob`，1430 字，复用已有音色 `trained_721068`，6 个分段合成任务全部成功；
- 输出：`C:/Users/yangjianlin/AppData/Local/VoiceSmith/soVITS-autopilot/runs/run_mxddeena_9f0ob/c2.wav`；
- 最佳候选 c2：`speaker_similarity=0.9059`，`prosody=0.9993`；
- SQUIM 长音频分块复评：`PESQ=0.9568`，`STOI=1`，`SI-SDR=16.8102`，`naturalness=0.7039`；
- 短文本真实 E2E：`run_mxdc54yk_1k4zb`，rank=16，最佳 c2，`speaker_similarity=0.9155`，`naturalness=0.7314`。

## 限制

- 逐字词法重音已实现：Wav2Vec2 CTC forced alignment + jieba 词边界；`scoreWordStress` 真实输出 7 个词、2 个 primary。
- 长文本拼接处还未做专门的静音交叉淡化。
