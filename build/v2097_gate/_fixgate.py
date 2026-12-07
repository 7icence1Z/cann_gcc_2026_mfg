# -*- coding: utf-8 -*-
"""把 gate_v2097_csr.py 里 FUSE_PATCH 的断言块换成 Lever-B 语义（nosok <=> fus）。"""
import io

P = r"D:\cann_gcc_2026_mfg\build\v2097_gate\gate_v2097_csr.py"
with io.open(P, "r", encoding="utf-8", newline="") as f:
    t = f.read()

i0 = t.index('     "        # ---- [v2097 \u00b7 A-safe]')
tail = 'for _c in CASES if _c[10])))\\n"\n'
i1 = t.index(tail, i0)
i1 += len(tail)

NEW = '''     "        # ---- [v2097 \u00b7 Lever B] `!spOK` \u6279\u5904\u7406\u7684**\u771f\u5b9e\u6267\u884c\u8bc1\u636e** ----\\n"
     "        #   \u63a2\u9488 14 = `!spOK` \u6279\uff08\u9636\u6bb5 5 \u6279\u5185 `GatherMask` \u4e00\u6b21\u53d1\u5b8c + \u4e00\u6b21 V\u2192S\uff09\u771f\u6267\u884c\u6b21\u6570\uff0840 \u6838\u6c42\u548c\uff09\uff1b\\n"
     "        #   \u63a2\u9488 1  = `!spOK` \u683c\u4e2a\u6570\u3002\u5224\u636e\uff08\u53ea\u5bf9\u771f\u8fdb CSR \u7684\u7528\u4f8b\uff09\uff1a`nosok > 0` \u21d4 `fus > 0`\u3002\\n"
     "        _fu_bad = 0\\n"
     "        _fu_on = []; _fu_off = []\\n"
     "        for _c in CASES:\\n"
     "            if not _c[10]:\\n"
     "                continue\\n"
     "            _ns = NOSOK.get(_c[0], -1); _fs = FUSE.get(_c[0], -1)\\n"
     "            if _ns >= 0 and _fs >= 0 and ((_ns > 0) == (_fs > 0)):\\n"
     "                (_fu_on if _ns > 0 else _fu_off).append(_c[0])\\n"
     "            else:\\n"
     "                _fu_bad += 1\\n"
     "                print('  FAIL\uff1a[v2097 \u00b7 Lever B] %s \u7684 nosok=%r fus=%r\uff08\u5e94 nosok>0 \u21d4 fus>0\uff09'\\n"
     "                      % (_c[0], _ns, _fs))\\n"
     "        if _fu_bad:\\n"
     "            bad += _fu_bad\\n"
     "        else:\\n"
     "            print('  Lever B \u6267\u884c\u8bc1\u636e\uff1a[v2097] nosok>0 \u4e14 fus>0 = %d \u4f8b\uff1bnosok==0 \u4e14 fus==0 = %d \u4f8b\uff1b'\\n"
     "                  '\u9010\u4f8b (nosok,fus) = %s'\\n"
     "                  % (len(_fu_on), len(_fu_off),\\n"
     "                     ' '.join('%s=(%d,%d)' % (_c[0], NOSOK.get(_c[0], -1), FUSE.get(_c[0], -1))\\n"
     "                              for _c in CASES if _c[10])))\\n"
'''

t2 = t[:i0] + NEW + t[i1:]
with io.open(P, "w", encoding="utf-8", newline="\n") as f:
    f.write(t2)
print("spliced", len(t), "->", len(t2), "CRLF", t2.count("\r\n"))
import py_compile
py_compile.compile(P, doraise=True)
print("py_compile OK")
