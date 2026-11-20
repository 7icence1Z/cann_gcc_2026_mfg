# -*- coding: utf-8 -*-
"""生成 `ops/radius/v356-vecsmoke`：v332（8/8 真机证过）**原样** + 一次孤立的 `CompareScalar` 调用。

目的：如果 v355（`CompareScalar` + 标量掩码字扫）在真机上仍然崩 c3 `507035`，
      本包用**一发**回答"`CompareScalar` 这个 API 本身在真机上能不能执行"：
        · 崩       ⇒ API 本身致命（或掩码缓冲口径），稠密压实族整族作废，不再调参；
        · 全 8/8   ⇒ API 无罪 ⇒ 崩在**上下文**（槽位/屏障/参数），有资格继续二分。
      烟雾测试的返回值**不参与任何语义**（两个分支都写同一个值），构造性 no-op。
"""
import io, os, shutil, sys, hashlib
sys.stdout.reconfigure(encoding='utf-8')

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v332-gridtile-fp32')
DST = os.path.join(ROOT, 'ops', 'radius', 'v356-vecsmoke')

FILES = ['op_host/radius.cpp', 'op_host/CMakeLists.txt',
         'op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_kernel/CMakeLists.txt',
         'CMakeLists.txt', 'README.md']

if os.path.isdir(DST):
    shutil.rmtree(DST)
for rel in FILES:
    s = os.path.join(SRC, rel)
    d = os.path.join(DST, rel)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copyfile(s, d)

KP = os.path.join(DST, 'op_kernel', 'radius.cpp')
t = io.open(KP, encoding='utf-8', newline='').read()
assert '\r' not in t

ANCHOR = """    for (uint32_t e = 0; e < (uint32_t)NB; ++e) {
        bidx.SetValue(e, e * (uint32_t)(DD * 4));
    }
    PipeBarrier<PIPE_ALL>();
"""
assert t.count(ANCHOR) == 1, t.count(ANCHOR)

SMOKE = ANCHOR + """
    // [v356 · 第 153 炮] ---- `CompareScalar` 真机烟雾测试（**结果不参与任何语义**）----
    //   为什么：第 146/147/148/149/150/151 炮凡是真进到稠密内层的包都崩 c3 `507035`，
    //   六发两两之间变化过的轴（GatherMask 是否就地 / 掩码缓冲大小 / UB 槽位 64B vs 256B）已全部排除，
    //   只剩下"`CompareScalar` / `GatherMask` / `CreateVecIndex` 真机从未成功执行过"这一条。
    //   本包把 `CompareScalar` **单独**放进第 144 炮 8/8 验过的代码里跑一次，
    //   两个分支写的是同一个值 ⇒ 对 8 个用例的输出是**构造性 no-op**。
    //   槽位：借用 `oCP`（本块 `cps` 基数表，此处尚未初始化）前 64 B 当掩码，`oSCR` 当源
    //   ⇒ **UB 布局一个字节都不变**（不新增槽位，避免 AGENTS §5.5 的"加代码惩罚未碰 shape"）。
    {
        LocalTensor<uint8_t> smk(TPosition::VECCALC, oCP, 64u);   // >= 64 bit 掩码所需 8 B
        Duplicate(scr, 1.0f, 64u);
        PipeBarrier<PIPE_V>();
        CompareScalar(smk, scr, 2.0f, CMPMODE::LE, 64u);           // 1.0 <= 2.0 全真 ⇒ 期望 0xFFFFFFFF
        PipeBarrier<PIPE_ALL>();
        const uint32_t m0 = (uint32_t)smk.GetValue(0u);
        if (m0 != 0xFFFFFFFFu) { qcl.SetValue((uint32_t)0, qcl.GetValue((uint32_t)0)); }  // 语义恒等
    }
    PipeBarrier<PIPE_ALL>();
"""
t = t.replace(ANCHOR, SMOKE, 1)
ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
assert not ctrl, ctrl[:8]
io.open(KP, 'w', encoding='utf-8', newline='\n').write(t)

raw = io.open(KP, 'rb').read()
md5 = hashlib.md5(raw).hexdigest().upper()
print('kernel %d B / %d 行 / md5 %s' % (len(raw), raw.count(b'\n'), md5))
print('CRLF =', raw.count(b'\r\n'))

NOTES = """# v356-vecsmoke —— 把 `CompareScalar` 单独放进 8/8 验过的代码里跑一次

> 上游 = 第 144 炮 `v332-gridtile-fp32`（真机 **8/8 Pass**）。本包**只加一段孤立调用**，
> 语义是**构造性 no-op**（两个分支写同一个值）⇒ 8 个用例的输出与 `v332` 逐位相同。

## §1 这一发要回答什么

第 146/147/148/149/150/151 炮凡是**真进到**稠密内层的包，无一例外崩在 c3 `ACL error 507035`
（`ACL_ERROR_RT_VECTOR_CORE_EXCEPTION`，`returncode=2`）。六发之间变化过的轴已全部排除：

| 轴 | 两个方向 | 结论 |
|---|---|---|
| `GatherMask` 是否就地 | `dst≠src0`（150 炮）、`dst==src0`（151 炮） | 都崩 ⇒ 无关 |
| 掩码缓冲大小 | 288 B（≥ 2048 bit 的 256 B） | 不是量的问题 |
| UB 槽位取整 | 64 B、**256 B**（151 炮 `v354`，`_v354_layout.py` 独立复算全部 ≡0 mod 256） | 都崩 ⇒ **256 B 对齐不是病因** |

⇒ 只剩一条：**`CompareScalar` / `GatherMask` / `CreateVecIndex` 在真机上从未成功执行过**
（`v344` 的 8/8 是**伪证据**：它自述 `seg` 臂未测，钩子 `!FP16 && a.seg && a.probe && n>=256 && xbe>xb`
对每一格都不可达）。

**本包只有一发，只测一件事：`CompareScalar` 这个 API 本身能不能在真机上执行。**

## §2 做什么（唯一改动）

在 `RadiusGridScan` 的 UB 布局之后（`bidx` 表建好、`PipeBarrier<PIPE_ALL>()` 之后）插入：

```cpp
LocalTensor<uint8_t> smk(TPosition::VECCALC, oCP, 64u);   // 借用 cps 基数表前 64 B（此时未初始化）
Duplicate(scr, 1.0f, 64u);
PipeBarrier<PIPE_V>();
CompareScalar(smk, scr, 2.0f, CMPMODE::LE, 64u);          // 1.0 <= 2.0 全真 ⇒ 掩码应为 0xFFFFFFFF
PipeBarrier<PIPE_ALL>();
const uint32_t m0 = (uint32_t)smk.GetValue(0u);
if (m0 != 0xFFFFFFFFu) { qcl.SetValue(0u, qcl.GetValue(0u)); }   // 语义恒等
```

- **不新增 UB 槽位**（借 `oCP` / `oSCR`）⇒ UB 布局与 `v332` 逐字节相同，
  避开 AGENTS §5.5「加代码会惩罚没碰的 shape」那条坑。
- 只在 `n >= 2048` 且进入网格臂的格子上执行（c3–c6），对 c1/c2/c7/c8 是**未编译到的分支差**——
  但与 `v332` 相比，它们走的是同一份代码、同一套 UB 偏移，读数应与第 144 炮逐格相同。
- 签名 `CompareScalar(dst, src, scalar, CMPMODE::LE, calCount)` 逐字来自本仓稠密族已真机**编过**的调用
  （`v355` L1120 / `v352`），不是记忆里的签名。

## §3 预期 / 读法

| 真机读数 | 判决 | 下一步 |
|---|---|---|
| c3 `507035`（c4–c8 丢读数） | **`CompareScalar` 本身致命** | 稠密压实族**整族封板**，不再调参；转「标量可行域内的提速」（写端 + 网格臂标量内层） |
| 8/8 `Pass`，且 c1/c2/c7/c8 与第 144 炮同 µs、c3–c6 同 µs（±10%） | **API 无罪 ⇒ 崩在上下文** | 下一步二分「上下文」：掩码 `dst` 张量的 element 数口径（64 vs `al/8`）、`CMPMODE`、`PipeBarrier` 位置；把 `v355` 的 `CompareScalar` 换成最小可执行形态 |
| 8/8 `Pass` 但 c3–c6 µs 漂 >10% | 归因失效 | 同字节重发一次量噪声，再判 |

**读法纪律**：只认 `precision == 1.0`；本包语义 no-op ⇒ c1–c8 的 `precision` 必须与第 144 炮**逐格一致**，
任何一格变了就说明烟雾测试不是 no-op（UB 借位踩到了别的东西），此时**读数作废**。
逐格报 `t/tbest` 绝对变化，不许只报均分。

## §4 门禁

- 4 个可上传文件；kernel 体积见下；无 `PRINTF`/`getenv`；全 LF。
- `RADIUS_HAVE_VEC` 在 `[CORE-BEGIN]` 之前 ⇒ hostsim（S1–S6）**看不到向量段**
  ⇒ 必须另跑 `build/_syn342.py`（真机头替身）才能证明它**编得过**。但**编过 ≠ 跑过**。

kernel md5 `__MD5__`，`__BYTES__` B。
"""

NOTES = NOTES.replace('__MD5__', md5).replace('__BYTES__', str(len(raw)))
np_ = os.path.join(DST, 'NOTES.md')
io.open(np_, 'w', encoding='utf-8', newline='\n').write(NOTES)
print('NOTES %d B' % os.path.getsize(np_))
for f in ('PRINTF', 'getenv'):
    assert f not in t, f
print('OK')
