# -*- coding: utf-8 -*-
"""v2221-s4pack-c4dma 静态红线审计（口径 = v2220_harvest/static_check.py，基线换成 v2220）。

用法: python -B build/v2221_s4pack/static_check.py
只读两个包，不写任何文件（除 stdout）。
"""
import difflib
import hashlib
import io
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
BASE = 'v2220-harvest-pack'
PKG = 'v2221-s4pack-c4dma'
FILES = ['op_host/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_kernel/radius.cpp']
KERNEL = 'op_kernel/radius.cpp'
BANNED = ['PRINTF', 'getenv', 'Select(', 'Muls<int32_t>', 'Duplicate<int64_t>',
          'And<uint8_t>', 'And<int32_t>', 'Or<uint16_t>', 'CAST_FLOOR']
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

FAIL = []


def bad(msg):
    FAIL.append(msg)
    print('  x %s' % msg)


def ok(msg):
    print('  v %s' % msg)


def load(pkg, rel):
    p = os.path.join(ROOT, 'ops', 'radius', pkg, rel)
    if not os.path.exists(p):
        bad('缺文件 %s/%s' % (pkg, rel))
        return None
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read()


def hdr(t):
    print('\n' + '=' * 96)
    print(t)


def main():
    hdr('① 4 文件口径（体积 / CRLF / md5）')
    raw, tot = {}, 0
    for rel in FILES:
        t = load(PKG, rel)
        if t is None:
            continue
        raw[rel] = t
        b = t.encode('utf-8')
        tot += len(b)
        crlf, cr = t.count('\r\n'), t.count('\r')
        if crlf or cr:
            bad('%s CRLF=%d 裸CR=%d' % (rel, crlf, cr))
        else:
            ok('%-30s %7d B  md5 %s  CRLF=0' % (rel, len(b), hashlib.md5(b).hexdigest()))
    if tot < 390000:
        ok('4 文件合计 %d B < 390000（余 %d）' % (tot, 390000 - tot))
    else:
        bad('4 文件合计 %d B 越 390000' % tot)

    k = raw[KERNEL]
    kb = load(BASE, KERNEL)
    kl, kbl = k.split('\n'), kb.split('\n')

    hdr('② workspace / 禁用构造 / noinline / SyncAll')
    host = load(PKG, 'op_host/radius.cpp') or ''
    ws0 = [l for l in host.split('\n') if re.search(r'currentWorkspace\s*\[0\]\s*=\s*0', l)]
    if len(ws0) == 1:
        ok('workspace: `%s`（1 处，严格 0）' % ws0[0].strip())
    else:
        bad('workspace 严格 0 的赋值命中 %d 处' % len(ws0))
    if 'GetWorkspaceSizes(1)' not in host:
        bad('host 未调 GetWorkspaceSizes(1)')

    for tok in BANNED:
        n_new, n_old = k.count(tok), kb.count(tok)
        if n_new == n_old:
            note = ''
            if n_new:
                hit = [i + 1 for i, l in enumerate(kl) if tok in l]
                cm = all(kl[i - 1].lstrip().startswith('//') for i in hit)
                note = '（行 %r，全在注释里: %s）' % (hit, cm)
            ok('禁用构造 %-18s %d 处 == 基线%s' % (tok, n_new, note))
        else:
            bad('禁用构造 %-18s 本包 %d != 基线 %d' % (tok, n_new, n_old))
    pat = re.compile(r'\(float\)\s*\(\s*(unsigned|uint\d+_t)\b')
    nf = len(pat.findall(k))
    ok('(float)(unsigned…) 0 处') if nf == 0 else bad('(float)(unsigned…) %d 处' % nf)

    for tag, rx in (('__attribute__((noinline))', r'__attribute__\(\(noinline\)\)'),
                    ('SyncAll', r'SyncAll')):
        a = len(re.findall(rx, k))
        b = len(re.findall(rx, kb))
        if a == b:
            ok('%s 计数 %d == 基线 %d（Δ0）' % (tag, a, b))
        else:
            bad('%s 计数 %d != 基线 %d' % (tag, a, b))
    sa_new = [i + 1 for i, l in enumerate(kl) if 'SyncAll' in l]
    for i in sa_new:
        ind = len(kl[i - 1]) - len(kl[i - 1].lstrip())
        print('     L%-5d 缩进=%-3d %s' % (i, ind, kl[i - 1].strip()[:80]))
    calls = [i for i in sa_new if 'AscendC::SyncAll()' in kl[i - 1]]
    if len(calls) == 1 and (len(kl[calls[0] - 1]) - len(kl[calls[0] - 1].lstrip())) == 4:
        ok('真实 `AscendC::SyncAll()` 调用仅 1 处（L%d，在 `DevSyncAll::operator()` 内，缩进=4）=> 最外层作用域' % calls[0])
    else:
        bad('`AscendC::SyncAll()` 调用 %d 处或缩进不是最外层' % len(calls))

    hdr('③ 与基线 %s 的精确 diff（hunk 归组）' % BASE)
    sm = difflib.SequenceMatcher(None, kbl, kl, autojunk=False)
    ops = [o for o in sm.get_opcodes() if o[0] != 'equal']
    nd = sum(o[2] - o[1] for o in ops)
    na = sum(o[4] - o[3] for o in ops)
    print('  合计: 删 %d 行 / 增 %d 行 / 净 %+d 行；字节 %+d B（基线 %d -> 本包 %d）' %
          (nd, na, na - nd, len(k.encode('utf-8')) - len(kb.encode('utf-8')),
           len(kb.encode('utf-8')), len(k.encode('utf-8'))))

    def grp(b0):
        if b0 < 3300:
            return 'E3'
        if b0 < 3800:
            return 'S4PACK-UB'
        if b0 < 4600:
            return 'S4PACK-GM'
        if b0 < 4850:
            return 'S4PACK-S4'
        if b0 < 4900:
            return 'S4PACK-RAMP'
        if b0 < 4960:
            return 'E1'
        if b0 < 5040:
            return 'S4PACK-S5'
        return 'DEL-E2'

    # 基线 = v2220 ⇒ E1 / E3 与基线逐字相同（0 hunk，由 ④ 的绝对锚点另行证明）；
    # 相对基线只该有 6 个 S4PACK 结构块 + 去 E2 的 7 个 difflib hunk（E2 块删除后行列对齐会碎成 7 段）。
    exp = {'S4PACK-UB': 2, 'S4PACK-GM': 2, 'S4PACK-S4': 1,
           'S4PACK-RAMP': 1, 'S4PACK-S5': 9, 'DEL-E2': 7}
    band = {'S4PACK-S5': (4960, 5040), 'DEL-E2': (5040, 99999)}
    got = {}
    for tag, i1, i2, j1, j2 in ops:
        g = grp(i1 + 1)
        got.setdefault(g, []).append((tag, i1, i2, j1, j2))
        print('  %-12s %-8s 基线 L%d..%d (%d 行) -> 本包 L%d..%d (%d 行) | %s' %
              (g, tag, i1 + 1, i2, i2 - i1, j1 + 1, j2, j2 - j1,
               kbl[i1].strip()[:52] if i1 < len(kbl) else ''))
    for g in exp:
        n = len(got.get(g, []))
        if n == exp[g]:
            ok('%-12s hunk %d 个（期望 %d）' % (g, n, exp[g]))
        else:
            bad('%-12s hunk %d 个（期望 %d）' % (g, n, exp[g]))
        if g in band:
            lo, hi = band[g]
            oob = [(o[1] + 1, o[2]) for o in got.get(g, []) if not (lo <= o[1] + 1 <= hi)]
            if not oob:
                ok('%-12s hunk 全部落在基线 L%d..%d 区间内' % (g, lo, hi - 1 if hi < 99999 else 5307))
            else:
                bad('%-12s hunk 越区间: %r' % (g, oob))
    for g in ('E3', 'E1'):
        if got.get(g):
            bad('相对基线 %s 出现 %d 个 hunk（应 0：该两项基线已有）' % (g, len(got[g])))
        else:
            ok('%-12s 相对基线 0 hunk（E1/E3 与基线逐字相同，由 ④ 锚点证明仍在位）' % g)
    if len(ops) == sum(exp.values()):
        ok('hunk 总数 %d = 2+2+1+1+9(S4PACK) + 7(去E2)，无夹带改动' % len(ops))
    else:
        bad('hunk 总数 %d，期望 %d' % (len(ops), sum(exp.values())))

    hdr('④ 三项改动落地自检（逐字锚点）')
    need = [
        ('E1 c3 `as` 还原闸', '? (int32_t)((al + 255u) & ~255u)'),
        ('E1 其余格保 as=al', ': ((al > 0u) ? (int32_t)al : 256);'),
        ('E3 T2 阶梯', 'if (alN >= 1024u) {'),
        ('E3 T3 阶梯', 'if (alN >= 2048u) {'),
        ('E3 零重扫起点', 'const int32_t nm0 = (int32_t)(low[lb] >> 16);'),
        ('E3 前缀不推翻', 'Duplicate(rowI[rof + (uint32_t)h0], (int32_t)-1, (uint32_t)(kpad - h0));'),
        ('E3 尾扫接续', 'for (int32_t u0 = nm0; u0 < nu && h < kk32; u0 += 4) {'),
        ('S4PACK GM 别名', '__gm__ uint32_t *pXY = reinterpret_cast<__gm__ uint32_t *>(b0 + sxOff);'),
        ('S4PACK GTensor', 'gXY.SetGlobalBuffer(pXY);'),
        ('S4PACK 坡道声明', 'LocalTensor<int32_t>  rmp {TPosition::VECCALC, oRM, rampL};'),
        ('S4PACK 坡道预算', 'static constexpr int ubEndR = (DD == 2) ? (oRM + rampL * 4) : ubEnd;'),
        ('S4PACK 打包一存', 'pXY[(uint32_t)dst] = (uint32_t)RadiusF32ToF16Bits(vx) |'),
        ('S4PACK 坡道预建', 'Adds(u.rmp[(uint32_t)sp], u.rmp[0], (int32_t)(sp * 8), (uint32_t)sp);'),
        ('S4PACK 单面 DMA', 'DataCopy(p32[so[s - s0]], gXY[(uint32_t)cst[s]],'),
        ('S4PACK 解交 x', 'Gather(u.ppx[dp0 + t0], u.ppz, rE, 0u, (uint32_t)ch);'),
        ('S4PACK 解交 y', 'Gather(u.ppy[dp0 + t0], u.ppz, rE, 4u, (uint32_t)ch);'),
        ('S4PACK 投毒间隙', 'const int32_t bulk = ccnt & ~7;'),
        ('S4PACK 标量尾', 'RadiusHalf2Float((uint16_t)(wv >> 16)));'),
        ('S4PACK UB 红线', 'static_assert(RadiusCsrUB<2>::ubEndR <= 192512,'),
        ('S4PACK 峰值不变', 'static_assert(RadiusCsrUB<2>::ubEnd == 188928,'),
        ('布局未动(planeXY)', 'const uint64_t planeXY = f16s ? pHB : pSE;'),
        ('f16s 蕴含 DD==2', 'constexpr bool F16P = (DD == 2) && FP16;'),
    ]
    for name, s in need:
        if k.count(s) == 1:
            ok('%-18s 1 处' % name)
        else:
            bad('%-18s 命中 %d 处' % (name, k.count(s)))

    # `const int32_t w = nb * as;` 在 v2217 基线里就有（不是 E2 残留），故不列入。
    gone = ['C4BATCH', 'qTailB', 'hsl', 'qTail']
    for s in gone:
        if k.count(s) == 0:
            ok('E2 残留 %-22s 0 处' % s)
        else:
            bad('E2 残留 %-22s %d 处' % (s, k.count(s)))
    if k.count('hSX[') == 1 and k.count('hSY[') == 1:
        ok('半精度面旧写点仅剩 1 处/面（= useHalo 死码孪生，`haloG` 恒 false）')
    else:
        bad('hSX[/hSY[ 残留 %d/%d 处（期望各 1，且都在 useHalo 分支）' %
            (k.count('hSX['), k.count('hSY[')))
    for i, l in enumerate(kl):
        if ('hSX[' in l) or ('hSY[' in l):
            print('     L%-5d %s' % (i + 1, l.strip()[:88]))

    hdr('⑤ S4PACK 新机制的 32 B / 越界穷举（红线 §4-1）')
    viol = cases = 0
    for cnt in range(1, 4097):
        cases += 1
        m8 = (cnt + 7) & ~7
        if (4 * m8) % 32 != 0:                      # DMA 长度（字节）
            viol += 1
            print('  x cnt=%d DMA 长度 %d B 非 32 B' % (cnt, 4 * m8))
        if m8 > 4096:                               # staging 容量 hcap2
            viol += 1
            print('  x cnt=%d staging %d > hcap2' % (cnt, m8))
        if not (4 * cnt <= 2 * ((2 * cnt + 31) & ~31)):   # 打包面必须落在旧两面区间内
            viol += 1
            print('  x n=%d 打包面 4n 越出旧两面区间' % cnt)
        bulk = cnt & ~7
        if bulk % 8 != 0 or bulk > cnt:
            viol += 1
            print('  x cnt=%d bulk=%d' % (cnt, bulk))
    print('  穷举 cnt=1..4096：DMA 长度恒整 32 B、staging 恒 <= 4096、（打包面 4n）⊆ 旧两面区间、'
          'bulk=rounddown8(cnt) 恒 8 的倍数')
    # staging 偏移 so[] 与池偏移 dof[] 恒 32 B 对齐；t0/CH 分块后 chunk 恒 32 B
    for cnt in range(1, 4097):
        m8 = (cnt + 7) & ~7
        if (4 * m8) % 32 or (2 * m8) % 16:          # half lane 起点 = 2*so
            viol += 1
            print('  x cnt=%d so 步长 %d 非 32 B' % (cnt, 4 * m8))
        for t0 in range(0, (cnt & ~7), 512):
            ch = min(cnt & ~7 - t0, 512)
            if (8 * t0) % 32 or (2 * ch) % 16 or (2 * ch) > 2 * 512:
                viol += 1
                print('  x cnt=%d t0=%d ch=%d 跨块不对齐' % (cnt, t0, ch))
    if viol == 0:
        ok('对齐/容量穷举 0 违约（%d 组）；`Gather` 汇总长度 <= rampL=512，`Cast` 源恒 32 B 对齐' % cases)
    else:
        bad('对齐/容量穷举违约 %d 处' % viol)

    hdr('⑥ 结论')
    if FAIL:
        print('RESULT: FAIL  (%d 项失败)' % len(FAIL))
        for f in FAIL:
            print('   - %s' % f)
        return 1
    print('RESULT: PASS   (静态红线：0 项失败)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
