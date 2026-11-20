# -*- coding: utf-8 -*-
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
Q = r'D:\cann_gcc_2026_mfg\ops\radius\v327-vecgate3\NOTES.md'
t = io.open(Q, 'rb').read().decode('utf-8')
assert '\r' not in t
add = '''
### 8.8 第二处自己抓住的语义自伤：`tt` 不能当逐点过滤器（由子代理 f2 构造性证明）

原代码的标量臂里有一行 `if (tt.GetValue(jj) <= 0.0f) continue;`（想用指示向量把开门块内 63/64 的点再剪掉）。
**这是错的**：`tt` 是块内所有查询**共用**的临时平面，每条查询算完就覆盖一次 ⇒ 扫完只剩"最后一条未满查询"的指示向量。
对其它查询，"该点指示 = 0" 与 "该点不是本查询的命中" **无关** ⇒ 真命中被判掉 ⇒ WA。

**证据（f2-fp16gate，本地 CPU 桩，未碰真机、未改本包）**：
4 条 fp32 `!seg` 用例（n = 2000…4096，m = 12…40，k = 4…32）与出厂基线 `v325` 对拍 ——
`f32-d3-k4` 74 / `f32-d3-k8-ign1` 196 / `f32-d2-k16` 327 / `f32-d3-k32-m40` 1291 个 token 不同；
**只删这一行** ⇒ 4/4 与基线**逐字节相同**，归因唯一。复算：`python -B build/research/fp16gate/fp32_probe.py`。

**修法**：删掉该过滤器（本包已删）。代价是开门块内 64 点全做精确复核 ——
门的价值是"跳过 ~90% 的 64 点块"，而这层细过滤最多再省 2×，**不值得为它冒一发 WA**。

**纪律**：块内复用的临时平面（`tt`/`d2`）在扫描循环结束后**只对最后一次迭代有效**，
任何"跨查询使用"都是错的。若确实想要逐点细过滤，唯一正确的做法是把复核搬进**该查询自己的迭代里**
（那样每条查询要一次 `V_S`/`S_V` 排空，代价见 §8.1 的 C4）。
'''
t = t.rstrip('\n') + '\n' + add
io.open(Q, 'wb').write(t.encode('utf-8'))
print('NOTES 字节 =', len(t.encode('utf-8')))
