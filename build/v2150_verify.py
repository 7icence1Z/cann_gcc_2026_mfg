# -*- coding: utf-8 -*-
"""v2150-c4c5-newfam 门禁 —— 复用 `build/v2145_verify.py`（它又派生自 v2142 / v2134）。

本包的性质（**必须先读**）：`op_kernel/radius.cpp` **与 v2136-c2-thin-unlock 逐字节相同**。
  它是"换族候选的装载载体 + 分析存档"，**不是**候选包。
  理由：`build/v2150_compare/REPORT.md` §3.3/§4/§5 用标度律证明三族天花板分别只有
  1.07×/1.20×（族 1）、1.07×/1.46×（族 2）、0.05×/0.1×（族 3），全部 < 2×。
  在没有任何本机 µs 测量能力的前提下，往 314 KB 的 kernel 里塞未验证的大改 = 违反 AGENTS §5.6 / §9.⑤。
  ⇒ 本脚本因此做三件事：
     ① 静态红线 + **血统逐字节自检**（证明包确实是父包的忠实载体，可安全作为下次改动的基线）；
     ② 29 用例三向对拍（B == P，证明整套装置对 v2150 装载有效）；
     ③ c4 / c5 **判题拓扑 bn=40 全矩阵**：逐字节 B == P + 每核 ok=40/40 + Σnq == m
        + unwritten=0 + viol=0 + 插桩计数器（AGENTS §9 规则 ⑳）。

用法：`python -X utf8 -B build/v2150_verify.py [--only 0,2,3] [--quick]`
"""
import importlib.util
import io
import os
import re
import sys

RE_WS = re.compile(r'currentWorkspace\[0\]\s*=\s*([^;]+);')

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
_spec = importlib.util.spec_from_file_location('v2145_verify', os.path.join(HERE, 'v2145_verify.py'))
V5 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(V5)
W = V5.W                     # 底层装置（v2142_verify），compose/run_one/csr_parse 全在这里

PKG = 'v2150-c4c5-newfam'
PARENT = 'v2136-c2-thin-unlock'
PKGDIR = os.path.join(ROOT, 'ops', 'radius', PKG)
PARDIR = os.path.join(ROOT, 'ops', 'radius', PARENT)
KERNEL = os.path.join(PKGDIR, 'op_kernel', 'radius.cpp')
HOST = os.path.join(PKGDIR, 'op_host', 'radius.cpp')
KERNEL_P = os.path.join(PARDIR, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, 'v2150_out')

W.PKG, W.PARENT, W.PKGDIR, W.PARDIR = PKG, PARENT, PKGDIR, PARDIR
W.KERNEL, W.HOST, W.KERNEL_P, W.OUTD = KERNEL, HOST, KERNEL_P, OUTD
W.V.PKG = PKG
os.makedirs(OUTD, exist_ok=True)

fail = W.fail
FILES4 = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
          'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']
BANNED = ['PRINTF', 'getenv', 'DumpTensor', 'printf(', 'std::cout']
SIZE_CAP = 390000

# 判题拓扑矩阵。
# ⚠️ `m` / `k` 必须按判题口径给足，否则 `RadiusGlobalCSR` 的容量闸门
#    `hB + nqA*qStep + npA*pSE + 32 <= 8*m*k`（v2145 §6，hB = 1280 + 320*C）直接失败
#    ⇒ `ok=0/40`，CSR 臂**一次都不会进**（本脚本第一版就踩了这个：
#    m=512 时 c4 的 hB=328960 > 8*512*32=131072）。密档 `r=2.0` 的 m 仍缩到 512
#    （每查询候选 = n，全命中 ⇒ CPU shim 会爆），该三例**预期不进臂**，只需 B==P。
CASES = [
    ('c4-r011', 20480, 2048, 2, 32, 0.1,   0, 1, 0),
    ('c4-r0126', 20480, 2048, 2, 32, 0.126, 0, 1, 0),
    ('c4-dense', 20480, 512, 2, 32, 2.0,   0, 1, 0),
    ('c5-r011', 61440, 5120, 3, 64, 0.1,   1, 0, 0),
    ('c5-r0126', 61440, 5120, 3, 64, 0.126, 1, 0, 0),
    ('c5-dense', 61440, 512, 3, 64, 2.0,   1, 0, 0),
]


def md5_of(p):
    import hashlib
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


# ============================================================ §0 静态红线 + 血统自检
def part0_static():
    print('\n=== 0) 静态红线 + 血统逐字节自检 ===')
    bad = 0
    for rel in FILES4:
        p = os.path.join(PKGDIR, rel)
        if not os.path.isfile(p):
            fail('0 缺文件 %s' % rel)
            bad += 1
            continue
        raw = open(p, 'rb').read()
        n_cr = raw.count(b'\r\n')
        print('  %-34s %7d B  crlf=%d  md5=%s' % (rel, len(raw), n_cr, md5_of(p)))
        if rel.endswith('.cpp') or rel.endswith('.h'):
            if len(raw) >= SIZE_CAP:
                fail('0 %s 体积 %d >= %d（编译超时红线）' % (rel, len(raw), SIZE_CAP))
                bad += 1
            if n_cr:
                fail('0 %s CRLF %d 处（A6 红线）' % (rel, n_cr))
                bad += 1
            if raw.startswith(b'\xef\xbb\xbf'):
                fail('0 %s 有 UTF-8 BOM' % rel)
                bad += 1
            txt = raw.decode('utf-8', 'replace')
            ctrl = [c for c in txt if ord(c) < 0x20 and c not in '\n\t']
            if ctrl:
                fail('0 %s 控制字符 %d 个（首个 0x%02x）' % (rel, len(ctrl), ord(ctrl[0])))
                bad += 1
            for b in BANNED:
                if b in txt:
                    fail('0 %s 命中禁用串 %r' % (rel, b))
                    bad += 1
    # workspace 必须严格 0
    hs = W.read_txt(HOST)
    ws = RE_WS.findall(hs)
    if not ws:
        fail('0 host 里找不到 currentWorkspace[0] 赋值')
        bad += 1
    for e in ws:
        if e.strip() != '0':
            fail('0 currentWorkspace[0] = %r，必须严格 0' % e.strip())
            bad += 1
    print('  workspace 赋值：%s' % (', '.join(e.strip() for e in ws) or '(无)'))

    # ---- 血统自检：本包声明为父包的忠实载体 => 4 个文件都必须逐字节相同 ----
    print('  血统自检（本包声明 = 父包忠实载体）：')
    ndiff = 0
    for rel in FILES4:
        a = os.path.join(PKGDIR, rel)
        b = os.path.join(PARDIR, rel)
        if not os.path.isfile(b):
            fail('0 父包缺 %s' % rel)
            bad += 1
            continue
        same = md5_of(a) == md5_of(b)
        print('    %-34s %s' % (rel, 'IDENTICAL' if same else 'DIFFERS'))
        if not same:
            ndiff += 1
    if ndiff:
        fail('0 有 %d 个文件与父包不同 —— 本包声明为"未接臂的载体"，必须逐字节相同；'
             '若你已接臂，请把本断言改成"仅 kernel 允许不同 + 变异体见火"' % ndiff)
        bad += 1
    else:
        print('  ⇒ 载体一致：本包可作为下一炮改动的已验证基线（B == P 在构造上成立）。')
    if bad:
        fail('0 共 %d 处静态问题' % bad)
    else:
        print('  0) PASS')
    return bad == 0


# ============================================================ §2 bn=40 c4/c5 全矩阵
def part2_matrix():
    print('\n=== 2) c4 / c5 判题拓扑 bn=40 全矩阵（B vs P 逐字节 + 插桩计数器） ===')
    exB = W.compose('V2150B', True, KERNEL)
    exP = W.compose('V2150P', True, KERNEL_P)
    if not (exB and exP):
        return False
    npass = nfail = 0
    arms = 0
    pat = os.environ.get('V2150_CASE', '')
    cases = [c for c in CASES if (not pat) or (pat in c[0])]
    for (name, n, m, d, k, r, f16, ign, same) in cases:
        bB, cB, eB = W.run_one(exB, n, m, d, k, r, f16, ign, same, 0, name + '.B', 40)
        bP, cP, eP = W.run_one(exP, n, m, d, k, r, f16, ign, same, 0, name + '.P', 40)
        line = '  %-10s n=%-6d m=%-4d d=%d f16=%d k=%-3d r=%.3f ' % (name, n, m, d, f16, k, r)
        ok = True
        if bB is None or bP is None:
            print(line + 'CRASH  B=%s P=%s' % ((eB or '')[-120:], (eP or '')[-120:]))
            fail('2 %s 运行失败' % name)
            nfail += 1
            continue
        if cB['ok'] not in (0, 40):
            line += ' okMIX=%d' % cB['ok']
            ok = False
        if cB['ok'] == 40:
            arms += 1
        if cB['nqsum'] != m:
            line += ' nq=%d!=%d' % (cB['nqsum'], m)
            ok = False
        if cB['unwritten0'] or cB['unwritten1']:
            line += ' unw=%d/%d' % (cB['unwritten0'], cB['unwritten1'])
            ok = False
        if cB['viol']:
            line += ' viol=%d' % cB['viol']
            ok = False
        if bB != bP:
            lim = min(len(bB), len(bP))
            p0 = next((t for t in range(lim) if bB[t] != bP[t]), lim)
            line += ' B!=P@%d' % p0
            ok = False
        # 插桩计数器（AGENTS §9 ⑳：只报"六门全绿"不合格）
        line += ' | ok=%d/40 nqsum=%d sort32=%d mrgsort=%d' % (
            cB['ok'], cB['nqsum'], cB.get('sort32', -1), cB.get('mrgsort', -1))
        line += ' %s' % ('PASS' if ok else 'FAIL')
        print(line)
        if ok:
            npass += 1
        else:
            nfail += 1
            fail('2 %s' % line.strip())
    print('  bn=40 矩阵 %d 例：PASS %d / FAIL %d；进 CSR 臂 %d 例' % (len(cases), npass, nfail, arms))
    if arms == 0:
        fail('2 没有一例进 CSR 臂 ⇒ 本矩阵对 CSR 路径零覆盖'
             '（AGENTS §9 ⑳ 的"门禁无覆盖力"陷阱：全绿可能意味着什么都没测）')
        return False
    print('  ⚠️ 本包 kernel 与父包逐字节相同 ⇒ 本矩阵的"通过"只证明**装置对 v2150 装载有效**，')
    print('     不证明任何新机制 —— 新机制的证据必须由真正接臂的那一炮提供（含变异体见火）。')
    return nfail == 0 and npass == len(cases)


# ============================================================ §3 29 用例三向对拍
def part3_suite():
    print('\n=== 3) 29 用例三向对拍（本包 B vs 父包 P，只证语义） ===')
    W.part3_suite()
    return True


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    only = '0,2,3'
    for i, a in enumerate(sys.argv):
        if a == '--only' and i + 1 < len(sys.argv):
            only = sys.argv[i + 1]
    sel = set(x.strip() for x in only.split(',') if x.strip())
    print('v2150-c4c5-newfam 门禁（parts: %s）' % ','.join(sorted(sel)))
    print('包：%s    父包：%s' % (PKG, PARENT))
    ok = True
    if '0' in sel:
        ok = part0_static() and ok
    if '2' in sel:
        ok = part2_matrix() and ok
    if '3' in sel:
        ok = part3_suite() and ok
    print('\n===== RESULT: %s =====' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
