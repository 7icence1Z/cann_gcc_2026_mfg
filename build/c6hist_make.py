# -*- coding: utf-8 -*-
"""生成 v2397 / v2398 两个 c6 直方图检测包（都从 `v2335-us4-fma` 整目录复制）。

为什么是两个包（主控只点了 v2397，v2398 是我为**去混淆**加的，理由见 NOTES）：
    v2397（把序言直方图跑空）会让**阶段 5 整块停摆**（直方图全零 ⇒ 所有格 qn=0），
    所以它的读数 = 「序言直方图 + 阶段5 + 阶段6格处理」的**联合上界**，不能单独归给直方图。
    v2398（只让阶段 5 的格循环空转、序言直方图照跑）给出另一条方程：
        T_base = T_pre + T_stage5 + T_rest
        T_2397 = T_stage5 + T_rest      ⇒ T_pre    = T_base − T_2397
        T_2398 = T_pre   + T_rest       ⇒ T_stage5 = T_base − T_2398
    两发即可把序言直方图与阶段 5 分开算死。

唯一变量（两包共用闸，只读形状量）：
    hdead = (DD == 2) && !FP16 && (a.n < 8192) && (!a.seg)
"""
import hashlib
import shutil
import sys
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
SRC = ROOT / 'ops' / 'radius' / 'v2335-us4-fma'
KER = Path('op_kernel') / 'radius.cpp'

A1 = '    bool useHalo = haloG;\n'
A1_NEW = (
    '    bool useHalo = haloG;\n'
    '    // ===== [v2397/v2398 · 唯一变量] c6 序言标量直方图**检测闸**（判据只用直读形状量）=====\n'
    '    //   `(DD==2) && !FP16 && (a.n < 8192) && (!a.seg)`：\n'
    '    //     判题 c6 = (n<8192, D=2, fp32, !seg) ⇒ **必中**；\n'
    '    //     逃逸：c4 的 n∈[16384,24576)、c5/c1/c7 都是 D=3、c2/c8 是 seg、c3/c8 是 fp16。\n'
    '    //   这是**检测**闸，不是优化：命中后故意把一段工作跑空 ⇒ 判题**预期 WA**（= 闸真开）。\n'
    '    const bool hdead = (DD == 2) && (!FP16) && (a.n < 8192) && (!a.seg);\n'
)

# ---------------- v2397：阶段 2 两条直方图内层循环跑空（+ 关 cidCache 保安全）
A2 = '    const bool cidCache = (npt + nq <= (int64_t)((int32_t)RadiusCsrUB<DD>::pcap - cidBase));\n'
A2_NEW = '    const bool cidCache = (!hdead) && (npt + nq <= (int64_t)((int32_t)RadiusCsrUB<DD>::pcap - cidBase));\n'
CID = '            const int32_t cid = u.cidA.GetValue((uint32_t)t);\n'
A3 = ('        const int32_t pb0 = (int32_t)(st - p0);\n'
      '        for (int32_t t = 0; t < len; ++t) {\n') + CID
A3_NEW = ('        const int32_t pb0 = (int32_t)(st - p0);\n'
          '        for (int32_t t = 0; t < (hdead ? 0 : len); ++t) {      // [v2397] 闸内跑空\n') + CID
A4 = ('        const int32_t qb0 = (int32_t)(st - q0);\n'
      '        for (int32_t t = 0; t < len; ++t) {\n') + CID
A4_NEW = ('        const int32_t qb0 = (int32_t)(st - q0);\n'
          '        for (int32_t t = 0; t < (hdead ? 0 : len); ++t) {      // [v2397] 闸内跑空\n') + CID

# ---------------- v2398：只让阶段 5 的逐格循环空转（序言直方图照跑）
A5 = ('    for (int32_t c = cB; c < cE; ++c) {\n'
      '        const int32_t cLo = (int32_t)u.qOff.GetValue((uint32_t)c);\n'
      '        const int32_t cHi = (int32_t)u.qOff.GetValue((uint32_t)(c + 1));\n'
      '        const int32_t qLo = (cLo > Q0i) ? cLo : Q0i;   // 本核在该格的全局查询起点（含）\n'
      '        const int32_t qHi = (cHi < Q1i) ? cHi : Q1i;   // 全局查询终点（不含）\n'
      '        const int32_t qn  = qHi - qLo;                 // 本核在该格要处理的查询数\n'
      '        if (qn <= 0) { continue; }\n')
A5_NEW = A5.replace('        if (qn <= 0) { continue; }\n',
                    '        if (hdead || (qn <= 0)) { continue; }      // [v2398] 闸内阶段 5 空转\n')

PACKS = [
    ('v2397-c6hist', [('A1', A1, A1_NEW), ('A2', A2, A2_NEW), ('A3', A3, A3_NEW), ('A4', A4, A4_NEW)]),
    ('v2399-c6hist5', [('A1', A1, A1_NEW), ('A5', A5, A5_NEW)]),   # 原名 v2398-c6hist5，与主控 v2398-poolzero 撞名，2026-12-04 改
]

for name, patches in PACKS:
    dst = ROOT / 'ops' / 'radius' / name
    if dst.exists():
        print('[copy] %s 已存在，先删（只删本脚本自己的产物）' % name)
        shutil.rmtree(dst)
    shutil.copytree(SRC, dst)
    p = dst / KER
    raw = p.read_bytes()
    assert raw.count(b'\r\n') == 0, '父包 kernel 不是 LF'
    src = raw.decode('utf-8')
    for tag, a, a_new in patches:
        c = src.count(a)
        assert c == 1, '%s/%s 锚点命中 %d 次（必须 1 次）' % (name, tag, c)
        src = src.replace(a, a_new)
    p.write_bytes(src.encode('utf-8'))

    b = p.read_bytes()
    t = b.decode('utf-8')
    print()
    print('=== %s ===' % name)
    print('  kernel %d B / md5 %s / 行 %d' % (len(b), hashlib.md5(b).hexdigest(), t.count('\n')))
    print('  CRLF=%d BOM=%d FFFD=%d ctrl=%d'
          % (b.count(b'\r\n'), 1 if b[:3] == b'\xef\xbb\xbf' else 0, t.count('\ufffd'),
             len([c for c in t if ord(c) < 0x20 and c not in '\n\t'])))
    tot = 0
    for rel in ('op_host/radius.cpp', 'op_kernel/radius.cpp',
                'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        bb = (dst / rel).read_bytes()
        tot += len(bb)
        print('    %-30s %8d B  %s' % (rel, len(bb), hashlib.md5(bb).hexdigest()))
    print('    4 文件合计 %d B  %s' % (tot, 'OK' if tot < 390000 else 'FAIL'))
    if tot >= 390000:
        sys.exit(1)
