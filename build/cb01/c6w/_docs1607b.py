# -*- coding: utf-8 -*-
import hashlib, io
R = r"D:\cann_gcc_2026_mfg"
N = R + r"\ops\radius\v1607-rowvec\NOTES.md"
V = R + r"\build\cb01\c6w\V1607.md"

SEC_N = '''

### 10.7 🔴 红点定案（lead 第 7 轮三步法跑完）——**盲点第 17 类：本地 shim 缺原语**

**第 1 步（照抄 `v1231` 的独立量 `gall` + `uint32_t` 下标）：仍红。**
现在本包写点与 `v1231-idrow` **逐字同形**：
`LocalTensor<int32_t> gall(VECCALC, oD2, 256u); Adds(gall, sel, nbase, nhx); … Cast(sk.u1[t], gall[(uint32_t)done], CAST_NONE, m4);`
`Duplicate(qi32, qi, m4); Cast(sk.u0[t], qi32, …)`（`qi32` 复用 `d2` 区尾部 64 B）。**B/golden TU 依旧 `no matching function`。**

**第 2 步（B TU 的 shim 到底有什么）：探到了，答案很不客气 ——**
`build/research/2dtile/_suite_pc/_tu_v1607-rowvec_B.cpp` L248/L253 的候选列表只到
`Cast(LocalTensor<float>, const LocalTensor<half>&, …)` 与 `Cast(LocalTensor<half>, const LocalTensor<float>&, …)`
⇒ **那份 shim 里根本没有 int64 目的地的 `Cast`，连 `int64←int32` 都没有**，报错原文：
`no known conversion for argument 1 from 'LocalTensor<long long int>' to 'LocalTensor<float>'`。
**⇒ 这不是我的形态问题，是 shim 的原语缺口。** `v809` 判题 8/8 Pass 是这条路径在**平台**上的唯一依据
（`AGENTS §0.8.1`：`Cast(int64←int32)` 可用、`Duplicate<int64_t>` 不可用）。

**第 3 步（半个包的记账，写死备用，别再重算）**
若最终只能到「平台先例 + 本地红」或平台也不通，则：
- `o1`（压实表）必须宽写；
- `o0` 每行是**常量 `qi`**（`v940` L1376/L1377 两个独立平面、L2025 `o1 = o0 + m·k`）⇒ 可退回**每查询 `k` 次标量 GM 存**，
  即 `⑥` 272 里的一半（136）；**`④` 118.4 仍净赚** ⇒ **仍为正、方向不变，值是「半个 `+3.85`」**，不是 0。

**⚠️ 但注意一条：`④` 的收益与写端是绑定的。** 若 `o0`/`o1` 都退回逐命中标量 `RadiusPut2`，那 `g` 仍要逐命中取出
（`gall.GetValue(r)` 16 次），**`④` 的 118.4 一分不省** ⇒ 「半个包」只有在 **`o1` 宽写成立**时才有 `−118.4`。
⇒ 结论：**本包的全部价值押在 `Cast(int64←int32)` 上**，`v809` 是唯一依据。这一点必须让发炮的人看见。

**本包状态（按纪律 2 写死）**：**已建、未发、门禁红（仅 B/golden TU 的 shim 缺 int64 `Cast`）、A 配置与 `prefire` 绿、依据 `v809` 判题 8/8。**
'''
SEC_V = '''

---

## 七、第 7 轮三步法的结果（**追加**）

**第 1 步：照抄 `v1231` 形态 + `uint32_t` 下标 ⇒ 仍红。** 本包写点现在与 `v1231-idrow` 逐字同形
（独立 `gall` 量 + `gall[(uint32_t)done]` + `qi32` 独立 64 B），B/golden TU 仍 `no matching function`。

**第 2 步：摸到了 B TU 的 shim 真面目 —— 它只有 `float↔half` 两种 `Cast`。**
`_tu_v1607-rowvec_B.cpp` L248/L253 是全部候选，报错原文：
`no known conversion for argument 1 from 'LocalTensor<long long int>' to 'LocalTensor<float>'`
⇒ **本地 shim 没有任何 int64 目的地的 `Cast`**，包括 `int64←int32`。**⇒ 盲点第 17 类坐实：不是我写错，是 shim 缺原语。**

**第 3 步：不需要改设计，但要把话说死。**
平台依据 = `v809` 判题 8/8 Pass（`AGENTS §0.8.1`：`Cast(int64←int32)` 可用、`Duplicate<int64_t>` 不可用）。
**「半个包」的正确边界**：`o0`（每行常量 `qi`）可退回逐查询标量存（省 136/272），但 **`o1` 必须宽写**；
若两列都退回标量 `RadiusPut2`，则 `g` 仍逐命中取出 ⇒ **`④` 的 118.4 一分不省、本包价值归零**。
⇒ **本包的全部收益押在 `Cast(int64←int32)` 这一条 API 上，`v809` 是唯一依据。**

**最终状态**：`ops/radius/v1607-rowvec/` = **已建、未发、门禁红（仅 B/golden TU 的 shim 缺 int64 `Cast`）、
A 配置编过、`_prefire_check` 0 err/0 warn、执行计数与 `bn=40` 的机制读数**（按纪律）**未采集**。
发与不发留给发炮那一刻。
'''

for path, sec, mark in ((N, SEC_N, '### 10.7'), (V, SEC_V, '## 七、第 7 轮')):
    t = io.open(path, encoding='utf-8', newline='').read()
    assert '\r' not in t
    if mark in t:
        print("skip (已有):", path)
        continue
    io.open(path, 'w', encoding='utf-8', newline='\n').write(t + sec)
    b = io.open(path, 'rb').read()
    print("%-46s %6d B  CRLF=%d  md5=%s" % (path.split('\\')[-2] + '/' + path.split('\\')[-1], len(b), b.count(b'\r\n'), hashlib.md5(b).hexdigest().upper()))
print("RESULT: DOCS OK")
