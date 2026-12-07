# -*- coding: utf-8 -*-
"""v2157 KEYFIX8 —— 把 `kAny`（本包**新增**的那条准入）收窄到 `k % 8 == 0`。

依据（本次 40 核实测）：
  * `kW = (k & 7) != 0` 的形状里，host 给的 `gQJ`（排序位置 -> 全局查询 id）是**非恒等置换**
    ⇒ `out` 两个面都是 id 索引，`o0` 必须按 id 逐行落盘；
  * 阶段 6 里"按 id 逐行落盘"拿不到稳定 id（栈数组 / `u.sramp` / 逐行读 `u.qif` 四个变体，
    本地 40 线程下都出现 `unwritten0 != 0` 或野写 FAULT，且每次读数不同）⇒ **放弃这条**；
  * 于是 `o0` 与 `o1` 一样按**位置**连续写 —— 只对**恒等置换**（即 `k % 8 == 0`）正确。
  ⇒ 新增许可只放 `!kW`（`k ∈ {8,16,...,56}`）；`kW` 交给**逐字未改**的 `csr_legacy`（v2136 判题 8/8 过的那条线），
    既不给新形状引入未知语义，也不改父包已证的形状。

host `kAny_h` 与这里逐字镜像。
"""
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = os.environ.get('PKG', 'v2157-c6-csr-optc')
K = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
H = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_host', 'radius.cpp')

# ---- kernel ----
s = io.open(K, encoding='utf-8', newline='').read()
A = '''    const bool kAny = ((DD == 2) && !FP16 && (a.k >= 1) && (a.k <= 63) &&
                       (a.n >= 256) && (a.n <= 8192));'''
B = '''    //   [v2157 \u00b7 KEYFIX8] 追加 `(a.k & 7) == 0`：本包新增许可只放 `kW == false` 的形状。
    //   \u7406\u7531\uff1ahost \u5bf9 `kW` \u5f62\u72b6\u8f93\u51fa\u7684 `gQJ`\uff08\u6392\u5e8f\u4f4d\u7f6e -> \u5168\u5c40\u67e5\u8be2 id\uff09\u662f**\u975e\u6052\u7b49\u7f6e\u6362**\uff0c
    //   \u800c `out` \u4e24\u4e2a\u9762\u90fd\u6309 id \u7d22\u5f15 \u21d2 `o0` \u5fc5\u987b\u9010\u884c\u6309 id \u843d\u76d8\uff1b\u672c\u5305\u5728 40 \u7ebf\u7a0b\u672c\u5730\u73af\u5883\u4e0b
    //   \u62ff\u4e0d\u5230\u7a33\u5b9a id\uff08\u56db\u4e2a\u53d6\u6cd5\u5747\u5931\u8d25\uff09\u21d2 **\u5b81\u53ef\u56de\u9000\u5236\u91cf\u94fe\uff0c\u4e0d\u62ff\u9519\u7ed3\u679c\u53bb\u5224\u9898**\u3002
    //   `kW` \u5f62\u72b6\u4ecd\u7531\u4e0b\u9762**\u9010\u5b57\u672a\u6539**\u7684 `csr_legacy` \u65e7\u95e8\u51b3\u5b9a\uff08v2136 \u5df2\u5224\u9898 8/8 \u8fc7\uff09\u3002
    const bool kAny = ((DD == 2) && !FP16 && ((a.k & 7) == 0) && (a.k >= 1) && (a.k <= 63) &&
                       (a.n >= 256) && (a.n <= 8192));'''
assert s.count(A) == 1, 'kernel kAny count=%d' % s.count(A)
s = s.replace(A, B)
io.open(K, 'w', encoding='utf-8', newline='\n').write(s)
print('kernel OK bytes=%d' % len(s))

# ---- host ----
h = io.open(H, encoding='utf-8', newline='').read()
A2 = '''        const bool kAny_h = csr_frame && (dtype_x == ge::DT_FLOAT) && (d == 2) &&
                            (k >= 1) && (k <= 63) && (n >= 256) && (n <= 8192) &&
                            (m >= 512) && (m <= 163840);'''
B2 = '''        //   [v2157 \u00b7 KEYFIX8] `(k % 8) == 0` \u4e0e kernel `kAny` \u9010\u5b57\u955c\u50cf\uff1a\u672c\u5305\u65b0\u589e\u8bb8\u53ef\u53ea\u653e `!kW`\u3002
        //   `kW` \u5f62\u72b6\u9700\u8981\u300c\u6309 id \u9010\u884c\u5199 `o0`\u300d\uff0c\u800c\u672c\u5305\u672a\u80fd\u5728 40 \u7ebf\u7a0b\u672c\u5730\u73af\u5883\u4e0b\u62ff\u5230\u7a33\u5b9a id
        //   \u21d2 \u56de\u9000\u5236\u91cf\u94fe\uff08\u5bf9\u800c\u6162\uff09\uff0c\u4e0d\u62ff\u9519\u7ed3\u679c\u53bb\u5224\u9898\u3002\u65e7\u95e8 `csr_legacy` \u9010\u5b57\u672a\u52a8\u3002
        const bool kAny_h = csr_frame && (dtype_x == ge::DT_FLOAT) && (d == 2) &&
                            ((k % 8) == 0) && (k >= 1) && (k <= 63) &&
                            (n >= 256) && (n <= 8192) &&
                            (m >= 512) && (m <= 163840);'''
assert h.count(A2) == 1, 'host kAny_h count=%d' % h.count(A2)
h = h.replace(A2, B2)
io.open(H, 'w', encoding='utf-8', newline='\n').write(h)
print('host   OK bytes=%d' % len(h))
