# -*- coding: utf-8 -*-
"""c4sel_mkpE：造 `v2409-pE` —— 阶段 5「查询遍数敏感性」仪器包。

唯一变量 = **查询遍数**（DD==2 ∧ !FP16 ∧ a.n>=12288 的 c4 形状上，把同一批查询跑第二遍、结果丢弃）。
PASS 型仪器：两遍写入的值逐字节相同 ⇒ golden 必须全绿；探针读的是 Δµs。

用法：
  python -X utf8 -B build/c4sel_mkpE.py            # 造包 + 写 NOTES（§8 留占位）
  python -X utf8 -B build/c4sel_mkpE.py --ev       # 只重写 NOTES 的 §8 段（读 build/c4sel_pe_*.txt）
"""
import hashlib
import io
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
OPS = os.path.join(ROOT, 'ops', 'radius')
BASE = 'v2335-us4-fma'
PKG = 'v2409-pE'
FILES = ['op_kernel/radius.cpp', 'op_host/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
BASE_MD5 = {'op_kernel/radius.cpp': '6c4387b2b496c7750af718932ce9b9d9',
            'op_host/radius.cpp': '3a9117f4cbec71b55c9dc38203abcd38',
            'op_kernel/radius_tiling.h': '1036a15004028cf2b3069319c56a7618',
            'op_kernel/tiling_key_radius.h': 'afada4ae46bf3485043760dd0bd40bde'}

GATE_ANCHOR = '    if (nq > (int64_t)RadiusCsrUB<DD>::pcap) { return false; }\n'
GATE = (
    GATE_ANCHOR +
    '    // ===== [v2409-pE] 仪器闸：编译期签名 + **一个直读分箱量** =====\n'
    '    //   与 v2405-pA/v2406-pB/v2407-pC/v2408-pD 用的是**同一条**闸（那四发已作废，闸本身仍有效）：\n'
    '    //   `SMALL_US=1` 的 µs 四格被 `if constexpr (!SMALL_US)` 整块裁掉；但 **c6 与 c4 同处\n'
    '    //   `SMALL_US=0 ∧ USE_CSR=1` 这个 TU**（host L104-L112 的 kW 放行 + kernel L4212/L4227-L4228），\n'
    '    //   且 `(DD==2) && !FP16` 对 c6 为真 ⇒ 必须再切 `a.n`：kW 放行式自带 `a.n <= 8192`，\n'
    '    //   c4 分箱 `[16384,24576)`（`v534` 直读）⇒ 阈值 12288（两侧余量 1.96× / 1.5×）。\n'
    '    //   ⚠️ 闸里**故意不写** `a.k` / `kW` / `a.m`：它们正是三次空炮的来源（v2345 / v2392-c3floor /\n'
    '    //   v2390-msfloor）；`a.n` 是本仓唯一**直读过**的形状量。\n'
    '    const bool armCut = (DD == 2) && (!FP16) && (a.n >= (int64_t)12288);\n')

A1 = ('            if (spOK && (!useHalo)) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }'
      '   // [v2045] 任意长度整池排好\n'
      '            for (int32_t qp = 0; qp < qn; qp += RadiusCsrUB<DD>::qblk) {\n')

A1_NEW = ('            if (spOK && (!useHalo)) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }'
          '   // [v2045] 任意长度整池排好\n'
          '            // ===== [v2409-pE] 仪器（唯一变量）：阶段 5 的**查询遍数** =====\n'
          '            //   复跑范围 = `for (qp …) { 查询面 DMA + while (q < qm) { 距离链 / CompareScalar /\n'
          '            //   GatherMask / 压实 / Cast / 逐行 `DataCopyPad` 写回 } }` —— **含体内全部屏障**：\n'
          '            //   `for qp` 体内 2 道 `PipeBarrier<PIPE_ALL>`（查面 DMA 落地、批尾）每遍都重发，\n'
          '            //   `while (q < qm)` 体内的 `PipeBarrier<PIPE_V>` / `SetFlag-WaitFlag` 也全在复跑内\n'
          '            //   ⇒ 量到的是"整条查询机身"，不是"纯算术"。\n'
          '            //   **不复跑**：池装填 DMA、`RadiusSortPoolG`（池只排一次）、`pCN` 归零、\n'
          '            //   以及本循环之前的一切（阶段 2/3 的直方图与前缀合并）⇒ Δµs 只对应"多一遍查询"。\n'
          '            //   为什么不破坏输出：第二遍的输入（`u.ppx/ppy/ppz/ppj` 池、`u.qcb/qif`、`a.r2`）\n'
          '            //   全部只读；输出（`gO1/gST` 的 8·kk 字节行、`pCN[qi]`）是**幂等写**\n'
          '            //   ⇒ 两遍写完的 GM 内容与一遍逐字节相同（PASS 型仪器的前提）。\n'
          '            const int32_t qRep = armCut ? 2 : 1;\n'
          '            for (int32_t rep = 0; rep < qRep; ++rep) {\n'
          '            for (int32_t qp = 0; qp < qn; qp += RadiusCsrUB<DD>::qblk) {\n')

A2 = ('                PipeBarrier<PIPE_ALL>();\n'
      '            }\n'
      '        } else if (real > 0 && useHalo) {\n')
A2_NEW = ('                PipeBarrier<PIPE_ALL>();\n'
          '            }\n'
          '            }   // [v2409-pE] rep：第二遍查询到此结束（写入值逐字节相同，结果丢弃）\n'
          '        } else if (real > 0 && useHalo) {\n')


def build():
    dst = os.path.join(OPS, PKG)
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    src = os.path.join(OPS, BASE)
    for f in FILES:
        s = os.path.join(src, f.replace('/', os.sep))
        d = os.path.join(dst, f.replace('/', os.sep))
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copyfile(s, d)
    kp = os.path.join(dst, 'op_kernel', 'radius.cpp')
    txt = io.open(kp, encoding='utf-8', newline='').read()
    assert '\r\n' not in txt
    for old, new in [(GATE_ANCHOR, GATE), (A1, A1_NEW), (A2, A2_NEW)]:
        n = txt.count(old)
        assert n == 1, '锚点命中 %d 次: %r' % (n, old[:80])
        txt = txt.replace(old, new)
    assert txt.count('armCut') == 2, txt.count('armCut')
    assert txt.count('qRep') == 2
    assert txt.count('rep') >= 2
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(txt)
    return dst


def notes(dst, ev_text):
    rows = []
    for f in FILES:
        p = os.path.join(dst, f.replace('/', os.sep))
        b = io.open(p, 'rb').read()
        md = hashlib.md5(b).hexdigest()
        flag = '' if md == BASE_MD5[f] else ' **← 本发改动**'
        rows.append('| `%s` | %d | `%s`%s |' % (f, len(b), md, flag))
    total = sum(os.path.getsize(os.path.join(dst, f.replace('/', os.sep))) for f in FILES)
    ksize = os.path.getsize(os.path.join(dst, 'op_kernel', 'radius.cpp'))

    body = f"""# {PKG} —— 阶段 5 的**查询遍数敏感性**探针（PASS 型仪器）

> ## 🔴 第一条铁律（先读这一行）
> **判题 c4 若仍 `Pass` 且 µs ≈ 422（基线 422.002），说明探测分支没跑 ⇒ 本次读数作废，不许当"Δ=0"。**
> 本发是 PASS 型仪器：输出**必须逐字节正确**，唯一的信号是 **c4 的 Δµs**。
> 若 c4 变 `WA`/`RE`，说明幂等写的前提错了（第一嫌疑：第二遍踩了第一遍未落地的 DMA）⇒ 先修，别解读。

## §0 一句话

`v2335-us4-fma` 逐字节复制，**只改 `op_kernel/radius.cpp`**：在 `RadiusGlobalCSR` 阶段 5 的 spOK 臂里，
把**同一批查询的处理跑两遍**（第二遍结果丢弃 —— 写入值逐字节相同），前置一条只依赖判题机直读量的闸。
判读：Δµs（第二遍的价）与"一遍查询的价"之比，决定 c4 是**纯吞吐**还是**流水本来就填不满**。

## §1 血统与指纹

| 文件 | 字节 | md5 |
|---|---|---|
{chr(10).join(rows)}

- 血统包：`{BASE}`（kernel md5 `6c4387b2b496c7750af718932ce9b9d9`，340 492 B）
- 本包合计 **{total} B**（kernel **{ksize} B**）⇒ 远低于 390 KB 上限
- CRLF / BOM / 控制字符：**0**（生成器最后断言）

## §2 唯一变量（**具体到文件与行**）

`op_kernel/radius.cpp`，`RadiusGlobalCSR` 阶段 5 的 spOK 臂：

| # | 行（父包行号） | 改动 |
|---|---|---|
| ① | L4246 之后 | 插入闸 `const bool armCut = (DD == 2) && (!FP16) && (a.n >= (int64_t)12288);` |
| ② | L5105 之后、L5106 之前 | 插入 `const int32_t qRep = armCut ? 2 : 1;` 与 `for (int32_t rep = 0; rep < qRep; ++rep) {{` |
| ③ | L5375（`for qp` 的闭括号后） | 插入 rep 的闭括号 |

**复跑覆盖的那一层（口径必须写死，否则读数不可解释）**：

```
for (rep = 0; rep < qRep; ++rep)                 // 新
  for (qp = 0; qp < qn; qp += qblk)              // 查询面分批（L5106）
    DataCopyPad u.qcb/qif ← gQX/gQY/gQJ          //   ↖ 查询面 DMA 每遍重发
    PipeBarrier<PIPE_ALL>                        //   ↖ 屏障 **一并复制**
    while (q < qm)                               // L5136 批内
      距离链 (Adds/Mul/Add + PipeBarrier<PIPE_V>) ×DD
      CompareScalar → u.msk
      Duplicate(u.dd,-1) + GatherMask(nb 条一次发完) + PipeBarrier<PIPE_ALL>  // V→S
      Cast 压实 / pCN[qi] 计数
      Cast u.row64 + SetFlag/WaitFlag<MTE3_V> + 逐行 DataCopyPad(gO1/gST)
    PipeBarrier<PIPE_ALL>                        // 批尾，**一并复制**
```

- **复制了几道屏障**：`for qp` 体内 2 道 `PIPE_ALL`（L5115 查面落地、L5374 批尾）＋ `while` 体内
  每批 2×(DD) 道 `PIPE_V`（L5155/L5157/L5158）＋ 每次 `GatherMask` 后 1 道 `PIPE_ALL`（L5231/L5262）
  ＋ 写回前后的 `V_MTE3`/`MTE3_V` 各一次 ⇒ **全部在复跑范围之内**。
- **不在复跑范围**：池装填 DMA（L5092-L5102 / fp16 分支）、`RadiusSortPoolG`（L5105，池只排一次）、
  `pCN` 的归零、以及本循环之前的一切（阶段 2/3 直方图与 40 路前缀合并）。
  ⇒ **Δµs 只对应"多一遍查询机身"**，不含"多一遍池/排序"。

## §3 闸（与 v2405-pA…v2408-pD 同一条，那四发已作废、闸本身仍有效）
```cpp
const bool armCut = (DD == 2) && (!FP16) && (a.n >= (int64_t)12288);
```
| 事例 | 能走到本闸 | 被哪一轴挡住 |
|---|---|---|
| c1 / c2 / c7 / c8 | 不能 | `SMALL_US=1`（cells 臂被 `if constexpr (!SMALL_US)` 整块裁掉） |
| c3 | 不能 | host 判 `USE_CSR=0`（`k & 7 != 0` 且落不进 kW 放行区间） |
| c5 | 能进 | `DD==3` ⇒ 编译期折叠成死码（`qRep` 恒 1） |
| c6 | 能进 | **`a.n`**（分箱 < 8192；kW 放行式自带 `a.n <= 8192`），12288 距 8192 = 1.5× |
| **c4** | 能进 | — **必中**（`n ∈ [16384,24576)`，12288 距 16384 = 0.75×） |

⇒ **c4 必中、七格必逃**。**这带来一个免费的同炮对照**：c3/c5/c6 走的是**与父包逐字节相同**的代码，
它们在本次读数里必须**停在噪声内**；若这三格也动了，说明是窗口/体积税，不是复跑的价。

## §4 预登记判据（**发炮前写死，不许事后改**）

记 `Δ = t_c4(本包) − t_c4(同窗口基线 422.002)`，`T5 = c4 阶段 5+6 的绝对价`
（由 lead 的 `v2394-c4stage5`：直方图照跑、只跳阶段 5 ⇒ `T5 ≈ 422.002 − t_c4(v2394)`）。
`Tq ≤ T5` 是**复跑实际重复的那一层**（查询机身；池与排序只付一遍）⇒ `Δ/T5` 是 `Δ/Tq` 的**保守下界**。

| Δ / T5 | 判读 | 下一步 |
|---|---|---|
| **≥ 0.8** | **纯吞吐**：配对数就是成本单位，两条查询几乎不重叠 | 唯一杠杆 = **减少 (格,查询) 对数**（减格 / 减查询），不再指望并发 |
| **0.3 – 0.8** | 部分重叠 | 上界 `1/(1−Δ/T5)` 倍；按此值决定是否还值得做并发包 |
| **≤ 0.3** | **流水本来就没填满**：复跑几乎搭便车 | **`query-tile` / `interleave` 族重新开张**（多 (格,查询) 对并发） |
| `Δ < 0.05 µs` | **分辨率不足**（`§19`）⇒ 报"测不出来"，**不许**报"零" | 需换更强探针（如复跑 4 遍） |

⚠️ 附注：因为 `T5` 可能把"池+排序"也算进来，`Δ/T5` 会**低估**复跑的比例；若 `v2394` 显示 `T5` 很小
（你按序言 2 % 的账预期 ≈10 µs 量级），那 `Δ/T5` 会虚高 ⇒ **同时给出 `Δ/T5` 与 `Δ/(T5−Tpool)`** 两行。

## §5 为什么这条读数比 pA–pD 值钱（**分母换了**）

c4 的 422 µs 除以**每核查询数**只有 19 100–59 700 cycle/查询，但阶段 5 的真实工作单位是
**(格, 查询) 对**：格循环在外、查询循环在内（L4928 → L5105 → L5106），每核对**每个自有格**都要把
**全部自有查询**过一遍 ⇒ 每核配对数 = `26.2 × (m/40) ∈ [335, 1047]`（`poolg = 1047`/40 核 = 26.2 格/核）。

| `m/40` | 配对数/核 | cycle/对（763 875 ÷ 配对数） |
|---|---|---|
| 12.8 | 335 | **2 280** |
| 32 | 838 | 911 |
| 40 | 1 047 | 729 |

而每对实际做的向量算术：每格 ≈39 点 ⇒ `39/512 × 0.156 ≈ 0.012 cycle` ⇒ **每对要付 729~2 280 cycle
的"过路费"，是算术的 6 万倍**。**复跑一遍就是在"加倍配对数、其它一切不变"** ⇒ 这条读数直接把
"配对数是不是成本单位"这件事测出来。

## §5.5 与 `m(c4) ∈ [512, 1600]` 的相容性

`v2398-poolzero`（闸 `(a.n>=16384)&&(a.m>1600)`，8/8 Pass、c4 423.395）与 `v2390-msfloor`（要 `m>=4096`，
同样 Pass）⇒ **`m(c4) ≤ 1600`**；进臂门槛 `m ≥ 512`（`ARM_TRUTH_1204.md`）⇒ **`m(c4) ∈ [512,1600]`**，
每核查询数 `m/40 ∈ [12.8, 40]`（旧的 190 查询/核出自已作废的 `m=7585`）。
本段的判读**不依赖 `m` 的具体值** —— 判据是 Δ 与 T5 的**比值**，`m` 只进"cycle/对"那一列（见 §5 表）。

## §6 语义后果（诚实版）

**输出必须逐字节正确**：第二遍读的全是只读量，写的全是幂等写 ⇒ 两遍的值相同。
风险与守卫：
1. 第一遍的 `DataCopyPad(gO1…)` 必须落地后才允许第二遍覆盖同一地址 —— 每批结尾的
   `SetFlag/WaitFlag<MTE3_V>` 与批尾 `PipeBarrier<PIPE_ALL>` 已保证（父包代码原样，未动）。
2. 第二遍重新执行 `DataCopyPad u.qcb/qif ← gQX/gQY/gQJ`：写的是同一批数据 ⇒ 无副作用。
3. `u.dd` 既是距离缓冲又是压实落点：每批都由 `Duplicate` 重置，**批间无残留依赖**（父包语义）。
⇒ 不需要新增 UB、不需要新增同步、`workspace` 仍为 0。

## §7 一个变体一件事

唯一变量 = **查询遍数**。闸是必要的形状签名（否则会打到 c5/c6）；除此之外
`op_host/radius.cpp`、`radius_tiling.h`、`tiling_key_radius.h` **逐字节未动**。

## §8 本机证据

{ev_text}

## §9 交付自检

- [x] 只改 `op_kernel/radius.cpp`；四文件齐全；`workspace_bytes` 仍 0（host 未动）
- [x] 无新头文件、无 FMA、无 `(float)(<无符号表达式>)`（本发只加 `int32_t` 循环）
- [x] CRLF 0 / BOM 无 / 控制字符 0；kernel **{ksize} B**
- [x] 闸只用 `DD`/`FP16`/`a.n`（直读量），未用 `k`/`m`/`kW`
- [ ] **未发**（lead 发）；`NOTES.md` 里不写任何 sid

## §10 判读表（判题回来后**只填这张表**）

| 格 | 基线 µs | 本包 µs | Δ | 备注 |
|---|---|---|---|---|
| c4 | 422.002 | | | `armCut` 唯一命中格 |
| c5 | | | | 闸关（`DD==3`）⇒ 应停在噪声内 |
| c6 | | | | 闸关（`a.n<8192`）⇒ 应停在噪声内 |
| c1/c2/c7/c8 | | | | 进不到本 TU ⇒ 应停在噪声内 |
| c3 | | | | `USE_CSR=0` ⇒ 应停在噪声内 |

⇒ 只有 **c4 动、其余七格不动** 时，`Δ/T5` 才是可信读数。
"""
    io.open(os.path.join(dst, 'NOTES.md'), 'w', encoding='utf-8', newline='\n').write(body)
    b = io.open(os.path.join(dst, 'NOTES.md'), 'rb').read()
    assert b'\r\n' not in b and not b.startswith(b'\xef\xbb\xbf')
    bad = [c for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
    assert not bad, bad
    return len(b)


def main(argv):
    dst = build()
    if '--ev' not in argv:
        ev = '（生成时还没跑：见 §8 表 —— 跑完 `build/v2202_suite/run_suite.py ' + PKG + \
             '` 与 `build/laneprobe.py ' + PKG + '` 后由 `--ev` 回填）'
        n = notes(dst, ev)
        print('%s   NOTES %d B' % (dst, n))
    else:
        print('（--ev 走单独的回填脚本）')


if __name__ == '__main__':
    main(sys.argv[1:])
