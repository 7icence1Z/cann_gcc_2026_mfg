# -*- coding: utf-8 -*-
"""v2411-c4hitrep 生成器：**逐命中机械**的复跑探针（PASS 型仪器，不是优化包）。

复跑对象（`RadiusGlobalCSR` 阶段 5/6，c4/c6 实走的 `spOK` 臂 + 批尾整行写回）：
  ① 压实前预填 `Duplicate(u.dd, -1, w)` + `nb` 次 `GatherMask` + 一次 `PIPE_ALL`（V→S）
     + `nb` 次「`qif` 标量回读 → `Cast` 落槽 → `pCN` 计数写回」；
  ② 批尾「`Cast(row64←row32)` + 两对 V_MTE3/MTE3_V flag + `nb` 次 `DataCopyPad` 整行写回」。

为什么逐字节不变：
  · ① 的压实落点仍是 `u.dd`，而紧接其后的**真链**第一句就是 `Duplicate(u.dd, -1.0f, w)`
    重铺 [0, w)，再由真的 `GatherMask` 重写每个槽 [tq*as, tq*as+al) ⇒ 复跑写进去的东西
    在 `u.dd` 里**一个 lane 都不剩**；复跑的 `Cast` 落点改到 `u.ppz` 的 `D=2` 死区
    [oPZ + 5*pblk*4, oPJ) = 1 536 float（`kk8 <= 64` ⇒ 只用 256 B）；`pCN[qi] = cnt` 是
    **同址同值**重写（幂等）。
  · ② 是**同址同值**重写：`u.qif` 一字未动 ⇒ `qi` 相同、`u.row32/row64` 内容相同
    ⇒ 每行写出的字节与真链写出的完全一样。
  ⇒ 没有任何"新缓冲"、没有新的越界面。

唯一变量：+1 遍逐命中机械（`DD == 2` 编译期 + `spOK` 运行期；`DD == 3` 档死区不成立 ⇒ 只走 ②）。

用法： python -X utf8 -B build/v2411_build.py [build|check]
"""
import hashlib
import io
import os
import shutil
import subprocess
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
BASE = os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma')
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2411-c4hitrep')
KREL = os.path.join('op_kernel', 'radius.cpp')
KEEP = [
    os.path.join('op_kernel', 'radius.cpp'),
    os.path.join('op_kernel', 'radius_tiling.h'),
    os.path.join('op_kernel', 'tiling_key_radius.h'),
    os.path.join('op_host', 'radius.cpp'),
]
MD5_EXPECT = '845b5242bf2ade555e55a8dec0938a75'       # 首次建成后回填（幂等断言）

# ===== 插入点 ①：`spOK` 臂第一句之前（父包 L5221）=====
OLD1 = '''                        Duplicate(u.dd, -1.0f, (uint32_t)w);
                        PipeBarrier<PIPE_V>();
                        LocalTensor<int32_t> ddI = u.dd.template ReinterpretCast<int32_t>();
'''

REP1 = '''                        // ===== [v2411 · HITMECH] 逐命中机械复跑①：压实 + 计数回读 + 逐命中落槽 =====
                        //   结果全部丢弃 ⇒ 真链的 `Duplicate(u.dd,-1,w)` + `GatherMask` 把 [0,w) 逐位复原。
                        //   唯一新落点 = `u.ppz` 的 `D=2` 死区（[oPZ + 5*pblk*4, oPJ) = 1 536 float，
                        //   起始字节 oPZ + 10 240 = 89 088，32 B 对齐）；`kk8 <= 64` ⇒ 只用前 256 B。
                        //   `pCN[qi] = cnt` 同址同值重写。口径 = 这一段 + 它自己的 1 道 `PIPE_ALL`。
                        if (DD == 2) {
                            Duplicate(u.dd, -1.0f, (uint32_t)w);
                            PipeBarrier<PIPE_V>();
                            LocalTensor<int32_t> ddI2 = u.dd.template ReinterpretCast<int32_t>();
                            LocalTensor<int32_t> dz2 =
                                u.ppz.template ReinterpretCast<int32_t>()[(uint32_t)(5 * RadiusCsrUB<DD>::pblk)];
                            uint64_t nhv2[16];
                            for (int32_t tq = 0; tq < nb; ++tq) {
                                GatherMask(ddI2[(uint32_t)(tq * as)], u.ppj.template ReinterpretCast<int32_t>(),
                                           u.msk.template ReinterpretCast<uint32_t>()[(uint32_t)((tq * as) / 32)],
                                           true, (uint32_t)al, {1, 1, 0, 0}, nhv2[tq]);
                                if (tq + 1 < nb) { PipeBarrier<PIPE_V>(); }
                            }
                            PipeBarrier<PIPE_ALL>();      // 与真臂同构：整个批一次 V→S
                            for (int32_t tq = 0; tq < nb; ++tq) {
                                const int64_t qi2 = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));
                                const int32_t nhx2 = (int32_t)nhv2[tq];
                                const int32_t cnt2 = (nhx2 < (int32_t)kk) ? nhx2 : (int32_t)kk;
                                const int32_t nc82 = (cnt2 + 7) & ~7;
                                if (nc82 > 0) {
                                    Cast(dz2, u.dd[(uint32_t)(tq * as)], RoundMode::CAST_NONE, (uint32_t)nc82);
                                }
                                pCN[(uint32_t)qi2] = (float)(int32_t)cnt2;
                                if (tq + 1 < nb) { PipeBarrier<PIPE_V>(); }
                            }
                            PipeBarrier<PIPE_V>();        // 复跑的 `Cast` 读 u.dd -> 真链的 `Duplicate` 写 u.dd
                        }
'''

# ===== 插入点 ②：批尾写回之后、`q += nb;` 之前（父包 L5372）=====
OLD2 = '''                    SetFlag<HardEvent::MTE3_V>(0);
                    WaitFlag<HardEvent::MTE3_V>(0);
                    q += nb;
'''

REP2 = '''                    // ===== [v2411 · HITMECH] 逐命中机械复跑②：整行写回原样再跑一遍 =====
                    //   同址同值：`qi` 来自同一份 `u.qif`、源同一份 `u.row32/row64`
                    //   ⇒ 写出的字节与真链写出的逐字节相同（幂等重写）。
                    {
                        if (!kW) {
                            Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));
                            PipeBarrier<PIPE_V>();
                        }
                        SetFlag<HardEvent::V_MTE3>(0);
                        WaitFlag<HardEvent::V_MTE3>(0);
                        for (int32_t tq = 0; tq < nb; ++tq) {
                            const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));
                            if (kW && kScal) {
                                RADIUS_ROWSCAL(a.o1, (int64_t)qi * kk, u.row32, (int64_t)tq * kk8, kk);
                            } else if (kW) {
                                RPAD((int64_t)qi * (int64_t)rst * 4, (int64_t)rst * 4);
                                DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32[(uint32_t)(tq * kk8)],
                                            {1u, (uint32_t)(rst * 4), 0u, 0u, 0u});
                            } else {
                                DataCopyPad(gO1[(uint32_t)(qi * kk)], u.row64()[(uint32_t)(tq * kk8)],
                                            {1u, (uint32_t)(kk8 * 8), 0u, 0u, 0u});
                            }
                        }
                        SetFlag<HardEvent::MTE3_V>(0);
                        WaitFlag<HardEvent::MTE3_V>(0);
                    }
'''

EDITS = [('HIT1', OLD1, REP1 + OLD1), ('HIT2', OLD2, REP2 + OLD2)]


def md5(b):
    return hashlib.md5(b).hexdigest()


def build():
    keep_notes = None
    npath = os.path.join(PKG, 'NOTES.md')
    if os.path.isfile(npath):
        keep_notes = io.open(npath, 'rb').read()
    if os.path.isdir(PKG):
        shutil.rmtree(PKG)
    for rel in KEEP:
        os.makedirs(os.path.join(PKG, os.path.dirname(rel)), exist_ok=True)
        shutil.copyfile(os.path.join(BASE, rel), os.path.join(PKG, rel))
    src = io.open(os.path.join(BASE, KREL), encoding='utf-8', newline='').read()
    assert src.count('\r') == 0
    for key, old, new in EDITS:
        n = src.count(old)
        assert n == 1, 'hunk %s hits %d times' % (key, n)
        src = src.replace(old, new)
    out = os.path.join(PKG, KREL)
    io.open(out, 'w', encoding='utf-8', newline='').write(src)
    b = io.open(out, 'rb').read()
    assert b.count(b'\r\n') == 0 and b[:3] != b'\xef\xbb\xbf' and b'\xef\xbf\xbd' not in b
    if MD5_EXPECT is not None:
        assert md5(b) == MD5_EXPECT, 'kernel md5 漂了: %s' % md5(b)
    if keep_notes is not None:
        io.open(npath, 'wb').write(keep_notes)
    print('built %s' % out)


def report():
    tot = 0
    for rel in KEEP:
        b = io.open(os.path.join(PKG, rel), 'rb').read()
        tot += len(b)
        bb = io.open(os.path.join(BASE, rel), 'rb').read()
        print('  %-30s %7d B  %s  %s' % (rel.replace(os.sep, '/'), len(b), md5(b),
                                         '=base' if b == bb else 'CHANGED'))
    print('  4 文件合计 %d B (<%d)' % (tot, 390 * 1024))
    ks = io.open(os.path.join(PKG, KREL), encoding='utf-8', newline='').read()
    bs = io.open(os.path.join(BASE, KREL), encoding='utf-8', newline='').read()
    print('  kernel 行数 %d（父包 %d，+%d）' % (ks.count('\n'), bs.count('\n'),
                                               ks.count('\n') - bs.count('\n')))
    print('  CRLF=%d  BOM=%s  FFFD=%d  ctrl=%d' % (
        ks.count('\r\n'), ks[:1] == '\ufeff', ks.count('\ufffd'),
        len([c for c in ks if ord(c) < 0x20 and c not in '\n\t'])))
    for rel in KEEP:
        if rel.endswith('radius.cpp') and 'op_kernel' in rel:
            continue
        got = md5(io.open(os.path.join(PKG, rel), 'rb').read())
        want = md5(io.open(os.path.join(BASE, rel), 'rb').read())
        assert got == want, '%s 不该变' % rel


if __name__ == '__main__':
    act = sys.argv[1] if len(sys.argv) > 1 else 'build'
    if act == 'build':
        build()
        report()
    elif act == 'check':
        r = subprocess.run([sys.executable, '-X', 'utf8', '-B',
                            os.path.join(ROOT, 'build', 'laneprobe.py'), 'v2411-c4hitrep'],
                           cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
        for ln in (r.stdout or '').split('\n'):
            if ln.startswith('c4-') or ln.startswith('c6-') or '[LOCAL COUNT]' in ln:
                print(ln)
