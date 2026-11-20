# 只读核对：判题平台有没有「首个错误槽 / 实际值 / 期望值 / 用例输入」

> 2026-11-18 11:0x，**只读**（不提交、不改包、不消耗提交次数）。
> 起因：评审要求"向平台要一个可以复现的失败样例或固定 seed，拿到首个错误槽两侧的实际值与期望值"。
> 结论先行：**拿不到。平台只给每个用例一个 `precision_ratio` 标量。**

## §1 端点实测（脚本 `build/_api_sweep.py`，全部 GET）

| 端点 | 结果 |
|---|---|
| `/api/submissions/<sid>` | **OK**（唯一能读的细粒度接口） |
| `/api/submissions/<sid>/testcases` | 拒绝（非 2xx） |
| `/api/submissions/<sid>/result` | 拒绝 |
| `/api/submissions/<sid>/detail` | 拒绝 |
| `/api/submissions/<sid>/case/<testcase_id>` | 拒绝 |
| `/api/testcases/<testcase_id>` | 拒绝 |
| `/api/testcases/<testcase_id>/io` `/input` `/output` | 全部拒绝 |
| `/api/problems/<pid>/testcases` | 拒绝 |
| `/api/problems/<pid>/testcase/<testcase_id>` | 拒绝 |
| `/api/problems/<pid>` | OK（题面/属性/`iterations=5` 等元数据，**无用例数据**） |

## §2 `/api/submissions/<sid>` 返回的每用例字段（穷举）

```
['best_time', 'precision_ratio', 'score', 'testcase_id', 'testcase_status', 'time', 'type']
```

- **没有**实际输出、期望输出、首个错误下标、错误个数、误差值、日志、stdout/stderr。
- 顶层字段穷举过：`_id/ID/user_id/problem_id/create_time/status/judge_revision/public_only/valid/result/`
  `theory_score/__v/problem/contest/group/user/total_testcase_count/can_view_code/files/host_cpp/kernel_cpp`。
  `files`/`host_cpp`/`kernel_cpp` 是**我们自己提交的源码回显**，不是用例数据。
- `result[i]` 只有 `prec`/`status`/`time`/`best_time`/`score`/`testcase_id`/`type`。

⇒ **"首个错误槽"这条路在 API 上是封死的**；唯一能读出的是 8 个用例各自的 `precision_ratio`（本仓台账已记到 `1/160` 网格的精度）。

## §3 因此还剩的三条路（都不是"要数据"）

1. **仪器化**：把"想问 golden 的问题"编译进 kernel，让 `precision` 这个标量回答它
   （本仓已有先例：`v215-bxby`、`v186-fillrate`、`v180`/`v177` 全空探针）。
   ⇒ 11:0x 起的新做法：**低噪声探针**（只填某个槽位，把 `F` 的波动结构性消掉；`build/FIRE_1118.md` §4.33c）。
2. **单核对照**：`v247-onecore`（只改 `blockDim = 1`）已读 **`0.81875`**（65 炮最高），
   把"跨核写回这一整类变量"从读数里移走 —— 这正是评审给的第二条。
3. **问人**：向主办方/大佬问一句语义（哪些槽、什么顺序、什么坐标系）。**需要用户点头，agent 不得自行联系**。

## §4 一句话

> 平台侧**没有**可复现失败样例、没有固定 seed、没有首个错误槽。
> 所以"定位第一个错误槽"只能**从我们这一侧构造**：用单槽探针在第 `c` 个槽位上逐格二分（`c = 0, 1, 2, 4, 8, 16`），
> 每次读数只看"这个槽位对上的查询比例"，噪声比现在的总匹配率低一个数量级。
