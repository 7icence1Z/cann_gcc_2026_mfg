# -*- coding: utf-8 -*-
"""生成 v521-pipe：把稠密向量臂的 `WaitFlag<V_MTE2>(0)` 从"紧跟 SetFlag"挪到"下一块 DataCopy 之前"。

唯一变量 = 一次全 V 排空的位置（语义完全等价：旗标还是那个旗标、配对还是那个配对，
只是本块的查询循环不再被这次排空挡住）。用 `vset` 布尔保证 set/wait 成对、首块不空等。
"""
import io
import os
import shutil

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, "ops", "radius", "v511-f2cast")
DST = os.path.join(REPO, "ops", "radius", "v521-pipe")
KER = os.path.join(DST, "op_kernel", "radius.cpp")

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

s = io.open(KER, encoding="utf-8").read()
n0 = len(s)


def sub1(old, new, tag):
    global s
    assert s.count(old) == 1, "anchor: " + tag
    s = s.replace(old, new, 1)


# ================= fp32 臂 =================
sub1("        for (int64_t it = 0; it < nIter && remain > 0; ++it) {\n            // [v327-fix] 块序",
     "        // [v521-pipe] 本块是否已经 set 过 V_MTE2 旗标（保证 set/wait 成对，首块不空等）\n"
     "        bool vset = false;\n"
     "        for (int64_t it = 0; it < nIter && remain > 0; ++it) {\n            // [v327-fix] 块序",
     "fp32 loop head")

sub1("            DataCopy(raw, gx[(uint32_t)(base * DD)], nf8);",
     "            // [v521-pipe] WAR：上一块的 Gather（V 读者）完成前不得覆写 raw。\n"
     "            //   旧写法是 set 完当场 wait（每块一次全 V 排空，把本块查询循环也挡住）；\n"
     "            //   这里只把 wait 挪到**真正的消费者**前面，旗标与配对照旧。\n"
     "            if (vset) { WaitFlag<HardEvent::V_MTE2>(0); }\n"
     "            DataCopy(raw, gx[(uint32_t)(base * DD)], nf8);",
     "fp32 DataCopy")

sub1("            SetFlag<HardEvent::V_MTE2>(0);   // WAR：下一块的 DataCopy 不得覆盖 raw（Gather 是 raw 最后读者）\n"
     "            WaitFlag<HardEvent::V_MTE2>(0);",
     "            SetFlag<HardEvent::V_MTE2>(0);   // WAR：下一块的 DataCopy 不得覆盖 raw（Gather 是 raw 最后读者）\n"
     "            vset = true;",
     "fp32 set/wait")

sub1("        // 未填满的槽位写 (-1,-1)：只在 [cnt, k) 上写，与标量路径 `radius_done` 之后的循环逐槽等价",
     "        // [v521-pipe] 消费本 chunk 最后一块留下的旗标（保持 set/wait 跨 chunk 也不失衡）\n"
     "        if (vset) { WaitFlag<HardEvent::V_MTE2>(0); }\n"
     "        // 未填满的槽位写 (-1,-1)：只在 [cnt, k) 上写，与标量路径 `radius_done` 之后的循环逐槽等价",
     "fp32 tail")

# ================= fp16 臂 =================
sub1("        for (int64_t it = 0; it < nIter && remain > 0; ++it) {\n            // 块序**升序**",
     "        // [v521-pipe] 同 fp32 臂：set/wait 成对、首块不空等\n"
     "        bool vset = false;\n"
     "        for (int64_t it = 0; it < nIter && remain > 0; ++it) {\n            // 块序**升序**",
     "fp16 loop head")

sub1("            DataCopy(rawH, gxh[(uint32_t)(base * DD)], nf16);",
     "            // [v521-pipe] WAR 同 fp32 臂：wait 挪到真正的消费者前面\n"
     "            if (vset) { WaitFlag<HardEvent::V_MTE2>(0); }\n"
     "            DataCopy(rawH, gxh[(uint32_t)(base * DD)], nf16);",
     "fp16 DataCopy")

sub1("            SetFlag<HardEvent::V_MTE2>(0);   // WAR：下一块的 DataCopy 不得覆盖 rawH/rawF\n"
     "            WaitFlag<HardEvent::V_MTE2>(0);",
     "            SetFlag<HardEvent::V_MTE2>(0);   // WAR：下一块的 DataCopy 不得覆盖 rawH/rawF\n"
     "            vset = true;",
     "fp16 set/wait")

sub1("        // 未填满的槽位写 (-1,-1)：只在 [cnt, k) 上写，与标量路径逐槽等价",
     "        // [v521-pipe] 消费本 chunk 最后一块留下的旗标\n"
     "        if (vset) { WaitFlag<HardEvent::V_MTE2>(0); }\n"
     "        // 未填满的槽位写 (-1,-1)：只在 [cnt, k) 上写，与标量路径逐槽等价",
     "fp16 tail")

io.open(KER, "w", encoding="utf-8", newline="").write(s)
print("kernel written: %d -> %d bytes" % (n0, len(s)))

io.open(os.path.join(DST, "README.md"), "w", encoding="utf-8", newline="").write(
    "# v521-pipe —— 稠密向量臂的 V 排空从「set 完当场 wait」挪到「下一块 DataCopy 之前」\n\n"
    "血统 v511-f2cast。唯一变量 = 一个 `WaitFlag<V_MTE2>(0)` 的位置（旗标、配对、语义全不变）。详见 NOTES.md。\n")

io.open(os.path.join(DST, "NOTES.md"), "w", encoding="utf-8", newline="").write(
    """# v521-pipe —— 每块一次的全 V 排空，不该挡住本块的查询循环

血统：`v511-f2cast`（纪录包，均分 **24.867**）。

## 1. 唯一变量

`RadiusVecGateScan` / `RadiusVecGateScanHalf` 的块循环里，WAR 旗标原来是**当场 set、当场 wait**：

```cpp
PipeBarrier<PIPE_V>();
Gather(...);                                     // raw / rawF 的最后读者
SetFlag<HardEvent::V_MTE2>(0);   // WAR：下一块的 DataCopy 不得覆盖 raw
WaitFlag<HardEvent::V_MTE2>(0);  // ← 就在这里排空整个 V 管道
SetFlag<HardEvent::S_V>(0); WaitFlag<HardEvent::S_V>(0);
for (q ...) { ... }                              // 本块的查询循环
```

本包把 wait 挪到**真正的消费者**（下一块的 `DataCopy`）前面：

```cpp
if (vset) { WaitFlag<HardEvent::V_MTE2>(0); }    // ← 唯一的位置变化
DataCopy(raw, gx[base*DD], nf8);
...
SetFlag<HardEvent::V_MTE2>(0);  vset = true;     // set 点不变
...
if (vset) { WaitFlag<HardEvent::V_MTE2>(0); }    // 出循环消费最后一块的旗标
```

`vset` 是纯标量布尔，保证 set/wait 严格成对：首块不空等（未 set 就等会死锁），
出循环时把最后一块的旗标消费掉（跨 chunk 也不失衡）。`nIter == 0` 时整段是空操作。

## 2. 为什么等价

旗标语义是「V 管道的**先序**指令全部完成后置位」。`SetFlag` 的落点一字未动，
`WaitFlag` 只是被推迟到"覆写 `raw` 之前"这一次——那正是 WAR 唯一要求的顺序点。
中间插进来的查询循环读的是 `c0/c1/c2`（Gather 的输出），本来就在 Gather 之后，V 管道自身有序。

## 3. 依据：v519 刚把「一次全屏障」的价格量出来了

v519（02:48）在同样的位置**多加**了一次 `PipeBarrier<PIPE_ALL>`（每块一次）：
c7 `14.477 → 20.487`、c8 `13.173 → 18.640` ⇒ **每块一次全排空 ≈ +6 µs**（这两格块数只有个位数）。
本包就是把 v511 里**本来就存在**、且每块一次的那次全排空挪开。

## 4. 判据（发炮前登记）

- **c7 或 c8 任一 ≤ 12.0 µs**（即拿回 ≥2.5 µs）⇒ 机制成立，继续把每块剩下的两次全排空
  （`SetFlag<S_V>` 那对、`SetFlag<V_S>` 那对）按同样手法各挪一次。
- **Δ 全在 ±3 µs 噪声内**（µs 四格本来就读不出来）⇒ 看 **c4/c5/c6**：
  `c4 ≤ 1300`（−2.4%）⇒ 稠密格也在付这个排空，继续；否则本条在可读分辨率下无效，收。
- 任何 WA ⇒ 说明"set 完不当场 wait"在真机上有额外约束，**立刻回滚并把那条写进纪律**。

## 5. 读数

sid `未发`。
""")
print("package written:", DST)
