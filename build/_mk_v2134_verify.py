# -*- coding: utf-8 -*-
"""[一次性生成器] 由 build/v2126_verify.py 派生 build/v2134_verify.py。

只做三处替换（其余逐字继承 v2126 的四段骨架 / DRV / compile_tu / part1/part2/part3）：
  · 头部常量：PKG / PARENT / OUTD / 文档串
  · part0_gates：换成 v2134 的"四文件身份 + 锚点"闸
  · CSR_CASES：换成 c3/c4/c5 × r ∈ {0.03,0.08,0.126,0.3,1.0} × ign{0,1} 的密度扫描
本脚本只在 build/ 下新增文件，不改任何既有脚本。
"""
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.join(ROOT, 'build', 'v2126_verify.py')
DST = os.path.join(ROOT, 'build', 'v2134_verify.py')

HEADER = '''# -*- coding: utf-8 -*-
"""[v2134-c4c5-csr] 包定向验证（父包 v2125-us4-c8unlock-div32）。

⚠️ 本包**不含内核改动**：4 个上传文件与父包逐字节相同（本脚本 §0 逐文件 md5 断言）。
   所以本脚本的作用是两件事：
   ① **把父包的血统钉住**：任何人日后往这个目录里装机制，§0 立刻报红（md5 / syncAll 计数 / 阶段 5 门闸串）；
   ② **把 40 线程真同步 CSR 的密度矩阵从本包字节重跑一遍**，并把它扩到
      `r ∈ {0.03, 0.08, 0.126, 0.3, 1.0}` × `ignore_same_index ∈ {0,1}` × `{c3,c4,c5}`（v2126 的清单只覆盖 c4 部分档），
      外加 m 边界档（512/513/2049）、c6 干净回退档与 kW 反证档。

⚠️ 密度档的口径限制（`ab2dt.cloud` 是 0.5 格点）：`r = 0.1` 与 `r = 0.126` 的命中集**逐点相同**
   （AGENTS §0.8 第 5 条）⇒ 本清单只取 `0.126`，改用 `0.03 / 0.08 / 0.126 / 0.3 / 1.0` 五档，
   其中 0.03 与 1.0 是 v2126 清单里 c4/c5 缺的两端（池水闸 / 命中数上限两个方向的边界）。

四段证据（**全部只证语义/门控，不是性能证据**；本机无 NPU）：
  0) 四文件身份 + 锚点（md5 / 无 CRLF / 总字节 < 390 KB / `syncAll()` 计数 / 阶段 5 五条门闸串逐字在位）
  1) us4 四格 + 多批 seg 回归
  2) 40 线程真同步 CSR：A 列 = 本包 kernel 的**标量参照臂**，B 列 = 本包 kernel 的**向量臂**，
     逐字节相同 && 每核 `ok=1` 计数 == 40（c6 档必须 == 0）&& `unwritten0/1 == 0` && `viol == 0` && `Σnq == m`
  3) `_suite_vec` 的 29 用例矩阵（A 标量链 vs B 向量臂）在 bn=1 与判题拓扑 bn=40 各一遍 = 58/58

用法：python -X utf8 -B build/v2134_verify.py          （--only3 只跑矩阵）
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = 'v2134-c4c5-csr'
PARENT = 'v2125-us4-c8unlock-div32'
REF = 'v2102-c3-csr-unlock'                  # c6 门控回退参照（T26）
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
HOST = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_host', 'radius.cpp')
OUTD = os.path.join(ROOT, 'build', 'v2134_verify_out')
os.makedirs(OUTD, exist_ok=True)

'''

NEW_PART0 = '''def part0_gates():
    import hashlib
    print('=== 0) 四文件身份 + 阶段 5 锚点（父包 = %s）===' % PARENT)
    pkgdir = os.path.join(ROOT, 'ops', 'radius', PKG)
    # 0a 上传面只有 4 个文件
    want = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
            'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
    got = []
    for dp, dn, fn in os.walk(pkgdir):
        for f in fn:
            rel = os.path.relpath(os.path.join(dp, f), pkgdir).replace('\\\\', '/')
            if rel != 'NOTES.md':
                got.append(rel)
    got.sort()
    if got != sorted(want):
        fail('0a 包内非 NOTES 文件集不符：%s' % got)
    print('  0a 4 个上传文件齐备（NOTES.md 单独）')

    # 0b 逐文件 md5 与声明的父包字节相同（本包 = 判决书，不含内核改动）
    exp = {
        'op_host/radius.cpp': '3a9117f4cbec71b55c9dc38203abcd38',
        'op_kernel/radius.cpp': '6489d70d9c40d9ddd39c5e8e82b34ca3',
        'op_kernel/radius_tiling.h': '1036a15004028cf2b3069319c56a7618',
        'op_kernel/tiling_key_radius.h': 'afada4ae46bf3485043760dd0bd40bde',
    }
    tot = 0
    for rel, md5 in exp.items():
        p = os.path.join(pkgdir, rel.replace('/', os.sep))
        b = io.open(p, 'rb').read()
        tot += len(b)
        if b'\\r\\n' in b:
            fail('0b %s 含 CRLF' % rel)
        if hashlib.md5(b).hexdigest() != md5:
            fail('0b %s md5 与声明不符（%s）：本包**不应**有内核改动，若已装机制请改本脚本的期望值'
                 % (rel, hashlib.md5(b).hexdigest()))
    if tot >= 390000:
        fail('0b 4 文件合计 %d B 越 390 KB 红线' % tot)
    print('  0b 4 文件 md5 与父包逐字节相同、无 CRLF、合计 %d B（< 390000）' % tot)

    # 0c 与父包同目录文件逐字节一致（父包侧也验一遍，防"两边一起被改"）
    for rel in exp:
        a = io.open(os.path.join(pkgdir, rel.replace('/', os.sep)), 'rb').read()
        b = io.open(os.path.join(ROOT, 'ops', 'radius', PARENT, rel.replace('/', os.sep)), 'rb').read()
        if a != b:
            fail('0c %s 与父包 %s 不一致' % (rel, PARENT))
    print('  0c 与父包 %s 逐字节一致（父包证据可逐条移植）' % PARENT)

    # 0d 阶段 5 的判据串在位（装机制时这些是"不许漂移"的语义锚）
    k = read_txt(KERNEL)
    anchors = [
        ('G/C 赋值', 'int32_t G = (DD == 2) ? 32 : 10;'),
        ('G/C 赋值', 'int32_t C = (DD == 2) ? 1024 : 1000;'),
        ('spOK 判据', 'bool spOK = useHalo ? true : ((qn >= 2) && (real >= 64) && (al64 <= nmax));'),
        ('qsWant 判据', 'const bool qsWant = (qn < 8) && (al64 >= 512) && (!a.ignSame) && (!useHalo);'),
        ('qsArm 抢占', 'if (qsArm) { spOK = false; }'),
        ('池排序站点', 'RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8)'),
        ('C 容量静态断言', 'RadiusCsrUB<3>::ccap >= 1729'),
        ('点/查询分区', 'q0 = (q0r / qa) * qa'),
    ]
    for what, txt in anchors:
        if norm(txt) not in norm(k):
            fail('0d 找不到锚点「%s」：%s' % (what, txt[:70]))
    print('  0d 阶段 5 的 8 条判据串逐字在位（G/C、spOK、qsWant、qsArm、池排序、C 容量、qa 分区）')

    # 0e 屏障数与探针号与父包同（≠ 即"已装机制"，应同步更新本脚本）
    kp = read_txt(os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_kernel', 'radius.cpp'))
    ns, np_ = strip_comments(k).count('syncAll();'), strip_comments(kp).count('syncAll();')
    pn, pp = k.count('RadiusProbeHook('), kp.count('RadiusProbeHook(')
    if ns != np_ or pn != pp:
        fail('0e syncAll(%d vs %d) 或探针(%d vs %d) 与父包不同 ⇒ 本包已不是"零改动"版' % (ns, np_, pn, pp))
    print('  0e syncAll() = %d 道、RadiusProbeHook = %d 处，与父包相同（确认零改动）' % (ns, pn))


'''

NEW_CASES = '''# 命中集 = 本包 kernel 的标量参照臂(A) vs 向量臂(B) 的逐字节对拍；不是与外部真值比。
# 列：name, n, m, d, k, r, fp16, ignore_same_index, same_pts, hot, exp_ok40, kind
CSR_CASES = [
    # --- c3 (n∈[8192,24576), fp16, D=2, k≥64)：五密度 × ign ---
    ('c3-r030',       16384,  1252, 2, 64, 0.0300, 1, 0, 0, 0, 1, 'CSR'),
    ('c3-r080',       16384,  1252, 2, 64, 0.0800, 1, 0, 0, 0, 1, 'CSR'),
    ('c3-r126',       16384,  1252, 2, 64, 0.1260, 1, 0, 0, 0, 1, 'CSR'),
    ('c3-r300',       16384,  1252, 2, 64, 0.3000, 1, 0, 0, 0, 1, 'CSR'),
    ('c3-r1000',      16384,  1252, 2, 64, 1.0000, 1, 0, 0, 0, 1, 'CSR'),
    ('c3-r126-ign',   16384,  1252, 2, 64, 0.1260, 1, 1, 1, 0, 1, 'CSR'),
    ('c3-r030-ign',   16384,  1252, 2, 64, 0.0300, 1, 1, 1, 0, 1, 'CSR'),
    ('c3-n64k',       65536,  1252, 2, 64, 0.0500, 1, 0, 0, 0, 1, 'CSR'),
    ('c3-n8k',         8192,   700, 2, 64, 0.1260, 1, 0, 0, 0, 1, 'CSR'),
    ('c3-k24',        16384,  8192, 2, 24, 0.1260, 1, 0, 0, 0, 1, 'CSR'),
    # --- c4 (n∈[16384,24576), fp32, D=2, k=64)：五密度（0.03 稀疏 / 1.0 稠密两端是 v2126 清单缺的）---
    ('c4-r030',       20480,  4096, 2, 64, 0.0300, 0, 0, 0, 0, 1, 'CSR'),
    ('c4-r080',       20480,  4096, 2, 64, 0.0800, 0, 0, 0, 0, 1, 'CSR'),
    ('c4-r126',       20480,  4096, 2, 64, 0.1260, 0, 0, 0, 0, 1, 'CSR'),
    ('c4-r300',       20480,  4096, 2, 64, 0.3000, 0, 0, 0, 0, 1, 'CSR'),
    ('c4-r1000',      20480,  4096, 2, 64, 1.0000, 0, 0, 0, 0, 1, 'CSR'),
    ('c4-r126-ign',   20480,  4096, 2, 64, 0.1260, 0, 1, 1, 0, 1, 'CSR'),
    ('c4-r030-ign',   20480,  4096, 2, 64, 0.0300, 0, 1, 1, 0, 1, 'CSR'),
    ('c4-r1000-ign',  20480,  4096, 2, 64, 1.0000, 0, 1, 1, 0, 1, 'CSR'),
    ('c4-hot',        20480,  4096, 2, 64, 0.1260, 0, 0, 0, 1, 1, 'CSR'),
    ('c4-n24k',       24575,  4096, 2, 64, 0.1260, 0, 0, 0, 0, 1, 'CSR'),
    ('c4-n16k',       16384,  4096, 2, 64, 0.1260, 0, 0, 0, 0, 1, 'CSR'),
    # --- c5 (n∈[57344,65536), fp16, D=3, k=64, G=10)：五密度（qn≈5 ⇒ qsArm 臂）---
    ('c5-r030',       61440,  5120, 3, 64, 0.0300, 1, 0, 0, 0, 1, 'CSR'),
    ('c5-r080',       61440,  5120, 3, 64, 0.0800, 1, 0, 0, 0, 1, 'CSR'),
    ('c5-r100',       61440,  5120, 3, 64, 0.1000, 1, 0, 0, 0, 1, 'CSR'),
    ('c5-r126',       61440,  5120, 3, 64, 0.1260, 1, 0, 0, 0, 1, 'CSR'),
    ('c5-r300',       61440,  5120, 3, 64, 0.3000, 1, 0, 0, 0, 1, 'CSR'),
    ('c5-r1000',      61440,  5120, 3, 64, 1.0000, 1, 0, 0, 0, 1, 'CSR'),
    ('c5-f32-r100',   61440,  5120, 3, 64, 0.1000, 0, 0, 0, 0, 1, 'CSR'),
    ('c5-f32-r030',   61440,  5120, 3, 64, 0.0300, 0, 0, 0, 0, 1, 'CSR'),
    ('c5-r100-ign',   61440,  5120, 3, 64, 0.1000, 1, 1, 1, 0, 1, 'CSR'),
    ('c5-r1000-ign',  61440,  5120, 3, 64, 1.0000, 1, 1, 1, 0, 1, 'CSR'),
    ('c5-n65k',       65535,  5120, 3, 64, 0.1000, 1, 0, 0, 0, 1, 'CSR'),
    # --- m 边界（qa 分区：m=40 的整数倍前后 + 非 2 的幂）---
    ('m513',          20480,   513, 2, 64, 0.1260, 0, 0, 0, 0, 1, 'CSR'),
    ('m1023',         20480,  1023, 2, 64, 0.1260, 0, 0, 0, 0, 1, 'CSR'),
    ('m2049',         20480,  2049, 2, 64, 0.1260, 0, 0, 0, 0, 1, 'CSR'),
    ('m5120-d3',      61440,  5120, 3, 64, 0.1000, 1, 0, 0, 0, 1, 'CSR'),
    # --- c6 派生档：必须**干净回退**（ok=0 全 40 核一致）---
    ('c6-k1',          4096,  4096, 2,  1, 0.1200, 0, 0, 0, 0, 0, 'FB'),
    ('c6-k3',          4096,  4096, 2,  3, 0.1200, 0, 0, 0, 0, 0, 'FB'),
    ('c6-k2-m16k',     4096, 16384, 2,  2, 0.1200, 0, 0, 0, 0, 0, 'FB'),
    ('c6-k8-ign',      4096,  4096, 2,  8, 0.1200, 0, 1, 1, 0, 0, 'FB'),
    ('fb-small-m',    61440,   256, 3, 64, 0.1000, 0, 0, 0, 0, 0, 'FB'),
    # --- kW 反证：v2102 的 kW 档仍必须**能进** CSR ---
    ('c6-k12-kw',      6144,  4096, 2, 12, 0.1200, 0, 0, 0, 0, 1, 'CSR'),
    ('c6-k32-d2',      6144,  4096, 2, 32, 0.1200, 0, 0, 0, 0, 1, 'CSR'),
]


'''

src = io.open(SRC, encoding='utf-8').read()
cut = src.index("AB = os.path.join(ROOT, 'build'")
body = src[cut:]

body = body.replace("// auto-gen v2126_verify %s", "// auto-gen v2134_verify %s")

a = body.index('def part0_gates():')
b = body.index('# ---------------------------------------------------------------- 编译')
body = body[:a] + NEW_PART0 + body[b:]

a = body.index('CSR_CASES = [')
b = body.index('def part1_us4(')
body = body[:a] + NEW_CASES + body[b:]

body = body.replace("print('\\n=== 1) us4 四格 + 多批 seg 回归（T31 已验形状）===')",
                    "print('\\n=== 1) us4 四格 + 多批 seg 回归（T31 已验形状）===')")
body = body.replace("print('\\n=== 2) 40 线程真同步 CSR（c3/c4/c5 进 / c6 干净回退）===')",
                    "print('\\n=== 2) 40 线程真同步 CSR：c3/c4/c5 × 五密度 × ign / c6 干净回退 ===')")
body = body.replace("RESULT: PASS (门控等价 / us4 / 40 线程 CSR / 29 用例矩阵 全绿)",
                    "RESULT: PASS (四文件身份 / us4 / 40 线程 CSR 密度矩阵 / 29 用例 × 2 档 全绿)")

out = HEADER + body
if not out.endswith('\n'):
    out += '\n'
io.open(DST, 'w', encoding='utf-8', newline='\n').write(out)
print('wrote', DST, len(out), 'chars')
print('cases:', out.count("', 'CSR')") + out.count("', 'FB')"))
print('crlf:', b'\r\n' in io.open(DST, 'rb').read())
