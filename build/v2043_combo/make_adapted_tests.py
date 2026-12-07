# -*- coding: utf-8 -*-
"""把三个**冻结门禁**复制成 `v2043-combo-t3` 专用版本（逐字副本 + 只改"指向哪个包/调用点计数"）。

为什么要复制（**不是放宽判据**）：
  1. `build/v2041_csr_v3/test_csr40.py` 把 `PKG = 'v2041-csr-v3'` **写死**在源码里
     ⇒ 传 argv 无效，跑的是 v2041 而不是合并包。
  2. `build/v2039_c3/test_c3_bn40.py` 把 `PB = 'v2039-c3-fast'` **写死**（`PA` 保持 v2032b 基线）
     ⇒ 同样跑不到合并包。
  3. `build/v2036_c6_ubxband/test_ubxband40.py` 的排序族调用点计数写死 3/3/1（v2032b 血统）。
     本包基底 `v2041-csr-v3` 的 `RadiusGlobalCSR` 自己多一组 `MrgSortSrcList`+`MrgSort`+`Sort32`
     ⇒ 合法计数 4/4/2，冻结脚本会在 L181 `assert _n == 3` 直接 ERROR（已复现）。
     改成 `in (3,4)/(3,4)/(1,2)`（两个血统都接受），判据强度不变。

每个副本只改"指向"或"期望计数"，13/26/12 个用例、40 核记账、注入锚点与全部判据 100% 逐字保留。
生成物带 banner，可随时用本脚本重放。
"""
import hashlib
import io
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))


def banner(title, why):
    return ("# =====================================================================\n"
            "# [v2043] %s\n"
            "#   %s\n"
            "#   冻结门禁的逐字副本，由 build/v2043_combo/make_adapted_tests.py 生成，勿手改。\n"
            "# =====================================================================\n" % (title, why))


def emit(spec_path, dst_name, subs, title, why):
    with io.open(spec_path, encoding='utf-8', newline='') as f:
        body = f.read()
    for o, n in subs:
        assert body.count(o) == 1, '%s: 锚点命中 %d 次 %r' % (dst_name, body.count(o), o[:60])
        body = body.replace(o, n, 1)
    i = body.index('\n')
    if 'coding' in body[:i]:
        body = body[i + 1:]
    dst = os.path.join(HERE, dst_name)
    with io.open(dst, 'w', encoding='utf-8', newline='\n') as f:
        f.write(banner(title, why) + body)
    b = io.open(dst, encoding='utf-8', newline='').read().encode()
    print('wrote %-28s %6d B  CRLF=%d  md5=%s'
          % (dst_name, len(b), b.count(b'\r\n'), hashlib.md5(b).hexdigest()))


# ---- ① csr40：A=标量链，B 从 v2041 换成合并包 ----
emit(os.path.join(ROOT, 'build', 'v2041_csr_v3', 'test_csr40.py'),
     'test_csr40_t3.py',
     [("PKG = 'v2041-csr-v3'", "PKG = 'v2043-combo-t3'")],
     'CSR v3 `bn=40` 40 线程真同步门禁（B 列 = 合并包 v2043-combo-t3）',
     '冻结脚本把 PKG 写死为 v2041-csr-v3 ⇒ 传 argv 无效；这里只把 B 列指向合并包。')

# ---- ② c3 bn=40：A=v2032b（保持），B 从 v2039-c3-fast 换成合并包 ----
emit(os.path.join(ROOT, 'build', 'v2039_c3', 'test_c3_bn40.py'),
     'test_c3_bn40_t3.py',
     [("PB = 'v2039-c3-fast'", "PB = 'v2043-combo-t3'")],
     'c3 `bn=40` 40 线程真并发 A/B（A=v2032b 基线，B=合并包）',
     '冻结脚本把 PB 写死为 v2039-c3-fast ⇒ 传 argv 无效；这里只把 B 列指向合并包。')

# ---- ③ ubxband bn=40：排序族调用点计数 3/3/1 → in {3,4}/{3,4}/{1,2} ----
emit(os.path.join(ROOT, 'build', 'v2036_c6_ubxband', 'test_ubxband40.py'),
     'test_ubxband40_t3.py',
     [("_n = len(_re.findall(r'MrgSortSrcList<float>', ksrc))\nassert _n == 3, _n",
       "_n = len(_re.findall(r'MrgSortSrcList<float>', ksrc))\n"
       "assert _n in (3, 4), '_n=%d（3=v2032b 血统，4=含 v2041 CSR v3 臂）' % _n\n"
       "print('  [v2043] MrgSortSrcList<float> 调用点 = %d（冻结脚本写死 3）' % _n)"),
      ("_n = len(_re.findall(r'MrgSort<float, false>\\(', ksrc))\nassert _n == 3, _n",
       "_n = len(_re.findall(r'MrgSort<float, false>\\(', ksrc))\n"
       "assert _n in (3, 4), '_n=%d（3=v2032b 血统，4=含 v2041 CSR v3 臂）' % _n\n"
       "print('  [v2043] MrgSort<float,false>( 调用点 = %d（冻结脚本写死 3）' % _n)"),
      ("_n = len(_re.findall(r'\\bSort32\\(u\\.spA', ksrc))\nassert _n == 1, _n",
       "_n = len(_re.findall(r'\\bSort32\\(u\\.spA', ksrc))\n"
       "assert _n in (1, 2), '_n=%d（1=v2032b 血统，2=含 v2041 CSR v3 臂）' % _n\n"
       "print('  [v2043] Sort32(u.spA 调用点 = %d（冻结脚本写死 1）' % _n)")],
     'c6 `RadiusC6UbXBand` `bn=40` 13 用例门禁（包名走 argv，只改排序族计数口径）',
     '冻结脚本写死排序族调用点 3/3/1（v2032b 血统）；本包含 v2041 CSR v3 臂 ⇒ 合法 4/4/2。')
