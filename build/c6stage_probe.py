# -*- coding: utf-8 -*-
"""c6stage_probe：把 c6 的 871.6 cycle/查询 拆成**六个互斥桶**，每桶报 次/查询 + 次/核。

目的（lead 交办 Step A）：判据是「①+②+③+④ ≥ 70 % ⇒ 才做 Step B（行 DMA/pCN 合批）」，
且「⑤ > 30 % ⇒ 停手并报告（会推翻 `v2414` 的『标量臂更好』）」。

只读：**只**在 `ab.SIM.extract_core()` 取出的**副本**上做字符串插桩，绝不写 `ops/radius/` 任何文件。
每个计数器都是 `__atomic_fetch_add`（40 核伪并发，普通 `++` 会丢 3~15 %，见 AGENTS §8.3）。

桶定义（锚点行号 = `ops/radius/v2335-us4-fma/op_kernel/radius.cpp` 文件行号）：
  ① 行 DMA        L5363 `DataCopyPad(gST[qi*rst], row32[tq*kk8], {1, rst*4})` + L5358 `qif.GetValue`
  ② pCN GM 标量存  L5347 `pCN[qi] = (float)cnt`
  ③ 池重建/格      L5090–5104（`!useHalo && !f16s` 臂）3 run × 3 面 `DataCopyPad` + L4962 `cTot` + L5094 `cOff`
  ④ stage 1–4      L4551/L4570 直方图累计 + L4781–4877 重排（点 3 次 GM 标量存、查询 3 次）
  ⑤ 逐命中插入     L5325–5345（`u.hits.GetValue` + `rw` 读/移位写）
  ⑥ 向量侧         L5259 `GatherMask` + L5148–5159 批距离链 + L5213 `CompareScalar` + L5246 `Duplicate`
另加两个「不在这六桶里、但属于写端」的量，单独列（不与六桶混算）：
  ⑦ stage 6 压实回写（L5539 读 gST + L5552 写 gO1 + L5577–5630 扣 cnt 的向量链）
  ⑧ stage 3 直方图归约（L4611/L4631 每核 80 次 32 B 小写 + L4594/L4616 2 次 2D 读）

用法：python -X utf8 -B build/c6stage_probe.py [包名]
输出：build/c6stage_probe_out/c6s_<case>.{txt,log} + 控制台表
"""
import io
import os
import subprocess
import sys
import time
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

ab = RS.ab

OUT = os.path.join(ROOT, 'build', 'c6stage_probe_out')
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2335-us4-fma'
BN = 40

# 判题 c6 的两条形状（c6-n5184 是 lead 指定的 fixture）
CASES = [
    ('c6-n5184-m15232-k17-f32', 5184, 15232, 2, 17, 0),
    ('c6-n4096-m15232-k31-f32', 4096, 15232, 2, 31, 0),
]

# ---- 计数器 ----
CNT = [
    # ① / ② / ⑤ / ⑥ 逐查询
    'q_qif1', 'q_gmask', 'q_hits', 'q_full', 'q_shift', 'q_ins', 'q_pcn', 'q_rowd', 'q_qif2', 'q_rmax',
    # 批级（⑥ + 行预填）
    'b_cnt', 'b_nb', 'b_qcb', 'b_dup', 'b_cmp', 'b_adds', 'b_mul', 'b_add',
    # ③ 池
    'c_cell', 'p_ppx', 'p_ppy', 'p_ppj', 'p_bytes', 'p_ctot', 'p_coff', 'p_dup4',
    # ④ stage 1-4
    's2_p', 's2_q', 's2_ld', 's4_px', 's4_py', 's4_pj', 's4_qx', 's4_qy', 's4_qj', 's4_pcd', 's4_qcd',
    # ⑦ stage 6 / ⑧ stage 3
    's6_rd', 's6_wr', 's3_wp', 's3_wq',
]
DECL = RS.DECL + ''.join('static long long g_%s = 0;\n' % n for n in CNT)

DUMP = RS.DUMP + (
    '\nnamespace { struct C6SDump { ~C6SDump() {\n'
    '    fprintf(stderr, "C6S'
    + ''.join(' %s=%%lld' % n for n in CNT) + '\\n",\n        '
    + ', '.join('g_' + n for n in CNT) + ');\n'
    '} } g_c6s_dump; }\n')

A = '__atomic_fetch_add(&g_%s, %s, __ATOMIC_RELAXED);\n'
AC = '__atomic_fetch_add(&g_%s, %s, __ATOMIC_RELAXED)'   # 无分号版（逗号运算符用）

INJ = [
    # ================= ① 行 DMA 路径 =================
    # qif 读 #1（非 spOK 臂的逐查询循环入口）
    ('                    for (int32_t tq = 0; tq < nb; ++tq) {\n'
     '                        const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));\n'
     '                    uint64_t nh = 0;',
     '                    for (int32_t tq = 0; tq < nb; ++tq) {\n' + (A % ('q_qif1', '1')) +
     '                        const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));\n'
     '                    uint64_t nh = 0;', 1),
    # qif 读 #2（行写回循环入口）
    ('                    for (int32_t tq = 0; tq < nb; ++tq) {\n'
     '                        const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));\n'
     '                        if (kW && kScal) {',
     '                    for (int32_t tq = 0; tq < nb; ++tq) {\n' + (A % ('q_qif2', '1')) +
     '                        const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));\n'
     '                        if (kW && kScal) {', 1),
    # 每查询一次 96 B 行 DMA
    ('DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32[(uint32_t)(tq * kk8)],',
     (A % ('q_rowd', '1')) + '                            DataCopyPad(gST[(uint32_t)(qi * rst)],'
     ' u.row32[(uint32_t)(tq * kk8)],', 1),
    # ================= ② pCN GM 标量存 =================
    ('                    pCN[(uint32_t)qi] = (float)(int32_t)cnt;\n                    }   // tq',
     (A % ('q_pcn', '1')) + '                    pCN[(uint32_t)qi] = (float)(int32_t)cnt;\n'
     '                    }   // tq', 1),
    # ================= ⑤ 逐命中插入 =================
    ('const int32_t jj = (int32_t)RadiusBitsToFloat((uint32_t)u.hits.GetValue((uint32_t)t));',
     (A % ('q_hits', '1')) +
     '                        const int32_t jj = (int32_t)RadiusBitsToFloat((uint32_t)u.hits.GetValue((uint32_t)t));', 1),
    ('if (cnt >= (int32_t)kk) {',
     'if (cnt >= (int32_t)kk) { ' + (A % ('q_full', '1')).strip(), 1),
    ('rw.SetValue((uint32_t)p, rw.GetValue((uint32_t)(p - 1)));',
     '{ ' + (A % ('q_shift', '1')).strip() +
     ' rw.SetValue((uint32_t)p, rw.GetValue((uint32_t)(p - 1))); }', 2),
    ('rw.SetValue((uint32_t)p, jj);',
     '{ ' + (A % ('q_ins', '1')).strip() + ' rw.SetValue((uint32_t)p, jj); }', 2),
    ('if (jj >= rw.GetValue((uint32_t)((int32_t)kk - 1))) { continue; }',
     'if (jj >= rw.GetValue((uint32_t)((int32_t)kk - 1))) { '
     + (A % ('q_rmax', '1')).strip() + ' continue; }', 1),
    # ================= ⑥ 向量侧 =================
    ('GatherMask(u.hits, u.ppj.template ReinterpretCast<int32_t>(),',
     (A % ('q_gmask', '1')) + '                    GatherMask(u.hits, u.ppj.template'
     ' ReinterpretCast<int32_t>(),', 1),
    ('const int32_t w = nb * as;',
     (A % ('b_cnt', '1')) + (A % ('b_nb', '(long long)nb')) +
     '                    const int32_t w = nb * as;', 1),
    ('const float y = u.qcb.GetValue((uint32_t)(d * RadiusCsrUB<DD>::qblk + q + ts));',
     (A % ('b_qcb', '1')) +
     '                            const float y = u.qcb.GetValue((uint32_t)(d * RadiusCsrUB<DD>::qblk + q + ts));', 1),
    ('Duplicate(u.row32, (int32_t)-1, (uint32_t)(nb * kk8));\n'
     '                    PipeBarrier<PIPE_V>();\n'
     '                    if (spOK) {',
     (A % ('b_dup', '1')) +
     '                    Duplicate(u.row32, (int32_t)-1, (uint32_t)(nb * kk8));\n'
     '                    PipeBarrier<PIPE_V>();\n'
     '                    if (spOK) {', 1),
    ('CompareScalar(u.msk, dB, a.r2, CMPMODE::LE, (uint32_t)w);',
     (A % ('b_cmp', '1')) + '                    CompareScalar(u.msk, dB, a.r2, CMPMODE::LE, (uint32_t)w);', 1),
    ('Adds(tgt[ts * as], src, -y, al);',
     (A % ('b_adds', '1')) + '                            Adds(tgt[ts * as], src, -y, al);', 1),
    ('Mul(tgt, tgt, tgt, (uint32_t)w);',
     (A % ('b_mul', '1')) + '                        Mul(tgt, tgt, tgt, (uint32_t)w);', 1),
    ('if (d) { Add(dB, dB, tgt, (uint32_t)w); PipeBarrier<PIPE_V>(); }',
     'if (d) { ' + (A % ('b_add', '1')).strip() + ' Add(dB, dB, tgt, (uint32_t)w);'
     ' PipeBarrier<PIPE_V>(); }', 1),
    # ================= ③ 池重建 =================
    ('for (int32_t c = cB; c < cE; ++c) {',
     (A % ('c_cell', '1')) + '            for (int32_t c = cB; c < cE; ++c) {', 1),
    ('const int32_t c1 = u.cTot.GetValue((uint32_t)(cf0 + (x0 - xlo)));',
     (A % ('p_ctot', '1')) +
     '                    const int32_t c1 = u.cTot.GetValue((uint32_t)(cf0 + (x0 - xlo)));', 1),
    ('const int32_t cstart = u.cOff.GetValue((uint32_t)sCell[s]);',
     (A % ('p_coff', '1')) +
     '                const int32_t cstart = u.cOff.GetValue((uint32_t)sCell[s]);', 1),
    ('DataCopyPad(u.ppx[wr], gSX[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);',
     (A % ('p_ppx', '1')) + (A % ('p_bytes', '(long long)(ccnt * 4)')) +
     '                DataCopyPad(u.ppx[wr], gSX[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);', 1),
    ('DataCopyPad(u.ppy[wr], gSY[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);',
     (A % ('p_ppy', '1')) +
     '                DataCopyPad(u.ppy[wr], gSY[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);', 1),
    ('DataCopyPad(u.ppj[wr], gSJ[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);',
     (A % ('p_ppj', '1')) +
     '                DataCopyPad(u.ppj[wr], gSJ[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);', 1),
    ('Duplicate(u.ppx, POISON, al);',
     (A % ('p_dup4', '1')) + '            Duplicate(u.ppx, POISON, al);', 1),
    # ================= ④ stage 1-4 =================
    ('u.cAcc.SetValue((uint32_t)cid, u.cAcc.GetValue((uint32_t)cid) + 1.0f);',
     (A % ('s2_p', '1')) + '            u.cAcc.SetValue((uint32_t)cid, u.cAcc.GetValue((uint32_t)cid) + 1.0f);', 1),
    ('u.qAcc.SetValue((uint32_t)cid, u.qAcc.GetValue((uint32_t)cid) + 1.0f);',
     (A % ('s2_q', '1')) + '            u.qAcc.SetValue((uint32_t)cid, u.qAcc.GetValue((uint32_t)cid) + 1.0f);', 1),
    ('RadiusCsrLoadPts<DD, FP16>(u.raw, u.halves, a.x, st, len);',
     (A % ('s2_ld', '1')) + '        RadiusCsrLoadPts<DD, FP16>(u.raw, u.halves, a.x, st, len);', 2),
    ('pSX[(uint32_t)dst] = vx;', (A % ('s4_px', '1')) + '                pSX[(uint32_t)dst] = vx;', 1),
    ('pSY[(uint32_t)dst] = vy;', (A % ('s4_py', '1')) + '                pSY[(uint32_t)dst] = vy;', 1),
    ('pSJ[(uint32_t)dst] = fj;', (A % ('s4_pj', '1')) + '            pSJ[(uint32_t)dst] = fj;', 1),
    ('pQX[(uint32_t)dst] = vx;', (A % ('s4_qx', '1')) + '            pQX[(uint32_t)dst] = vx;', 1),
    ('pQY[(uint32_t)dst] = vy;', (A % ('s4_qy', '1')) + '            pQY[(uint32_t)dst] = vy;', 1),
    ('pQJ[(uint32_t)dst] = (float)(int32_t)(st + t);',
     (A % ('s4_qj', '1')) + '            pQJ[(uint32_t)dst] = (float)(int32_t)(st + t);', 1),
    # 这两处在三元表达式里（`kW ? cidP.GetValue(...) : u.cidA.GetValue(...)`），
    # 只能包进括号用**逗号运算符**（写成语句/分号会把 `:` 弄断，前两版各编挂一次）。
    ('cidP.GetValue((uint32_t)(cidBase + pb0 + t))',
     '(' + (AC % ('s4_pcd', '1')) + ', cidP.GetValue((uint32_t)(cidBase + pb0 + t)))', 1),
    ('cidP.GetValue((uint32_t)(cidBase + (int32_t)npt + qb0 + t))',
     '(' + (AC % ('s4_qcd', '1')) + ', cidP.GetValue((uint32_t)(cidBase + (int32_t)npt + qb0 + t)))', 1),
    # ================= ⑦ stage 6 压实回写 =================
    ('DataCopyPad(u.row32, gST[(uint32_t)((q0 + tb) * rst)],',
     (A % ('s6_rd', '1')) + '            DataCopyPad(u.row32, gST[(uint32_t)((q0 + tb) * rst)],', 1),
    ('DataCopyPad(gO1[(uint32_t)((q0 + tb) * kk)], u.row64(),',
     (A % ('s6_wr', '1')) + '            DataCopyPad(gO1[(uint32_t)((q0 + tb) * kk)], u.row64(),', 1),
    # ================= ⑧ stage 3 归约 =================
    ('DataCopyPad(gPH[(uint32_t)(r * C + c0)], u.hblk[(uint32_t)((40 + r) * sLen)],',
     (A % ('s3_wp', '1')) +
     '                DataCopyPad(gPH[(uint32_t)(r * C + c0)], u.hblk[(uint32_t)((40 + r) * sLen)],', 1),
    ('DataCopyPad(gQH[(uint32_t)(r * C + c0)], u.hblk[(uint32_t)((40 + r) * sLen)],',
     (A % ('s3_wq', '1')) +
     '                DataCopyPad(gQH[(uint32_t)(r * C + c0)], u.hblk[(uint32_t)((40 + r) * sLen)],', 1),
]


def build_exe(pkg):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for it in RS.INJ:
        old, new = it[0], it[1]
        assert core.count(old) == 1, 'RS.INJ 锚点命中 %d: %s' % (core.count(old), old[:70])
        core = core.replace(old, new)
    for old, new, n in INJ:
        got = core.count(old)
        assert got == n, '锚点期望 %d 实得 %d: %s' % (n, got, old[:90])
        core = core.replace(old, new)
    parts = [
        '// auto (build/c6stage_probe.py)  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', RS.SHIMBASE, RS.SHIMTXT,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv + DUMP,
    ]
    tag = '_c6s_' + pkg
    tu = os.path.join(OUT, '_tu%s.cpp' % tag)
    exe = os.path.join(OUT, '_%s.exe' % tag)
    os.makedirs(OUT, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    t0 = time.monotonic()
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败')
    return exe, time.monotonic() - t0


def main():
    exe, cdt = build_exe(PKG)
    print('=' * 132)
    print('[c6stage_probe] %s   bn=%d   编译 %.1f s   计数器 %d 个' % (PKG, BN, cdt, len(CNT)))
    print('=' * 132)
    for (name, n, m, d, k, ign) in CASES:
        c = ab.case_of(name, n, m, d, k, 6.0, ign=bool(ign), dtype='f32',
                       seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                       same=False, bx=1, by=1, half=400)[1]
        out = os.path.join(OUT, 'c6s_%s.txt' % name)
        raw, err = ab.run(exe, c, out, BN)
        if raw is None:
            print('%-26s CRASH %s' % (name, (err or '')[-200:]))
            continue
        ok, msg, det = RS.cmp_gold(raw, c)
        st = {}
        for ln in (err or '').split('\n'):
            if ln.startswith('C6S '):
                for it in ln[4:].split():
                    kv = it.split('=', 1)
                    if len(kv) == 2 and kv[0] in CNT:
                        st[kv[0]] = int(kv[1])
            elif ln.startswith('SORT '):
                for it in ln[5:].split():
                    kv = it.split('=', 1)
                    if len(kv) == 2:
                        st['S_' + kv[0]] = int(kv[1])
        with io.open(os.path.join(OUT, 'c6s_%s.log' % name), 'w', encoding='utf-8',
                     newline='\n') as f:
            f.write((err or ''))
        q = st.get('q_qif1', 0)                      # 非 spOK 查询条数（全体 40 核）
        nq = q or 1
        print('\n%s   %s   m=%d k=%d n=%d  （伪核 %d）'
              % (name, 'PASS' if ok else 'FAIL', m, k, n, BN))
        if not ok:
            print('   DIFF %s %s' % (msg, det))
        print('   包络: 查询=%d（%.2f/核）  批=%d   Σnb=%d   spOK查询=%d  csr_ok=%d/%d'
              % (q, q / float(BN), st.get('b_cnt', 0), st.get('b_nb', 0),
                 st.get('S_csr_ok', 0), st.get('S_csr_ok', 0), BN))
        print('   %-10s %10s %10s %10s   %s' % ('量', '总', '次/查询', '次/核', '说明'))
        rows = [
            ('① qif#1', 'q_qif1', '非 spOK 逐查询循环入口'), ('① qif#2', 'q_qif2', '行写回循环入口'),
            ('① 行DMA', 'q_rowd', '96 B/次 = rst*4'), ('② pCN存', 'q_pcn', 'GM 标量存'),
            ('⑤ 命中取', 'q_hits', 'u.hits.GetValue'), ('⑤ 满行', 'q_full', 'cnt>=kk 分支'),
            ('⑤ 移位', 'q_shift', 'while 体执行'), ('⑤ 插入', 'q_ins', '最终 SetValue'),
            ('⑤ 尾比较', 'q_rmax', 'rw[kk-1] 读'), ('⑥ GMask', 'q_gmask', 'GatherMask/查询'),
            ('⑥ 批Dup', 'b_dup', 'row32 预填 -1/批'), ('⑥ 批Cmp', 'b_cmp', 'CompareScalar/批'),
            ('⑥ 批Adds', 'b_adds', 'qcb 读+Adds(d,ts)'), ('⑥ 批Mul', 'b_mul', 'Mul(w)'),
            ('⑥ 批Add', 'b_add', 'Add(dB)/批'), ('⑥ qcb读', 'b_qcb', 'u.qcb.GetValue'),
            ('③ 格', 'c_cell', 'cell 循环'), ('③ ppX', 'p_ppx', '池面 DMA'),
            ('③ ppY', 'p_ppy', '池面 DMA'), ('③ ppJ', 'p_ppj', '池面 DMA'),
            ('③ 池字节', 'p_bytes', 'B/核 累计'), ('③ cTot', 'p_ctot', 'UB 标量读'),
            ('③ cOff', 'p_coff', 'UB 标量读'), ('③ 4×Dup', 'p_dup4', 'al lane 投毒'),
            ('④ s2点', 's2_p', '点直方图累计'), ('④ s2查', 's2_q', '查询直方图累计'),
            ('④ s2载', 's2_ld', 'LoadPts(a.x)'), ('④ s4点X', 's4_px', 'GM 标量存'),
            ('④ s4点Y', 's4_py', 'GM 标量存'), ('④ s4点J', 's4_pj', 'GM 标量存'),
            ('④ s4查X', 's4_qx', 'GM 标量存'), ('④ s4查Y', 's4_qy', 'GM 标量存'),
            ('④ s4查J', 's4_qj', 'GM 标量存'), ('④ s4点cid', 's4_pcd', 'cidP 读'),
            ('④ s4查cid', 's4_qcd', 'cidP 读'), ('⑦ s6读', 's6_rd', 'gST 读 DMA'),
            ('⑦ s6写', 's6_wr', 'gO1 写 DMA'), ('⑧ s3写P', 's3_wp', '32 B 小写'),
            ('⑧ s3写Q', 's3_wq', '32 B 小写'),
        ]
        for lab, key, note in rows:
            v = st.get(key, 0)
            print('   %-10s %10d %10.3f %10.3f   %s' % (lab, v, v / float(nq), v / float(BN), note))
        print('   [SORT] ' + ' '.join('%s=%d' % (kk2[2:], vv) for kk2, vv in
                                      sorted(st.items()) if kk2.startswith('S_')))


if __name__ == '__main__':
    main()
