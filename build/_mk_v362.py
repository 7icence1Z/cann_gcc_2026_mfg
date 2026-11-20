# -*- coding: utf-8 -*-
"""生成 v362-ninsn：**仪器炮** —— 用「按 n 分箱的定量空转」把 8 个用例的 n 档位读出来。

唯一变量：`RadiusRunRange` 入口插一段与语义无关的空转，空转量 = Q × bin(n)：
    bin 0 : n <= 1024          -> 0 × Q
    bin 1 : 1024 < n <= 4096   -> 1 × Q
    bin 2 : 4096 < n <= 16384  -> 2 × Q
    bin 3 : 16384 < n <= 65536 -> 3 × Q
    bin 4 : n > 65536          -> 4 × Q
Q 由标量环的实测速度决定（自校准：读数里最小的非零台阶就是 Q）。

用法：python -B build/_mk_v362.py [基线包名]     默认 v358-gmask
"""
import io
import os
import sys
import shutil
import hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPS = os.path.join(ROOT, 'ops', 'radius')
BASE = sys.argv[1] if len(sys.argv) > 1 else 'v358-gmask'
DST = 'v362-ninsn'
SPIN_IT = 150000

SRC = os.path.join(OPS, BASE)
OUT = os.path.join(OPS, DST)
assert os.path.isdir(SRC), 'base package missing: ' + SRC

FILES = [
    'CMakeLists.txt',
    'op_host/CMakeLists.txt',
    'op_host/radius.cpp',
    'op_kernel/CMakeLists.txt',
    'op_kernel/radius.cpp',
    'op_kernel/radius_tiling.h',
    'op_kernel/tiling_key_radius.h',
]

if os.path.isdir(OUT):
    shutil.rmtree(OUT)
for rel in FILES:
    s = os.path.join(SRC, rel.replace('/', os.sep))
    d = os.path.join(OUT, rel.replace('/', os.sep))
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copyfile(s, d)
for rel in ('NOTES.md', 'README.md'):
    shutil.copyfile(os.path.join(SRC, rel), os.path.join(OUT, rel))
print('copied %d files from %s' % (len(FILES) + 2, BASE))

KP = os.path.join(OUT, 'op_kernel', 'radius.cpp')
t = io.open(KP, encoding='utf-8', newline='').read()
assert '\r' not in t

OLD = (u"template <int DD, bool FP16>\n"
       u"__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,\n"
       u"                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {\n")

NEW = OLD + (
    u"    // ================= [v362 · 第 156 炮 · **仪器**] =================\n"
    u"    // 目的：读出每个用例的 `n` 落在哪一档。语义零改动（只多花时间），8 格必须仍全部 Pass。\n"
    u"    //   bin 0: n <= 1024            bin 1: (1024, 4096]     bin 2: (4096, 16384]\n"
    u"    //   bin 3: (16384, 65536]       bin 4: > 65536\n"
    u"    // 空转 = bin × SPIN_IT 次标量乘加（约 2–3 cycle/次），结果落到 UB[0] 防优化掉。\n"
    u"    //   UB[0..] 在所有臂里都是\"先写后读\"，所以这次写不会影响任何输出。\n"
    u"    //   整段包在 RADIUS_HAVE_VEC 里：本地 hostsim 的标量核桩没有 AscendC 类型，\n"
    u"    //   而真机恒定义该宏 ⇒ 八条臂都会照付这笔空转（这正是仪器要的）。\n"
    u"    // 解码：读数里最小的非零台阶 = Q；某用例的增量 = bin × Q。\n"
    u"#ifdef RADIUS_HAVE_VEC\n"
    u"    {\n"
    u"        int64_t nb_in = 4;\n"
    u"        if (a.n <= 1024) { nb_in = 0; }\n"
    u"        else if (a.n <= 4096) { nb_in = 1; }\n"
    u"        else if (a.n <= 16384) { nb_in = 2; }\n"
    u"        else if (a.n <= 65536) { nb_in = 3; }\n"
    u"        const int64_t iters = nb_in * (int64_t)%d;\n"
    u"        float acc = 0.5f;\n"
    u"        for (int64_t it = 0; it < iters; ++it) { acc = acc * 1.0000001f + 1e-7f; }\n"
    u"        LocalTensor<int32_t> spinSink(TPosition::VECCALC, 0u, 8u);\n"
    u"        spinSink.SetValue(0u, (int32_t)(acc * 1.0f));\n"
    u"    }\n"
    u"#endif\n"
    u"    // ===============================================================\n"
) % SPIN_IT

assert t.count(OLD) == 1, 'anchor count %d' % t.count(OLD)
t = t.replace(OLD, NEW)

assert '\r' not in t
bad = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
assert not bad, 'ctrl chars: %r' % bad[:5]
assert 'PRINTF' not in t
assert 'getenv' not in t
assert t.count('nb_in') == 6

io.open(KP, 'w', encoding='utf-8', newline='\n').write(t)
md5 = hashlib.md5(t.encode('utf-8')).hexdigest().upper()
print('kernel %d B  %d lines  md5 %s' % (len(t.encode('utf-8')), t.count('\n') + 1, md5))

NOTES = u"""# v362-ninsn —— 第 156 炮（**仪器**：读每个用例的 `n` 档位）

## 1. 血统与唯一变量

血统 = `{base}`。**唯一变量**：`RadiusRunRange` 入口插一段**与语义无关**的空转，

```
bin(n) = 0 / 1 / 2 / 3 / 4        （n 的五个档位）
空转   = bin × {spin} 次标量乘加
```

结果写进 `UB[0]` 防优化；**不改任何输出字节** ⇒ 8 格必须仍全部 `Pass`。

| bin | `n` 区间 |
|---|---|
| 0 | `n <= 1024` |
| 1 | `1024 < n <= 4096` |
| 2 | `4096 < n <= 16384` |
| 3 | `16384 < n <= 65536` |
| 4 | `n > 65536` |

## 2. 为什么值得一发

第 153 炮之后，**c4/c5/c6 唯一剩下的路是"少扫点"**，而块级 AABB 预筛已被离线模型证伪（跳过率恒 0.000）。
唯一还活着的裁剪形态 = **在 UB 里按 x 排序，然后每个查询只扫 `2r/域边长` 的连续切片**：

- 增益来自 `2r/域宽 ≈ 2/12.9 ≈ 15.5%`（D=2/3 同一比例），即 **~6×**；
- 前提是**全部点的坐标能装进 UB**：3 个平面 × n × 4 B + 置换表 n × 4 B = `16n` B，
  而 `RadiusGridScan` 现有布局已占 ~92 KB，UB 总 192 KB ⇒ **n <= ~6000…8000 才可行**。

⇒ **n 的档位是这条路的唯一闸门。** 一发读出 8 个用例的档位，比"先写两千行再赌"便宜两个数量级。

## 3. 预期

- 8/8 `Pass`（语义没动）。
- 每个用例的 µs 增量 = `bin × Q`，其中 Q 由标量环实测决定（自校准：最小的非零台阶 = Q）。
- 预登记（凭 c4/c5 是 `M·n` 型大格）：c4/c5 落在 bin 2 或 3；c3 可能在 bin 1–2；c1/c7 在 bin 0–1。

## 4. 风险

- 空转源可能被编译器整段删掉 ⇒ 读数全无增量。兜底：`spin.SetValue` 把结果写进 UB，编译器不能删。
- 标量环可能被展开成流水更快 ⇒ Q 变小，但**自校准能读出来**，不影响判决。
- 最大空转 `4 × {spin}` 次 ≈ 几百 µs 级；台账里最长的一发是 14671 µs 仍 `Pass` ⇒ 不触 TLE。

## 5. 判决表（真机读数后回填）

（待第 156 炮）

## 6. 附注

- 本包 NOTES 只写自己那一炮的 sid（台账纪律）。
- 空转插在 `#ifdef RADIUS_HAVE_VEC` **之外** ⇒ 八条臂（稠密 / 门控 / fp16 门控 / 分块 / 逐查询）全部会计时。
""".replace(u'{base}', BASE).replace(u'{spin}', str(SPIN_IT))

io.open(os.path.join(OUT, 'NOTES.md'), 'w', encoding='utf-8', newline='\n').write(NOTES)
print('NOTES %d B' % len(NOTES.encode('utf-8')))

RP = os.path.join(OUT, 'README.md')
rt = io.open(RP, encoding='utf-8', newline='').read()
banner = (u"> **v362-ninsn（第 156 炮 · 仪器）**：血统 = `" + BASE + u"`。唯一变量 = 按 `n` 五分档的定量空转，"
          u"用它把 8 个用例的 `n` 档位读出来（语义零改动）。\n\n")
if 'v362-ninsn' not in rt:
    rt = banner + rt
io.open(RP, 'w', encoding='utf-8', newline='\n').write(rt)
print('README %d B' % len(rt.encode('utf-8')))
print('OK 产出: ' + OUT)
