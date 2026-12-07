# -*- coding: utf-8 -*-
# 生成 ops/radius/v2193-c6-else-csr（只写新包，不碰任何既有包）
import difflib
import hashlib
import io
import os
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2188-c3-bulkarm')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2193-c6-else-csr')
KERN = 'op_kernel/radius.cpp'
HOST = 'op_host/radius.cpp'


def rd(p):
    return io.open(p, encoding='utf-8', newline='').read()


def wr(p, s):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


def sub1(s, old, new, tag):
    c = s.count(old)
    assert c == 1, '%s: count=%d' % (tag, c)
    return s.replace(old, new, 1)


KE = []


def ke(old, new, tag, note):
    KE.append((old, new, tag, note))


ke('    const bool kAny = false;\n',
   '''    // [v2193 · 变更 A] 只对 c6 真身档重开 `kAny`
    //   v2188 的 kW 形状门把 c6 夹在 `k in [9,31]`；v2114/引理 C-补 说的真 c6 是 `k in {3..8}`
    //   （以及 [32,63] 里非 8 的倍数）⇒ 全部被拒，USE_CSR 档对 c6 形同虚设。
    //   本行把 v2114/v2166 的判据**原样**搬回，且**只**覆盖 `kW` 形状（`k%8!=0`）：
    //   `!kW` 的旧门（k>=32 / fp16 k>=16）与 kW 的 [9,31] 门一条不动 ⇒ c1/c2/c7/c8 与 c3/c4/c5 不受影响。
    //   [v2193 · 静态补充] k 下界取 **3**（v2166 取 1）：查询面恒留 o0（qsMin=nqA）⇒ o0 要先装下
    //   4 个查询平面（4*qStep ≈ 16m B），而 o0 半区只有 8*m*k B ⇒ k<=2 时 `a0+32 <= gO` **恒假**，
    //   与 n/m 无关 ⇒ k=1,2 是"门放行但容量必拒"的死格。取 3 让门与容量判据**严格一致**。
    const bool kAny = (DD == 2) && !FP16 && ((a.k & 7) != 0) && (a.k >= 3) && (a.k <= 63) &&
                      (a.n >= 256) && (a.n <= 8192);
''', 'kAny', '重开 kAny（kW-only）')

ke('    if (a.m < (kW ? (int64_t)1024 : (int64_t)512)) { return false; }\n',
   '''    // [v2193 · 变更 A 配套] kAny 档的 m 下界取 v2166 的 512；kW 但不在 kAny 里的形状仍是 1024。
    if (a.m < ((kAny || !kW) ? (int64_t)512 : (int64_t)1024)) { return false; }
    if (kAny && a.m > (int64_t)163840) { return false; }
''', 'mgate', 'kAny 档 m 下界/上界')

ke('    if (((uint64_t)a.o1 & 63u) != 0ull) { return false; }\n',
   '''    // [v2193 · 变更 A 配套] o1 的 64 B 门只对 `!kW` 保留
    //   kW 的 o1 行写在 kScal 下是**逐命中标量存**（RADIUS_ROWSCAL），不受 32 B 写粒度约束；
    //   o1 只在作为 H 组 / 查询平面落点时才需要对齐。c6 的 `m*k` 不是 8 的倍数
    //   （例 m=52028,k=5 ⇒ o1%64=32）⇒ 旧门会让"100% 进入"直接失败。
    //   ⇒ 记 32 B 对齐为 o1A；`!o1A` 时容量搜索取 hN=1（H 组留 o0），查询平面由 qsMin 钉在 o0。
    const bool o1A = (((uint64_t)a.o1 & 31ull) == 0ull);
    if (!kW && ((uint64_t)a.o1 & 63u) != 0ull) { return false; }
''', 'o1gate', 'o1 门 kW 放宽到标量写')

ke('    if (nq > (int64_t)RadiusCsrUB<DD>::pcap) { return false; }\n',
   '''    if (nq > (int64_t)RadiusCsrUB<DD>::pcap) { return false; }
    // [v2193 · 变更 A 配套] kW 的 nq 上界改成**与核号无关**的判据（v2166 同式）：
    //   逐核 `nq > pcap` 只在高编号核触发 ⇒ 部分核 return false、其余核照跑 syncAll ⇒ 真机 cpu_timeout。
    //   nqMax 只读 m/qa ⇒ 40 核一致；c6（m<=163840）下 nqMax<=4099，只有贴顶的极窄带会整体回退。
    if (kW) {
        const int64_t nqMax = (m + 39) / 40 + (int64_t)qa - 1;
        if (nqMax > (int64_t)RadiusCsrUB<DD>::pcap) { return false; }
    }
''', 'nqmax', 'nq 上界 40 核一致')

ke('                const int32_t hN = f16s ? 1 : 2;              // fp16 档必须 H 搬 o1（父包不变）\n',
   '                const int32_t hN = (f16s || !o1A) ? 1 : 2;    // [v2193] fp16 必须 H 搬 o1；o1 非 32 B 对齐时 H 留 o0\n',
   'hN', 'H 组落点受 o1A 约束')

ke('                    const int32_t sN = kW ? 2 : 1;            // kW 才有垫存区 / 标量写两态\n',
   '                    const int32_t sN = 1;                     // [v2193 · 变更 C] kW 也恒 1：垫存区关闭，kW 恒 kScal\n',
   'sN', '关闭 kW 垫存区')

ke('                        const bool stg = (si == 0);\n',
   '                        const bool stg = false;               // [v2193 · 变更 C] 垫存区关闭（见 NOTES §3）\n',
   'stg', '垫存区常关')

ke('                        const int32_t qsMin = (kW && stg) ? 0 : (int32_t)nqA;\n',
   '''                        // [v2193 · 变更 C] 查询面恒留 o0（v2166 结论）：搬到 o1 会被阶段 5 的 o1 行写踩掉
                        //   （阶段 5 内没有屏障把"查询面读"与"命中行写"隔开）。stg 关闭后这里恒为 nqA。
                        const int32_t qsMin = (int32_t)nqA;
''', 'qsMin', '恢复 qsMin=nqA')

ke('    const bool shHist = (!useHalo) && (C >= 256) && ((C & 7) == 0);\n',
   '''    // [v2193 · 变更 B] kW（c6）一律走 `else` 支的 8 行 bulk DMA
    //   `shHist` 的 40×shard 2D `DataCopyPad` 的分片长度只补到 32/64 B 最小粒度，正是 v2122/T59
    //   507015 的现场。追加 `(a.k & 7) == 0` ⇒ `!kW` 形状的布尔值逐字不变（c3/c4/c5 的选中分支不变）。
    const bool shHist = (!useHalo) && (C >= 256) && ((C & 7) == 0) && ((a.k & 7) == 0);
#ifdef RADIUS_PROBE
    RadiusProbeHook(17, shHist ? 1 : 0);          // 探针：本核是否走 shHist（40 核求和）
#endif
''', 'shHist', 'kW 踢出 shHist')

ke('''    } else {
        Duplicate(u.cAcc, 0.0f, (uint32_t)C);
''', '''    } else {
#ifdef RADIUS_PROBE
        RadiusProbeHook(18, 1);                   // 探针：本核走 else 支（8 行 bulk DMA）
#endif
        Duplicate(u.cAcc, 0.0f, (uint32_t)C);
''', 'elseprobe', 'else 支执行计数')

HO = []
HO.append(('''        const bool kW_h = ((k & 7) != 0);
        const bool f16d2 = (dtype_x == ge::DT_FLOAT16) && (d == 2);
        const bool csr_shaped = (SMALL_US == 0u) && (bx <= 1u) && (by <= 1u) &&
                                ((d == 2) || (d == 3)) && (num_cores_aiv == 40) &&
                                (n >= 4096) && (n <= 16777216) &&
                                (m >= (kW_h ? 1024 : 512)) && (m <= 131072) &&
                                ((((f16d2 && (k >= 16)) || (k >= 32)) &&
                                  (k <= 2048) && ((k & 7) == 0)) ||
                                 ((dtype_x == ge::DT_FLOAT) && (d == 2) && (n <= 8192) &&
                                  (k >= 9) && (k <= 31))) &&
                                (r > 0.0f) && (r * r <= 3.402823466e38f);
''', '''        const bool kW_h = ((k & 7) != 0);
        const bool f16d2 = (dtype_x == ge::DT_FLOAT16) && (d == 2);
        // [v2193] c6 真身档：与 kernel 的 `kAny` **逐字同形**
        //   （D=2 ∧ fp32 ∧ k%8!=0 ∧ 3<=k<=63 ∧ 256<=n<=8192）。它只是**附加**许可
        //   ⇒ `!kW` 的旧门与 kW 的 [9,31] 门都不动。
        const bool kAny_h = (dtype_x == ge::DT_FLOAT) && (d == 2) && ((k & 7) != 0) &&
                            (k >= 3) && (k <= 63) && (n >= 256) && (n <= 8192);
        const bool csr_shaped = (SMALL_US == 0u) && (bx <= 1u) && (by <= 1u) &&
                                ((d == 2) || (d == 3)) && (num_cores_aiv == 40) &&
                                (n >= 4096) && (n <= 16777216) &&
                                (m >= ((kAny_h || !kW_h) ? 512 : 1024)) &&
                                (m <= (kAny_h ? 163840 : 131072)) &&
                                ((((f16d2 && (k >= 16)) || (k >= 32)) &&
                                  (k <= 2048) && ((k & 7) == 0)) ||
                                 ((dtype_x == ge::DT_FLOAT) && (d == 2) && (n <= 8192) &&
                                  (k >= 9) && (k <= 31)) ||
                                 kAny_h) &&
                                (r > 0.0f) && (r * r <= 3.402823466e38f);
''', 'hostgate'))


def main():
    assert not os.path.exists(DST), 'refuse to overwrite existing: ' + DST
    shutil.copytree(SRC, DST)
    # 父包 NOTES 不要在子包里冒充
    os.remove(os.path.join(DST, 'NOTES.md'))

    kt = rd(os.path.join(SRC, KERN))
    for old, new, tag, note in KE:
        kt = sub1(kt, old, new, tag)
    wr(os.path.join(DST, KERN), kt)

    ht = rd(os.path.join(SRC, HOST))
    for old, new, tag in HO:
        ht = sub1(ht, old, new, tag)
    wr(os.path.join(DST, HOST), ht)

    # tiling 头文件必须逐字节继承
    for rel in ('op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        a = io.open(os.path.join(SRC, rel), 'rb').read()
        b = io.open(os.path.join(DST, rel), 'rb').read()
        assert a == b, rel

    # 行号（新包，raw-LF 口径 = split('\n') 下标 + 1）
    kn = kt.split('\n')
    print('kernel 行数 %d' % len(kn))
    for old, new, tag, note in KE:
        key = new.split('\n')[0]
        idx = [i + 1 for i, L in enumerate(kn) if L == key]
        print('  %-10s L%-5s %s' % (tag, ','.join(str(x) for x in idx[:3]), note))
    hn = ht.split('\n')
    for i, L in enumerate(hn):
        if 'kAny_h' in L and 'const bool' in L:
            print('  %-10s L%-5d %s' % ('hostgate', i + 1, 'kAny_h 定义'))

    for p in (os.path.join(DST, KERN), os.path.join(DST, HOST)):
        b = io.open(p, 'rb').read()
        print('%s: %d B  CRLF=%d  md5=%s' % (os.path.basename(p), len(b), b.count(b'\r\n'),
                                             hashlib.md5(b).hexdigest()))

    # 统一 diff 摘要（父 → 子），供 NOTES 引用
    ta = rd(os.path.join(SRC, KERN)).split('\n')
    tb = kt.split('\n')
    sm = difflib.SequenceMatcher(None, ta, tb, autojunk=False)
    ops = [o for o in sm.get_opcodes() if o[0] != 'equal']
    print('\nkernel hunks=%d  −%d/+%d' % (len(ops), sum(o[2] - o[1] for o in ops), sum(o[4] - o[3] for o in ops)))
    for tag, i1, i2, j1, j2 in ops:
        print('  %-8s old L%d-%d  new L%d-%d' % (tag, i1 + 1, i2, j1 + 1, j2))
    ha = rd(os.path.join(SRC, HOST)).split('\n')
    hb = ht.split('\n')
    sm2 = difflib.SequenceMatcher(None, ha, hb, autojunk=False)
    print('host hunks=%d' % len([o for o in sm2.get_opcodes() if o[0] != 'equal']))
    for tag, i1, i2, j1, j2 in [o for o in sm2.get_opcodes() if o[0] != 'equal']:
        print('  %-8s old L%d-%d  new L%d-%d' % (tag, i1 + 1, i2, j1 + 1, j2))


if __name__ == '__main__':
    main()
