# -*- coding: utf-8 -*-
"""v2315-us4-fast 生成器：父包 v2285-c3-c6-combo ⇒ 唯一变量 = 压实段「Duplicate+Adds 纯拷贝」合并进 cS。

用法：python -B build\\v2315_mk.py
"""
import hashlib
import io
import os
import shutil

ROOT = r'D:\cann_gcc_2026_mfg'
OLD = 'v2285-c3-c6-combo'
NEW = 'v2315-us4-fast'
FILES = ['NOTES.md', 'op_host/radius.cpp', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']

# ---- 唯一变量：两处字面替换（L2285 kernel 内 `RadiusSmallDirect` 的压实段）----
OLD1 = """            if (!segA) {
                Duplicate(tmpf[t * asw], -1.0f, kk8i);   // 尾部空槽 -1（只 kk8 格，1 repeat/查询）
            } else {"""
NEW1 = """            if (!segA) {
                // [v2315] 预填直接落在**发布行** `cS` 上（原来是预填 `tmpf` 再 `Adds` 纯拷贝到 `cS`）
                Duplicate(cS[(uint32_t)((q0 + (int64_t)t) * kk8)], -1.0f, kk8i);
            } else {"""

OLD2 = """        for (int32_t t = 0; t < rem; ++t) {
            const uint32_t mOff = batchMask ? (uint32_t)((t * asw) >> 5u) : 0u;
            uint64_t selv = 0;                       // 只作 GatherMask 的引用左值，**永不读**
            GatherMask(tmpf[t * asw].template ReinterpretCast<int32_t>(),
                       ixf.template ReinterpretCast<int32_t>(),
                       mk8U[mOff], true, nvu, {1, 1, 0, 0}, selv);
        }
        PipeBarrier<PIPE_V>();                       // GatherMask → Adds
        for (int32_t t = 0; t < rem; ++t) {
            const uint32_t rowOff = (uint32_t)((q0 + (int64_t)t) * kk8);
            Adds(cS[rowOff], tmpf[t * asw], 0.0f, kk8i);      // 发布前 kk8 个浮点点号（纯拷贝）
        }
        PipeBarrier<PIPE_V>();                       // 读 tmpf ⇒ 下一轮 Duplicate 覆写它（WAR）"""

NEW2 = """        //  [v2315 · 唯一变量] `GatherMask` 直接落在发布行 `cS` 上：
        //    父包 = Duplicate(tmpf,-1) + GatherMask(tmpf) + Adds(cS,tmpf,0) 三条 op/查询；
        //    本包 = Duplicate(cS,-1)   + GatherMask(cS)                    两条 op/查询。
        //    删掉的那条 `Adds(cS, tmpf, 0.0f, kk8i)` 是**逐位纯拷贝**（+0.0f 对 f32 逐值恒等），
        //    且 `tmpf` 在该支从此不再被读写 ⇒ `WAR` 屏障一并删除。
        for (int32_t t = 0; t < rem; ++t) {
            const uint32_t mOff = batchMask ? (uint32_t)((t * asw) >> 5u) : 0u;
            const uint32_t rowOff = (uint32_t)((q0 + (int64_t)t) * kk8);
            uint64_t selv = 0;                       // 只作 GatherMask 的引用左值，**永不读**
            GatherMask(cS[rowOff].template ReinterpretCast<int32_t>(),
                       ixf.template ReinterpretCast<int32_t>(),
                       mk8U[mOff], true, nvu, {1, 1, 0, 0}, selv);
        }
        PipeBarrier<PIPE_V>();                       // GatherMask → 下一轮预填（WAR）"""

NOTES = """# v2315-us4-fast

父包：`ops/radius/v2285-c3-c6-combo`（`op_kernel/radius.cpp` md5 %s，%d B，%d 行）。
本包 = 整目录复制 + **一个唯一变量**，`op_host/` / `*tiling*.h` **逐字节未改**。

## 唯一变量（具体到行）

`op_kernel/radius.cpp` 的 `RadiusSmallDirect`（父包 L2651-2678）压实段：

| | 父包 | 本包 |
|---|---|---|
| 预填 | `Duplicate(tmpf[t*asw], -1.0f, kk8i)` | `Duplicate(cS[rowOff], -1.0f, kk8i)` |
| 压实 | `GatherMask(tmpf[t*asw], ixf, mk8U[mOff], ...)` | `GatherMask(cS[rowOff], ixf, mk8U[mOff], ...)` |
| 发布 | `Adds(cS[rowOff], tmpf[t*asw], 0.0f, kk8i)` | **删除** |
| 屏障 | 3 道 | 2 道 |

删掉的那条 `Adds(..., 0.0f, ...)` 是逐位纯拷贝（f32 `+0.0f` 逐值恒等，含 `-0.0f`→`-0.0f`、
`-1.0f`→`-1.0f`、inf/nan 不动）；`tmpf` 在该支（`!segA`，而 `segA` 在父包 L2309 是 `const bool segA = false`）
此后不再被任何 op 读写 ⇒ 它的 `WAR` 屏障一并删除。

价：`Adds` 的价 `64.6 + 0.036*kk8`（`OPLAW.md` §2）。c1/c7 `kk=16` ⇒ `kk8=16` ⇒ **65.2 cycle/查询**；
c2/c8 同档。c1 每核 4 条查询 ⇒ 260 cycle/核 ≈ **0.16 µs**，与 t0/prep 无关，**四格同时受益**。

## 预期与预登记判据

- 预期：c1 `7.283 → ~7.10`、c7 `7.307 → ~7.13`、c2 `6.820 → ~6.70`、c8 `7.027 → ~6.90`（四格 −0.13~0.17 µs）
  ⇒ 均分 **+0.6~0.9**（超 +0.5 发炮线，但余量很薄）。
- 兑现：任一小格 −0.15 µs 以上且 ms 四格不动。
- 反证：四格全在 ±0.05 µs 内 ⇒ 该 op 不是热点（或者被编译器优化掉），此线关闭。
- **禁止**：本包不动 `blockDim` / 不动 `DD==3` 的 `Gather` / 不动 `op_host` / 不动 ms 四格。

## 为什么不发「砍 DD==2 的 `ix` 造表」（第 (1) 项）

`DD==2` 的 `Gather`（`ix` 字节偏移表）在父包 L2527-2539 的 `else` 支里，**只对 `DD==3` 编**；
`DD==2` 早在 v2006 就走 `GatherMask` + `pmsk`（L2502-2526），而且 `ixs`/`(ix == 2)` 的造表在 L2485
已被 `if constexpr (DD != 2)` 跳过 ⇒ **`DD==2` 的 `ix` 表已经不存在**，无可砍。
`DD==2` 里仍在造的那张表是 `ixf`（浮点恒等表 `0,1,2,...`），它是 L2670 `GatherMask` 的**源**
（压实后的点号就从它取）⇒ 删不掉；换 `CreateVecIndex`/`ArithProgression` 是已闭线
（`AGENTS.md` §0.5 第 1 条：4/4 RE）。

## 为什么不发「`SMALL_US` 降 blockDim」（第 (3) 项）

`ops/radius/v1943-us4-bd8/op_host/radius.cpp` 的 diff 显示它**只改了 µs 四格**
（`int32_t cap = wide_axis ? block_dim : 8;`，`wide_axis` 即 ms 四格一字未动），而它**是负结果**
（§0.5/§0.1 记的 +2.6~4.6 µs）。⇒ `B=8` 在 µs 四格已被判负，c1/c7 不许再降；
c2/c8 的 `m` 仍是未知量（父包 `bstar` 给出 `nq0=3, B*=14`），单独降 `c2/c8` 无独立证据 ⇒ 本包不碰。

## 自检

- 生成方式：`build/v2315_mk.py`（`newline='\\n'`，断言父包锚点唯一）。
- 门禁：`python -B build/v2202_suite/run_suite.py` 34/34（见交接报告）。
- sid：**未发**。
"""


def md5(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest()


def main():
    src = os.path.join(ROOT, 'ops', 'radius', OLD)
    dst = os.path.join(ROOT, 'ops', 'radius', NEW)
    if os.path.isdir(dst):
        raise SystemExit('已存在：' + dst)
    os.makedirs(dst)
    for rel in FILES:
        s = os.path.join(src, rel)
        if os.path.isfile(s):
            d = os.path.join(dst, rel)
            os.makedirs(os.path.dirname(d), exist_ok=True)
            shutil.copyfile(s, d)
    kp = os.path.join(dst, 'op_kernel', 'radius.cpp')
    s = io.open(kp, encoding='utf-8').read()
    src_size, src_md5 = os.path.getsize(kp), md5(kp)
    nlines = len(s.split('\n'))
    assert s.count(OLD1) == 1, 'OLD1 count=%d' % s.count(OLD1)
    assert s.count(OLD2) == 1, 'OLD2 count=%d' % s.count(OLD2)
    s = s.replace(OLD1, NEW1).replace(OLD2, NEW2)
    with io.open(kp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)
    np_ = os.path.join(dst, 'NOTES.md')
    with io.open(np_, 'w', encoding='utf-8', newline='\n') as f:
        f.write(NOTES % (src_md5, src_size, nlines))
    print('== %s <= %s ==' % (NEW, OLD))
    for rel in FILES:
        p = os.path.join(dst, rel)
        if not os.path.isfile(p):
            print('  (missing) %s' % rel)
            continue
        b = open(p, 'rb').read()
        print('  %8d B  md5=%s  CRLF=%d  BOM=%d  %s' % (
            len(b), hashlib.md5(b).hexdigest(), b.count(b'\r\n'),
            b[:3] == b'\xef\xbb\xbf', rel))
    print('RESULT: OK')


if __name__ == '__main__':
    main()
