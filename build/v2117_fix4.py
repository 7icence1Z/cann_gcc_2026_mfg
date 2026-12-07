# -*- coding: utf-8 -*-
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
p = 'build/v2117_verify.py'
L = io.open(p, encoding='utf-8', newline='').read().split('\n')
i0 = [k for k, l in enumerate(L) if l.strip().startswith('# 段 0b')][0]
i1 = [k for k, l in enumerate(L) if l.strip().startswith('# 段 0c')][0]
NEW = r"""    # 段 0b：RadiusCsrUB 的**全部 UB 基址**在编译期求值后必须是 32 B 的整数倍（A3 的全覆盖版）
    #   做法：把 struct 里 static constexpr int NAME = EXPR; 依次按 DD=2 求值（C 三元 -> Python），
    #   再把每个 {TPosition::VECCALC, OFFSET, LEN} 的 OFFSET 求值 ⇒ 逐项断言 %32==0，并报 UB 峰值。
    _b = txt.index('struct RadiusCsrUB {')
    src = txt[_b:]
    m_end = re.search(r'\n\};', src)
    src = src[:m_end.start()] if m_end else src
    ns = {}
    for m in re.finditer(r'static constexpr int (\w+)\s*=\s*(.+?);', src):
        _e = re.sub(r'\bDD\b', '2', m.group(2))                       # 只换独立记号，别把 oDD 换成 o2
        _e = re.sub(r'\(([^()]*)\)\s*\?\s*(.+?)\s*:\s*(.+)$', r'(\2 if \1 else \3)', _e)
        try:
            ns[m.group(1)] = eval(_e, {'__builtins__': {}}, dict(ns))
        except Exception as e:      # noqa: BLE001
            bad('constexpr 求值失败 %s: %r' % (m.group(1), e))
    lt = []
    for m in re.finditer(r'LocalTensor<\s*\w+\s*>\s*(\w+)\s*\{?\s*TPosition::VECCALC\s*,\s*([^,]+),\s*([^)};]+)', src):
        try:
            o = eval(re.sub(r'\bDD\b', '2', m.group(2)) if False else
                     re.sub(r'\(([^()]*)\)\s*\?\s*(.+?)\s*:\s*(.+)$', r'(\2 if \1 else \3)',
                            re.sub(r'\bDD\b', '2', m.group(2).strip())), {'__builtins__': {}}, dict(ns))
        except Exception:           # noqa: BLE001
            o = None
        lt.append((m.group(1), o))
    offs = [(n, o) for n, o in lt if isinstance(o, int)]
    nbad = [(n, o) for n, o in offs if o % 32]
    if len(offs) >= 15:
        ok('UB 基址：%d 个 tensor 全按 DD=2 求值，%d 个 %%32 != 0' % (len(offs), len(nbad))) if not nbad else \
            bad('UB 基址非 32 B 对齐: ' + ', '.join('%s=%d' % t for t in nbad))
    else:
        bad('UB 基址解析只拿到 %d 个（应 >=15）' % len(offs))
    ub2 = ns.get('ubEnd')
    if isinstance(ub2, int):
        ok('UB 峰值 = %d B = %.1f KiB <= 188 KiB(192512)' % (ub2, ub2 / 1024.0)) if ub2 <= 192512 else \
            bad('UB 峰值 %d B 超 188 KiB' % ub2)
    _bad5 = [(nm, ns.get(nm), w) for nm, w in (('oPX', 46080), ('oHT', 144896), ('oHV', 169472),
                                               ('oR3', 172544), ('ubEnd', 188928)) if ns.get(nm) != w]
    for nm, got, w in _bad5:
        bad('%s = %s，与父包 static_assert 的 %d 不一致（UB 布局被改动了）' % (nm, got, w))
    if not _bad5:
        ok('5 个 static_assert 基准值（oPX/oHT/oHV/oR3/ubEnd）与父包一致，UB 布局未被改动')
"""
L = L[:i0] + NEW.split('\n') + L[i1:]
io.open(p, 'w', encoding='utf-8', newline='\n').write('\n'.join(L))
print('段0b rewritten')
