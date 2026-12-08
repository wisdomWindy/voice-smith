# M2-pipeline Spec

## 目标

`run` 工具把已保存的 M1 Plan 交给 VoiceSmith sidecar 执行：

```text
Plan -> datasets/preprocess -> trainings -> publish voice -> syntheses -> run report
```

## 行为

1. 读取 Plan；拒绝 `rejected/unsupported/blocked_assets`。
2. 调用 VoiceSmith `/health`，确认 `assets_ready=true`、引擎非 mock。
3. 调用 `/api/v1/datasets/preprocess`，传入 Plan sources；轮询阶段由阻塞 HTTP 请求内部完成。
4. 调用 `/api/v1/trainings`，传入 Plan 的 `s2_epochs`、`gpt_epochs`、`lora_rank`。
5. 轮询 training 状态；支持 cancel（调用 `/trainings/{id}/cancel`）。
6. 成功后调用 `/trainings/{id}/publish` 注册 voice。
7. 调用 `/api/v1/syntheses`，输入 Plan text 和 inference 默认参数；轮询到完成。
8. 保存 run 状态和 report 到插件工作区。
9. 单实例串行，不抢占。

## 动态 rank

VoiceSmith 的训练请求新增 `lora_rank`，由 Plan 提供；`s2_train_v3_lora.py` 的配置使用该值。M2 允许 8/16/32/64/128，服务端限制在 1–256。

## 错误

- 未配置 API → `AUT-2001`；
- 引擎未就绪 → `AUT-2002`；
- 前置/训练/推理失败 → 保留阶段、错误和 sidecar 响应；
- 取消 → `cancelled`，不产生半截 report。

## 验收

- mock API 测试完整调用顺序、轮询、发布、推理；
- 训练失败时 run=failed 且 report 有 error；
- cancel 后不再发起后续阶段；
- `lora_rank` 正确传给 training request；
- 真实 sidecar health 至少可检查（无 API 时返回明确错误）。

## 非目标

- 评分与 Top3（M3）；
- 队列优先级/底模下载（M4）；
- 长文本多段（M3；M2 先交给 sidecar cut1）。
