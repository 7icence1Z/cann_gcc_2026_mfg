# -*- coding: utf-8 -*-
"""生成 `ops/radius/v1997-c6-sort32-anyk/`（只新建，不动任何已存在包）。

做四件事：
  1. 把 `build/v1997_sort32_orig.txt`（v1932 排序臂的逐字 dump，带行号前缀）
     重组成本包的 `RadiusGrid2DSort32`：常量/建表/**逐字沿用**，只换「闸门」与「写回」两段；
  2. 从 `ops/radius/v1996-all8-d2gmask/` 复制 4 个提交文件（其余 3 个逐字节同）；
  3. 把重组出来的臂插到 `#ifdef RADIUS_HAVE_VEC` 区内、`RadiusUbDirect` 之前，
     并在 `RadiusRunRange` 的 `!SMALL_US` 块里**排在 `RadiusUbDirect` 前面**；
  4. 自检：LF-only、4 个文件 < 390 KB、父包 3 个文件逐字节相同。
用法：python -B build/v1997_sort32/mk.py
"""
import hashlib
import io
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v1996-all8-d2gmask')
DST = os.path.join(ROOT, 'ops', 'radius', 'v1997-c6-sort32-anyk')
DUMP = os.path.join(ROOT, 'build', 'v1997_sort32_orig.txt')
FILES = ['NOTES.md', 'op_host/radius.cpp', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']


def rd(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def wr(p, s):
    d = os.path.dirname(p)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


def md5(p):
    with open(p, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest()


# --------------------------------------------------------------- 1) 重组排序臂
raw = rd(DUMP)
dump = '\n'.join(re.sub(r'^\s*\d+ ', '', l) for l in raw.split('\n'))
assert 'V1932_uEnd' in dump, 'dump 里没有 V1932_uEnd ⇒ dump 不是 v1932 的臂'

# 全局改名（只动大写标识符；小写 "v1932" 的史料叙述保留）
dump = dump.replace('V1932_', 'V1997_')
dump = dump.replace('RadiusV1932Bin', 'RadiusSort32Bin')
dump = dump.replace('#endif  // RADIUS_V1932', '#endif  // RADIUS_V1997')
assert 'V1932' not in dump, '还没改干净'

# --- 1a) 闸门段整体替换 -----------------------------------------------------
i1 = dump.index('    const int64_t n  = a.n;')
assert dump.count('    const int64_t n  = a.n;') == 1
i2 = dump.index('    static_assert(V1997_uEnd <= 188u * 1024u, "v1932 UB overflow");')
i2e = dump.index('\n', i2) + 1
GATES = rd(os.path.join(HERE, 'part_gates.txt'))
dump = dump[:i1] + GATES + dump[i2e:]

# --- 1a-2) 查询临时区整体重排（唯一目的：满足官方 Sort32/MrgSort 的对齐要求）----
SCR = rd(os.path.join(HERE, 'part_scr.txt'))
_s0 = dump.index('// ---- oSCR 内部（相对偏移')
_s1 = dump.index('constexpr uint32_t V1997_rFL32 = 8448u;')
_s1e = dump.index('\n', _s1) + 1
dump = dump[:_s0] + SCR + dump[_s1e:]

# --- 1b) 查询期批缓冲常量（紧跟 rFL32 之后）---------------------------------
anchor = 'constexpr uint32_t V1997_rFL32 = 8224u;'
i = dump.index(anchor)
ie = dump.index('\n', i) + 1
EXTRA = '''
// ---- [v1997] 查询期批量落盘缓冲：复用 `oRAW` 的**已死**区（建表后 `chT/chB/chF/idA` 全失效；
//   查询期只用到 `rmp4`，它在 `oRAW + 8192`）⇒ 5248 B 全部落在 [0, 8192) 内，`V1997_uEnd` 不变。
constexpr uint32_t V1997_rROWI = V1997_oRAW + 0u;      // 8×32 int32 = 1024 B：行 i 累积
constexpr uint32_t V1997_rROWJ = V1997_oRAW + 1024u;   // 8×32 int32 = 1024 B：行 j 累积
constexpr uint32_t V1997_rPK32 = V1997_oRAW + 2048u;   // 8×32 int32 = 1024 B：压紧中间
constexpr uint32_t V1997_rPK64 = V1997_oRAW + 3072u;   // 8×32 int64 = 2048 B：Cast 目标
constexpr uint32_t V1997_rMKP  = V1997_oRAW + 5120u;   // 128 B：压紧掩码（8×kpad 位）
constexpr int32_t  V1997_GRP  = 8;                     // 批缓冲行数上限（= qa 的上界）
'''
dump = dump[:ie] + EXTRA + dump[ie:]

# --- 1c) 查询流整体替换 -----------------------------------------------------
i10 = dump.index('    // ===== 10) 查询流 =====')
iend = dump.index('#endif  // RADIUS_V1997')
span = dump[i10:iend]
iA = span.index('        const int32_t qbx = RadiusSort32Bin')
iB = span.index('        const int32_t h = hn;')
iBe = span.index('\n', iB) + 1
BODY = span[iA:iBe]
assert BODY.count('for (int32_t base = 0; base < ltot;)') == 1
assert BODY.count('Sort32(') == 0 and BODY.count('DataCopyPad') == 0, 'BODY 取多了'
BODY_I = '\n'.join(('    ' + l) if l.strip() else l for l in BODY.rstrip('\n').split('\n')) + '\n'
LOOP = rd(os.path.join(HERE, 'part_loop.txt'))
assert LOOP.count('@@BODY@@') == 1
LOOP = LOOP.replace('@@BODY@@\n', BODY_I)
dump = dump[:i10] + LOOP + dump[iend:]
# dump 尾巴还带着两行「下一个函数」的上下文（v1932 的 dump 是从臂首到 `RadiusRunRange` 声明中段）
_j = dump.index('#endif  // RADIUS_V1997')
dump = dump[:_j + len('#endif  // RADIUS_V1997\n')]
assert 'RadiusRunRange' not in dump

ARM = rd(os.path.join(HERE, 'part_head.txt')) + dump
assert 'V1932' not in ARM
wr(os.path.join(HERE, 'arm.inc'), ARM)

# 粗检：去掉行注释与字符串后再数括号（注释里全是中文全角括号与反引号，直接数会误报）
_code = '\n'.join(re.sub(r'//.*$', '', l) for l in ARM.split('\n'))
_code = re.sub(r'"(\\.|[^"\\])*"', '""', _code)
for a, b in (('{', '}'), ('(', ')'), ('[', ']')):
    assert _code.count(a) == _code.count(b), (a, b, _code.count(a), _code.count(b))

# --------------------------------------------------------------- 2) 复制父包
if os.path.isdir(DST):
    # 只允许重生成**本炮自己的**包（唯一合法目标），别的一律拒绝
    assert os.path.basename(DST) == 'v1997-c6-sort32-anyk', DST
    shutil.rmtree(DST)
os.makedirs(DST)
for rel in FILES:
    s = os.path.join(SRC, rel)
    d = os.path.join(DST, rel)
    dd = os.path.dirname(d)
    if dd and not os.path.isdir(dd):
        os.makedirs(dd)
    if rel != 'NOTES.md':
        shutil.copyfile(s, d)

# --------------------------------------------------------------- 3) 插桩内核
K = os.path.join(DST, 'op_kernel', 'radius.cpp')
src = rd(os.path.join(SRC, 'op_kernel', 'radius.cpp'))

A_ARM = '// ======== [v1982 · 模块 M3] UB 直扫臂 `RadiusUbDirect`'
assert src.count(A_ARM) == 1
src = src.replace(A_ARM, ARM + '\n\n' + A_ARM)

A_CALL = '''    if constexpr (!SMALL_US) {
        if (RadiusUbDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
    }'''
assert src.count(A_CALL) == 1
NEW_CALL = '''    if constexpr (!SMALL_US) {
#if RADIUS_V1997
        // [v1997 · 唯一变量] 排序臂**优先于** UB 直扫臂：先试格-排序候选窗（`k % 8 != 0` 才进），
        //   内部任何一道 fail-closed（含两道运行期容量闸）都逐字节回落到下面这一行
        //   ⇒ 回落路径就是 v1996 的 297.6 µs 那一版，`[q0,q1)` 分区与写回逐槽相同、不可能留洞。
        if (RadiusGrid2DSort32<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
#endif
        if (RadiusUbDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
    }'''
src = src.replace(A_CALL, NEW_CALL)
wr(K, src)

# --------------------------------------------------------------- 4) 自检
print('== v1997 生成完毕 ==')
for rel in FILES:
    p = os.path.join(DST, rel)
    if not os.path.exists(p):
        print('  %-28s (NOTES.md 待写)' % rel)
        continue
    b = open(p, 'rb').read()
    crlf = b.count(b'\r\n')
    cr = b.count(b'\r') - crlf
    print('  %-28s %8d B  CRLF=%d CR=%d md5=%s' % (rel, len(b), crlf, cr, md5(p)))
    assert crlf == 0 and cr == 0, rel
    assert len(b) < 390 * 1024, rel
for rel in ('op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
    assert md5(os.path.join(SRC, rel)) == md5(os.path.join(DST, rel)), rel
print('  其余 3 个提交文件与父包 v1996 逐字节相同')
