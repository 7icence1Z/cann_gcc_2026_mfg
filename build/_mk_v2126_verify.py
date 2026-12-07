# -*- coding: utf-8 -*-
"""由 build/v2122_verify.py 生成 build/v2126_verify.py（只换包名/输出目录 + 换 part0 + 加 v2126 专打用例）。
不改任何冻结文件：只读 v2122_verify.py，只写 v2126_verify.py（LF）。
"""
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.join(ROOT, 'build', 'v2122_verify.py')
DST = os.path.join(ROOT, 'build', 'v2126_verify.py')

t = io.open(SRC, encoding='utf-8', newline='').read()
n0 = len(t)

# ---------------------------------------------------------------- 1) 抬头
a = t.index('"""[')
b = t.index('用法：python -X utf8 -B build/v2122_verify.py')
b = t.index('"""', b) + 3
if t[b:b + 1] == '\n':
    b += 1
new_doc = '''"""[v2126-csr-l1l2l5] L1 + L1b + L5 包定向验证（父包 v2122-t32-clean-c3c4c5）。

本包只动 `op_kernel/radius.cpp` 的四处（host / 两个 tiling 头逐字节不变）：
  L1   L4640 `bulk = ccnt & ~15` → `ccnt & ~7`（fp16 池装填的逐 run 标量尾减半）
  L1b  L4693 批内槽宽 `as = ceil256(al)` → `ceil64(al)`（c4 al=192 时每批 lane 少 25% 填充）
  L5a  L4066 删 `syncAll() // #1b`（纯本地标量段，无共享 GM 写后读）
  L5b  L5037 读 cnt 提到 `#4` 之前并删 `#5`（40 核只读自己区间 ⇒ #4 兼任）
  ⇒ `syncAll()` 由 8 处（7 道 + #6 kW 专属）降到 6 处（5 道 + #6）。

四道证据（全部本机 CPU 桩，只证语义/门控，**不是性能证据**）：

0) **门控零漂移 + 四处改动到位（静态）**
   - `op_host/radius.cpp` 与父包去注释后逐字相同；kernel 的四条形状闸与父包同形；
   - `syncAll()` 计数 = 6（父包 8）、`bulk = ccnt & ~7` 出现 1 次且 `ccnt & ~15` 消失、
     `as` 的 63 对齐出现 1 次且 255 对齐只剩另外两处无关臂、读 cnt 的 DMA 在 `#4` 之前、`// #5` 消失。

1) **40 线程真同步 CSR（ch.DRV，真 40 线程 + HostBar 栅栏）**
   - c3/c4/c5 形状（含 L1/L1b/L5 各自专打的新增格）：40/40 核 ok=1、A/B 两列逐字节相同、
     `unwritten=0`、`viol=0`、`Σnq == m`；
   - c6 形状（k ∈ {1,2,3,4,8,12,16,32} 与 m 放大档）：干净回退（ok=0 全核一致、A/B 相同）。

2) **us4 四格 + 多批 seg 回归**：单批/多批、fp16/fp32、D=2/3、ign=0/1。

3) **`_suite_vec` 的 29 用例矩阵（A 列标量链 vs B 列向量臂，逐字节）**，bn=1 与判题拓扑 bn=40 各一遍
   （生成 TU 里补 SORT_STUB / `HardEvent::MTE2_S`→`MTE2_V` 两处，**不动冻结文件**）。

用法：python -X utf8 -B build/v2126_verify.py   （--only3 只跑矩阵）
"""
'''
t = t[:a] + new_doc + t[b:]

# ---------------------------------------------------------------- 2) 常量
reps = [
    ("PKG = 'v2122-t32-clean-c3c4c5'", "PKG = 'v2126-csr-l1l2l5'"),
    ("PARENT = 'v2121-t31-combo'", "PARENT = 'v2122-t32-clean-c3c4c5'"),
    ("os.path.join(ROOT, 'build', 'v2122_verify_out')", "os.path.join(ROOT, 'build', 'v2126_verify_out')"),
    ("'// auto-gen v2122_verify %s' % tag", "'// auto-gen v2126_verify %s' % tag"),
    ("'// auto-gen v2122_verify part3 %s' % tag", "'// auto-gen v2126_verify part3 %s' % tag"),
]
for x, y in reps:
    assert x in t, x
    t = t.replace(x, y)

# ---------------------------------------------------------------- 3) 换 part0
a = t.index('# ---------------------------------------------------------------- 0) \u95e8\u63a7\u7b49\u4ef7\u6027')
b = t.index('# ---------------------------------------------------------------- \u7f16\u8bd1')
new_p0 = '''# ---------------------------------------------------------------- 0) \u95e8\u63a7\u96f6\u6f02\u79fb + \u56db\u5904\u6539\u52a8\u5230\u4f4d
def _idx(txt, pat, what):
    i = txt.find(pat)
    if i < 0:
        fail('0c \u627e\u4e0d\u5230 %s\uff1a%s' % (what, pat[:60]))
    return i


def part0_gates():
    print('=== 0) \u95e8\u63a7\u96f6\u6f02\u79fb + L1/L1b/L5 \u6539\u52a8\u5230\u4f4d\uff08\u7236\u5305 = %s\uff09===' % PARENT)
    h_new = strip_comments(read_txt(HOST))
    h_par = strip_comments(read_txt(os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_host', 'radius.cpp')))
    if norm(h_new) != norm(h_par):
        fail('0a host \u4e0e\u7236\u5305\u4e0d\u4e00\u81f4\uff08\u672c\u5305\u4e0d\u5e94\u6539 host\uff09')
    else:
        print('  0a `op_host/radius.cpp` \u4e0e\u7236\u5305\u53bb\u6ce8\u91ca/\u538b\u7a7a\u767d\u540e\u9010\u5b57\u76f8\u540c\uff08%d B\uff09' % len(norm(h_new)))

    k_new = read_txt(KERNEL)
    k_par = read_txt(os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_kernel', 'radius.cpp'))
    cn = strip_comments(k_new)
    cp = strip_comments(k_par)

    checks = [
        ('n \u4e0b\u754c 4096', 'if (a.n < 4096) { return false; }'),
        ('m \u4e0a\u754c 131072', 'if (a.m > 131072) { return false; }'),
        ('m \u4e0b\u754c (kW?1024:512)', 'if (a.m < (kW ? (int64_t)1024 : (int64_t)512)) { return false; }'),
        ('kW \u6863 k in [9,31] \u2227 n<=8192',
         'if (!((DD == 2) && !FP16 && a.k >= 9 && a.k <= 31 && a.n >= 4096 && a.n <= 8192)) { return false; }'),
        ('!kW \u6863 k \u4e0b\u754c/\u4e0a\u754c', 'else if (((((DD == 2) && FP16) ? (a.k < 16) : (a.k < 32))) || a.k > 2048) {'),
    ]
    for name, txt in checks:
        if norm(txt) not in norm(cn):
            fail('0b kernel \u7f3a\u95e8\u300c%s\u300d\uff1a%s' % (name, txt[:60]))
        elif norm(txt) not in norm(cp):
            fail('0b \u7236\u5305\u91cc\u627e\u4e0d\u5230\u540c\u540d\u95e8\uff08\u5224\u636e\u5931\u6548\uff09\uff1a%s' % txt[:60])
        else:
            print('  0b \u95e8\u300c%s\u300d\u4e0e\u7236\u5305\u9010\u5b57\u540c\u5f62' % name)

    ns_new = cn.count('syncAll();')
    ns_par = cp.count('syncAll();')
    if ns_new != 6 or ns_par != 8:
        fail('0c syncAll \u8ba1\u6570\u4e0d\u5bf9\uff1a\u672c\u5305=%d\uff08\u671f\u671b 6\uff09\u7236\u5305=%d\uff08\u671f\u671b 8\uff09' % (ns_new, ns_par))
    else:
        print('  0c syncAll() 8 \u2192 6\uff08#1/#2/#2b/#3/#4 \u5171 5 \u9053 + #6 kW \u4e13\u5c5e 1 \u9053\uff09')

    if k_new.count('const int32_t bulk = ccnt & ~7;') != 1:
        fail('0d L1 \u672a\u751f\u6548\uff1a`bulk = ccnt & ~7` \u4e0d\u662f\u6070 1 \u5904')
    elif 'const int32_t bulk = ccnt & ~15;' in k_new:
        fail('0d L1 \u672a\u751f\u6548\uff1a\u65e7 `bulk = ccnt & ~15` \u4ecd\u5728')
    else:
        print('  0d L1\uff1a`bulk = ccnt & ~7` \u6070 1 \u5904\uff0c\u65e7 `& ~15` \u5df2\u6d88\u5931')

    if k_new.count('const int32_t as = (int32_t)((al + 63u) & ~63u);') != 1:
        fail('0e L1b \u672a\u751f\u6548\uff1a`as` \u7684 63 \u5bf9\u9f50\u4e0d\u662f\u6070 1 \u5904')
    elif k_new.count('(al + 255u) & ~255u') != 2:
        fail('0e L1b\uff1a255 \u5bf9\u9f50\u5e94\u53ea\u5269\u53e6\u5916\u4e24\u5904\u65e0\u5173\u81c2\uff0c\u5b9e\u9645 %d' % k_new.count('(al + 255u) & ~255u'))
    else:
        print('  0e L1b\uff1aCSR \u6279\u6b21\u69fd\u5bbd\u6539\u4e3a ceil64\uff0863 \u5bf9\u9f50 1 \u5904\uff1b255 \u5bf9\u9f50\u53ea\u5269\u53e6\u5916 2 \u5904\u65e0\u5173\u81c2\uff09')

    ic = _idx(k_new, 'DataCopyPad(u.dd, gCN[(uint32_t)q0]', 'L5b \u7684 cnt \u8bfb')
    i4 = _idx(k_new, 'syncAll();                                   // #4', 'L5b \u7684 #4')
    if not (ic < i4):
        fail('0f L5b \u672a\u751f\u6548\uff1acnt \u8bfb\uff08@%d\uff09\u5e94\u5728 #4\uff08@%d\uff09\u4e4b\u524d' % (ic, i4))
    elif cp.count('#5\uff08\u5148\u628a cnt') != 1:
        fail('0f \u7236\u5305\u91cc\u627e\u4e0d\u5230 #5 \u6ce8\u91ca\uff08\u5224\u636e\u5931\u6548\uff09')
    elif '#5\uff08\u5148\u628a cnt' in k_new:
        fail('0f L5b \u672a\u751f\u6548\uff1a\u672c\u5305\u91cc\u4ecd\u6709 #5')
    else:
        print('  0f L5b\uff1acnt \u8bfb\uff08@%d B\uff09\u5df2\u5728 #4\uff08@%d B\uff09\u4e4b\u524d\uff0c#5 \u5df2\u6d88\u5931' % (ic, i4))


'''
t = t[:a] + new_p0 + t[b:]

# ---------------------------------------------------------------- 4) 加 v2126 专打用例
anchor = "    ('fb-small-m',"
assert anchor in t
extra = '''    # --- [v2126 · L1] fp16 池装填标量尾：c3 形状多档（含 al64 超 nmax 的 else 臂）---
    ('v2126-c3-al576',   16384,  1252, 2, 64, 0.1260, 1, 0, 0, 0, 1, 'CSR'),
    ('v2126-c3-dense',   16384,  1252, 2, 64, 0.3000, 1, 0, 0, 0, 1, 'CSR'),
    ('v2126-c3-n8k',      8192,   700, 2, 64, 0.1260, 1, 0, 0, 0, 1, 'CSR'),
    ('v2126-c3-n64k',    65536,  1252, 2, 64, 0.0500, 1, 0, 0, 0, 1, 'CSR'),
    ('v2126-c3-sparse',  16384,  1252, 2, 64, 0.0300, 1, 0, 0, 0, 1, 'CSR'),
    # --- [v2126 · L1b] `as` 64 对齐：al64 = 192 / 320 / 逐格变化的三档 ---
    ('v2126-l1b-al192',  20480,  4096, 2, 64, 0.1260, 0, 0, 0, 0, 1, 'CSR'),
    ('v2126-l1b-al320',  32768,  4096, 2, 64, 0.1260, 0, 0, 0, 0, 1, 'CSR'),
    ('v2126-l1b-dense',  20480,  4096, 2, 64, 0.4000, 0, 0, 0, 0, 1, 'CSR'),
    # --- [v2126 · L5] 屏障合并：#4 的跨核语义（m 极小 ⇒ 每核 12/13 条查询）+ DD3 对照 ---
    ('v2126-l5-m512',    20480,   512, 2, 64, 0.1260, 0, 0, 0, 0, 1, 'CSR'),
    ('v2126-l5-m513',    20480,   513, 2, 64, 0.1260, 0, 0, 0, 0, 1, 'CSR'),
    ('v2126-l5-m2049',   20480,  2049, 2, 64, 0.1260, 0, 0, 0, 0, 1, 'CSR'),
    ('v2126-l5-d3-ign',  61440,  5120, 3, 64, 0.1000, 1, 1, 0, 0, 1, 'CSR'),
'''
t = t.replace(anchor, extra + anchor)

# --- 生成后修正两处判据 ---
#  ① 父包 255 对齐只有 1 处（另一处是 L1910 的无 `u` 写法，属无关臂）；
#  ② `#5` 是注释，而 `cp/cn` 是 strip_comments 之后的文本 ⇒ 改成在原文 k_par/k_new 上数 `// #5`。
t = t.replace("!= 2:\n        fail('0e", "!= 1:\n        fail('0e")
t = t.replace("（63 对齐 1 处；255 对齐只剩另外 2 处无关臂）", "（63 对齐 1 处；255 对齐只剩另外 1 处无关臂）")
t = t.replace("cp.count('#5（先把 cnt') != 1", "k_par.count('// #5') != 1")
t = t.replace("elif '#5（先把 cnt' in k_new:", "elif k_new.count('// #5') != 0:")

io.open(DST, 'w', encoding='utf-8', newline='\n').write(t)
raw = io.open(DST, 'rb').read()
print('wrote %s  %d B (src %d B)  CRLF=%d  lines=%d' % (
    DST, len(raw), n0, raw.count(b'\r\n'), raw.count(b'\n')))
