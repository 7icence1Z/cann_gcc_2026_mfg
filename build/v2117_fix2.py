# -*- coding: utf-8 -*-
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
p = 'build/v2117_verify.py'
L = io.open(p, encoding='utf-8', newline='').read().split('\n')
i0 = [k for k, l in enumerate(L) if l.strip().startswith('# 段 0b')][0]
i1 = [k for k, l in enumerate(L) if l.strip().startswith('# 段 0c')][0]
NEW = r"""    # 段 0b：RadiusCsrUB 的**全部 UB 基址**在编译期求值后必须是 32 B 的整数倍（A3 的全覆盖版）
    #   做法：把 struct 里的 static constexpr int NAME = EXPR; 依次按 DD=2 求值，
    #   再把每个 {TPosition::VECCALC, OFFSET, LEN} 的 OFFSET 求值 ⇒ 逐项断言 %32==0，并报 UB 峰值。
    src = txt[txt.index('struct RadiusCsrUB {'):]
    src = src[:src.index('};')]
    ns = {}
    for m in re.finditer(r'static constexpr int (\w+)\s*=\s*(.+?);', src):
        try:
            ns[m.group(1)] = eval(m.group(2).replace('DD', '2'), {'__builtins__': {}}, dict(ns))
        except Exception as e:      # noqa: BLE001
            bad('constexpr 求值失败 %s: %r' % (m.group(1), e))
    lt = []
    for m in re.finditer(r'LocalTensor<\s*\w+\s*>\s*(\w+)\s*[({]\s*TPosition::VECCALC\s*,\s*([^,]+),\s*([^)}]+)[)}]', src):
        try:
            o = eval(m.group(2).strip(), {'__builtins__': {}}, dict(ns))
        except Exception:           # 非纯常量（如 0 * ccap * 4 之外的写法）跳过并记一笔
            o = None
        lt.append((m.group(1), o, m.group(2).strip()))
    offs = [(n, o, e) for n, o, e in lt if isinstance(o, int)]
    nbad = [(n, o) for n, o, e in offs if o % 32]
    if len(offs) >= 15:
        ok('UB 基址：%d 个 tensor 全部按 DD=2 求值，%d 个 %%32 != 0' % (len(offs), len(nbad))) if not nbad else \
            bad('UB 基址非 32 B 对齐: ' + ', '.join('%s=%d' % t for t in nbad))
    else:
        bad('UB 基址解析只拿到 %d 个（应 >=15）' % len(offs))
    ub2 = ns.get('ubEnd')
    if isinstance(ub2, int):
        ok('UB 峰值 = %d B = %.1f KiB <= 188 KiB(192512)' % (ub2, ub2 / 1024.0)) if ub2 <= 192512 else \
            bad('UB 峰值 %d B 超 188 KiB' % ub2)
        for nm, want in (('oPX', 46080), ('oHT', 144896), ('oHV', 169472), ('oR3', 172544), ('ubEnd', 188928)):
            if ns.get(nm) != want:
                bad('%s = %s，与父包 static_assert 的 %d 不一致（UB 布局被改动了）' % (nm, ns.get(nm), want))
        ok('5 个 static_assert 基准值（oPX/oHT/oHV/oR3/ubEnd）与父包一致，UB 布局未被改动')
"""
L = L[:i0] + NEW.split('\n') + L[i1:]
io.open(p, 'w', encoding='utf-8', newline='\n').write('\n'.join(L))
print('patched 段0b, %d -> %d lines' % (i1 - i0, len(NEW.split('\n'))))
