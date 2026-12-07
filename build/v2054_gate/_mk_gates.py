# -*- coding: utf-8 -*-
"""[_mk_gates] 把三个 ms 模块专属门禁派生到本目录，PKG 指向 `v2054-us4-ycast`。

冻结区（`build/v2047_c3/`、`build/v2051_csr/`、`build/v2052_c6/`）**一个字节都不动**；这里只做
**机械替换 + 一处判据收紧**，落点是本目录（`build/v2054_gate/`，正好在仓根下两层 ⇒ 它们源码里的
`ROOT = join(HERE, '..', '..')` 仍然解析到仓根，OUTD 自动落到本目录的子目录里，互不串味）。

改动逐条：
  ① `build/v2047_c3/test_c3_fp16.py` → `t_c3.py`：`PKG = 'v2047-c3-fp16'` → `'v2054-us4-ycast'`。
  ② `build/v2051_csr/test_v2051.py` → `t_csr.py`：`PKG = 'v2051-csr-top12'` → `'v2054-us4-ycast'`。
  ③ `build/v2052_c6/test_v2052.py` → `t_c6.py`：
       `PKG_NEW = 'v2052-c6-tmpl'` → `'v2054-us4-ycast'`
       `PKG_PAR = 'v2045-csr-v4'` → `'v2053-t6-combo'`（= 本包血统）
     **判据收紧（唯一一处非机械改动）**：原脚本断言"B 相对 PAR 的 `Δvec`/`Δbar` == `mech_model(...)`
     算出的 rowI 模板收益"。血统 v2053 **已经含** rowI 模板 ⇒ 相对血统的正确期望是 **Δ ≡ 0 / Δ ≡ 0**
     （本包相对血统不许新增任何向量原语或屏障）。故把 `mech_model(h512, m, k)` 的两处调用改成 `(0, 0)`
     并保留 `cmp/gmsk/cmplane/gmsklane == PAR` 全部逐项相等断言不变 —— 这是比原脚本**更严**的门。

用法: python -B build\\v2054_gate\\_mk_gates.py
"""
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
PKG = 'v2054-us4-ycast'


def derive(src_rel, dst_name, subs):
    src = os.path.join(ROOT, *src_rel.split('/'))
    txt = io.open(src, encoding='utf-8', newline='').read()
    assert '\r\n' not in txt, src
    for old, new, cnt in subs:
        n = txt.count(old)
        assert n == cnt, '%s: %r 出现 %d 次（期望 %d）' % (dst_name, old, n, cnt)
        txt = txt.replace(old, new)
    dst = os.path.join(HERE, dst_name)
    with io.open(dst, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    print('  %-10s <- %-40s %6d B' % (dst_name, src_rel, len(txt.encode('utf-8'))))


print('== 派生 ms 模块门禁 ==')
derive('build/v2047_c3/test_c3_fp16.py', 't_c3.py', [
    ("PKG = 'v2047-c3-fp16'", "PKG = '%s'" % PKG, 1),
])
derive('build/v2051_csr/test_v2051.py', 't_csr.py', [
    ("PKG = 'v2051-csr-top12'", "PKG = '%s'" % PKG, 1),
])
derive('build/v2052_c6/test_v2052.py', 't_c6.py', [
    ("PKG_NEW = 'v2052-c6-tmpl'", "PKG_NEW = '%s'" % PKG, 1),
    ("PKG_PAR = 'v2045-csr-v4'", "PKG_PAR = 'v2053-t6-combo'", 1),
    # 血统已含 rowI 模板 ⇒ 相对血统的期望是 Δ ≡ 0（见文件头 ③）
    ("dv_exp, db_exp = mech_model(h512, m, k)", "dv_exp, db_exp = 0, 0   # PAR=v2053 已含 rowI 模板", 1),
])
print('RESULT: OK')
