import io, os

pkg = 'v449-aicnodef'
p = os.path.join('ops', 'radius', pkg, 'NOTES.md')
verdict = """**Runtime Error**（sid `6b013c4185ad43bbe050a311`，14:37:51）。

本包是 cube 探针的**最小决定性对照**：AIV 侧**只跑真实计算**（`KernelRadius::Process()`，一句探针都不调），
AIC 侧跑完整的 `AicBody`（`DataCopy(nd2nz)` → `LoadData` → `LoadDataWithTranspose` → `Mmad 64×64×16` → `Fixpipe<int8>`）。

| 炮 | AIV 侧 | AIC 侧 | 台面 |
|---|---|---|---|
| v442-mixonly | 真实计算 | **函数第一句 `return;`** | **8/8 Pass** |
| v444-aiconly | 真实计算 | 2 句 `__gm__` 标量 store | Runtime Error |
| v448-aicexport4 | 真实计算 + 4096 次 workspace 标量写 | DMA + cube 全链 | Runtime Error |
| **v449（本包）** | **真实计算（无任何探针）** | **DMA + cube 全链** | **Runtime Error** |

⇒ **本轮最重要的一条**：v448 的两个可疑变量里，**AIV 那 4096 次标量 `SetValue` 已被排除**（v449 一句都没有，照样 RE）。
⇒ 崩溃由 **AIC 臂里"有活"** 引起：v444（两句标量 store）与 v449（DMA + cube 链）**两种完全不同的负载都崩**
  ⇒ 解释收敛为两支：
  1. 这台机器 / 这个 aclnn op 上 **MIX 的 AIC 臂只要真执行就不可用**（AIC 臂要么根本没被调度、要么跑在没配好 L1/L0 的上下文里）；
  2. 我们手工指定的 `TPosition::A1/B1/A2/B2/CO1` 偏移与框架预留冲突（本内核是纯向量核，从没用过 L1/L0，
     因此**没有任何先前证据**说明这些偏移在这个 op 上是合法的）。
⇒ **不再盲发**：在平台上把 `AicBody` 按 4 级梯度二分，最少还要 3 发、且每发只能回答"哪一级崩"，
  拿不到任何错误码。**改在 devlab（真机）上一次跑完** —— 那边有 `aclrtSynchronizeStream` 错误码与 CANN 日志。
⇒ 结论：**cube 线暂停，等真机**；本包留作"v448 的 AIV 变量已排除"的证据。
"""
s = io.open(p, encoding='utf-8').read()
if '## 5. 台面结果' in s:
    s = s.split('## 5. 台面结果')[0].rstrip() + '\n\n## 5. 台面结果\n\n' + verdict
else:
    s = s.rstrip() + '\n\n## 5. 台面结果\n\n' + verdict
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('NOTES patched', pkg)

# v448 NOTES: record that its AIV variable is now excluded
p8 = os.path.join('ops', 'radius', 'v448-aicexport4', 'NOTES.md')
s8 = io.open(p8, encoding='utf-8').read()
tail = ('\n### 5.1 后续：AIV 变量已被 `v449` 排除\n\n'
        '`v449-aicnodef` 去掉 AIV 侧全部探针（4096 次 `SetValue` 与 gate 判定），**仍然 Runtime Error**\n'
        '⇒ v448 的 (b) 变量不是病灶，崩在 **AIC 臂自己**。见 `v449-aicnodef/NOTES.md` §5。\n')
if 'AIV 变量已被' not in s8:
    io.open(p8, 'w', encoding='utf-8', newline='\n').write(s8.rstrip() + '\n' + tail)
    print('v448 NOTES appended')
