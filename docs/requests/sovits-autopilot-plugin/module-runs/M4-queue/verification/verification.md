# M4-queue Verification

## 验证项

| 项 | 证据 | 结果 |
| --- | --- | --- |
| 单批最多 1 个任务 | `sovits_autopilot_batch` 只接受一个 `plan_id`，`max_batch_size=1` | pass |
| AI 优先级 | preview=80 > dub=50；长文本扣分；`priority_reason` 可读 | pass |
| 队列查看 | `sovits_autopilot_queue` 返回 queued/running/stopping | pass |
| 不抢占 | 调度器只启动 pending；运行中任务不被取消 | pass |
| 底模状态 | `sovits_autopilot_models action=status` 返回 s1v3/s2Gv4/vocoder | pass |
| 底模真实下载 | 本地 HTTP 测试：下载、sha256 校验、写目标文件 | pass |
| 下载损坏拒绝 | sha256 不匹配时返回错误，不写目标文件 | pass |

## 4.6GB 公网资产包真实耗时

已从 GitHub Release API 下载完整三片并合并校验：

```text
part01  1,887,436,800 bytes  time=237.555s  speed=7.95 MB/s
part02  1,887,436,800 bytes  time=198.347s  speed=9.52 MB/s
part03    848,712,849 bytes  time= 89.385s  speed=9.50 MB/s
total   4,623,586,449 bytes  time=525.287s  average=8.80 MB/s
```

合并后 SHA256：

```text
32ebcb17ac79f49eef990eccda54ee0c19e502ad5c429ca17b150b49e382784e
```

与 manifest 一致。

结论：当前网络下完整 V4 资产包约 **8 分 45 秒**。

## 证据

- `node --test dsh-plugins/sovits-autopilot/test`：11 pass / 0 fail；
- 下载测试：`download.test.mjs`；
- 真实资产：s1v3 155MB、s2Gv4 769MB、vocoder 57MB；
- 完整包下载与合并校验已完成，临时文件已清理。

## 未验证

- 多任务长时间队列运行；
- 不同网络环境下的下载耗时差异。
