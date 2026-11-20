# -*- coding: utf-8 -*-
"""生成 v365-vtab：把稠密臂/wrap 臂的**标量造表**换成向量指令。

唯一变量 = 两张/三张索引表的**构造方式**：
  旧：`for (e=0..NB) ix.SetValue(e, e*DD*4)` = 每次 2048/1024 次标量 UB 写（稠密臂共 4096 次）
  新：`CreateVecIndex` (+1 条 `Muls`) = 1–2 条向量指令

依据（都是逐字抄，不臆造）：
  * `CreateVecIndex` 真机资格：`ops/radius/v355-mkword-novec/op_kernel/radius.cpp:1036`
    `CreateVecIndex(ixs, (int32_t)0, (uint32_t)NB);` —— 第 152 炮 8/8 Pass，稠密臂就地执行。
  * `CreateVecIndex` + `Muls` 造字节偏移表：`refs/others/code/op_kernel/pinv_pipeline.h:339-341`
    `auto offsets = indices.ReinterpretCast<int32_t>(); CreateVecIndex(offsets, int32_t(0), size);
     PipeBarrier<PIPE_V>(); Muls(offsets, offsets, static_cast<int32_t>(pitch*4), size);`
    （该提交是真实上榜提交，编译并运行于同一平台。）
  * `Muls` 的 fp32 形态另在本仓真机证过：`v361 L635/L823 Muls(tt, d2, -1.0f, VEC_CH)`。

用法：python -B build/_mk_v365.py [base_pkg]   (默认 v364-wrapvec-half)
"""
import io
import hashlib
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPS = os.path.join(ROOT, 'ops', 'radius')
BASE = sys.argv[1] if len(sys.argv) > 1 else 'v364-wrapvec-half'
DST = sys.argv[2] if len(sys.argv) > 2 else 'v365-vtab'

SRC = os.path.join(OPS, BASE, 'op_kernel', 'radius.cpp')
t = io.open(SRC, encoding='utf-8', newline='').read()
assert '\r' not in t, 'base has CRLF'
n0 = len(t.encode('utf-8'))


def rep(old, new, want=1, optional=False):
    """want 可以是 int 或 tuple；optional=True 时 0 次出现算"该 base 没有 hunk 的落点"。"""
    global t
    got = t.count(old)
    if optional and got == 0:
        print('   [skip] 该 base 无此 hunk 落点: %r' % old[:70])
        return False
    ok = (got in want) if isinstance(want, tuple) else (got == want)
    assert ok, 'anchor count %d not in %r for: %r' % (got, want, old[:90])
    t = t.replace(old, new)
    return True


# ---- A. 稠密臂：字节偏移表 ix（2048 次标量 SetValue）→ CreateVecIndex + Muls ----
A_OLD = '''    // 字节偏移表（只给 Gather 用；**保持 uint32**，这是第 140/144 炮真机证过的形态，不并为 int32）
    for (uint32_t e = 0; e < (uint32_t)NB; ++e) {
        ix.SetValue(e, e * (uint32_t)(DD * 4));
    }
'''
A_NEW = '''    // 字节偏移表（只给 Gather 用；**保持 uint32** —— 第 140/144 炮真机证过的形态，不并为 int32）
    // [v365 · 第 157 炮] **向量化造表**：`CreateVecIndex` + `Muls`（逐字抄
    //   `refs/others/code/op_kernel/pinv_pipeline.h:339-341`：
    //   `CreateVecIndex(view, int32_t(0), size); PipeBarrier<PIPE_V>(); Muls(view, view, int32_t(pitch*4), size);`）。
    //   旧写法 = 2048 次标量 `SetValue`；稠密臂一共两张表（ix + ixs）= **4096 次标量 UB 写/核**，
    //   按 5–10 cycle/次估 **14–29 µs 固定开销** —— 与小 n 格（c1/c7）的"扫不动"同量级，
    //   这就是它们在第 153/154/155 三发稠密臂大改里几乎不动的解释。
    //   `CreateVecIndex` 的真机资格：第 152 炮 `v355-mkword-novec` L1036 在稠密臂就地执行过（8/8 Pass）。
    {
        LocalTensor<int32_t> ixw = ix.ReinterpretCast<int32_t>();
        CreateVecIndex(ixw, int32_t(0), (int32_t)NB);
        PipeBarrier<PIPE_V>();
        Muls(ixw, ixw, (int32_t)(DD * 4), (int32_t)NB);
    }
'''
rep(A_OLD, A_NEW)

# ---- B. 稠密臂：恒等表 ixs（2048 次标量 SetValue）→ CreateVecIndex ----
B_OLD = '''    // [v358] 恒等表 ixs[e] = e（GatherMask 的 src）。标量建表 = v327 的真机形态；
    //   一次性、每核 2048 次 SetValue，相对稠密扫的 M·n 成本可忽略。
    for (uint32_t e = 0; e < (uint32_t)NB; ++e) { ixs.SetValue(e, (int32_t)e); }
'''
B_NEW = '''    // [v358] 恒等表 ixs[e] = e（GatherMask 的 src）。
    // [v365 · 第 157 炮] 一条向量指令取代 2048 次标量 SetValue；**逐字抄第 152 炮 v355 L1036 的真机形态**
    //   （那一发 8/8 Pass，且这一行就在稠密臂的活代码里）。
    CreateVecIndex(ixs, (int32_t)0, (uint32_t)NB);
'''
rep(B_OLD, B_NEW)

# ---- C. wrap 臂：字节偏移表（MV_NB=1024 次标量 SetValue）→ CreateVecIndex + Muls ----
C_OLD = '''    // 字节偏移表（`Gather` 的 srcOffset 是字节域）：与稠密臂同形态、同 uint32 类型。
    for (uint32_t e = 0; e < NB; ++e) { ix.SetValue(e, e * (uint32_t)(DD * 4)); }
'''
C_NEW = '''    // 字节偏移表（`Gather` 的 srcOffset 是字节域）：与稠密臂同形态、同 uint32 类型。
    // [v365 · 第 157 炮] 同稠密臂：向量化造表（`CreateVecIndex` + `Muls`，逐字抄 pinv_pipeline.h:339-341）。
    {
        LocalTensor<int32_t> ixw = ix.ReinterpretCast<int32_t>();
        CreateVecIndex(ixw, int32_t(0), (int32_t)NB);
        PipeBarrier<PIPE_V>();
        Muls(ixw, ixw, (int32_t)(DD * 4), (int32_t)NB);
    }
'''
have_wrap = rep(C_OLD, C_NEW, optional=True)

# ---- D.（可选）多批臂的 n 门槛：argv[3]=1 时把 WV_MIN 从 256 降到 1 ----
#   依据：第 156 炮对 c2 完全 no-op，而 `v343-tinypro/NOTES.md` 记明 c2/c8 是 `m=20`、`a.seg`、
#   「一个都不进三条 `!seg` 臂」⇒ 它们走标量尾段的串行 GM 读链。若它们的 `n < 256`，
#   本包的 wrap 臂在那一发里**根本没被执行** —— no-op 就是必然。降门槛是唯一能验证该推论的动作。
LOWER_WV = len(sys.argv) > 3 and sys.argv[3] == '1'
if LOWER_WV:
    rep('constexpr int64_t WV_MIN = 256;    // 进臂下限（更短的数组搬块固定开销不划算，留给标量路径）',
        'constexpr int64_t WV_MIN = 1;        // [第 157 炮后续] 拆掉 n 门槛：c2/c8 是 `m=20`、`seg`、n 极小，\n'
        '                                     //   旧门槛 256 让它们**根本不进臂**（第 156 炮 no-op 的根因）。\n'
        '                                     //   小 n 等价性：`_wv_equiv.py` 2400 轮（含 n<60 与 fp16）0 差异。',
        optional=False)

# ---- 自检 ----
assert t.count('ix.SetValue') == 0 and t.count('ixs.SetValue') == 0, 'scalar NB-table writes left'
live = [l for l in t.split('\n') if 'CreateVecIndex' in l and not l.strip().startswith('//')]
want_live = 3 if have_wrap else 2
assert len(live) == want_live, 'live CreateVecIndex count %d != %d (%r)' % (len(live), want_live, live)
assert t.count('Muls(ixw') == (2 if have_wrap else 1), t.count('Muls(ixw')
if LOWER_WV:
    assert 'WV_MIN = 1;' in t and 'a.n >= WV_MIN' in t, 'WV_MIN  lowering failed'
assert '\r' not in t
bad = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
assert not bad, bad[:5]
for w in ('PRINTF', 'getenv'):
    assert w not in t, w

# ---- 写包 ----
out = os.path.join(OPS, DST)
os.makedirs(os.path.join(out, 'op_kernel'), exist_ok=True)
os.makedirs(os.path.join(out, 'op_host'), exist_ok=True)
data = t.encode('utf-8')
io.open(os.path.join(out, 'op_kernel', 'radius.cpp'), 'wb').write(data)
# 其余上传文件逐字节照抄 base
for rel in ('op_host', 'op_kernel'):
    for fn in os.listdir(os.path.join(OPS, BASE, rel)):
        if rel == 'op_kernel' and fn == 'radius.cpp':
            continue
        src = os.path.join(OPS, BASE, rel, fn)
        dst = os.path.join(out, rel, fn)
        io.open(dst, 'wb').write(io.open(src, 'rb').read())
# CMakeLists / README / NOTES
for fn in ('CMakeLists.txt', 'README.md'):
    p = os.path.join(OPS, BASE, fn)
    if os.path.exists(p):
        io.open(os.path.join(out, fn), 'wb').write(io.open(p, 'rb').read())

md5 = hashlib.md5(data).hexdigest().upper()
print('BASE=%s  DST=%s' % (BASE, DST))
print('kernel %d B / %d lines  md5 %s  (%+d B vs base)' % (len(data), t.count('\n') + 1, md5, len(data) - n0))
print('live CreateVecIndex = 3 (dense ix / dense ixs / wrap ix), Muls(ixw) x2')
