# -*- coding: utf-8 -*-
"""v2123 = v2122(T32) + v2111 的 multiB/segRot 薄路径 + tiling->spin 清理。
全部替换都断言"恰好命中一次"，任何一处不匹配立刻报错退出（不写半成品）。"""
import pathlib, shutil, sys, hashlib

ROOT = pathlib.Path('.')
SRC  = ROOT / 'build/w_v2123/try2123'
DST  = ROOT / 'ops/radius/v2123-us4-c2segrot'

if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
for p in DST.rglob('*.rej'):
    p.unlink()
(DST / 'NOTES.md').unlink()          # 旧 notes 来自 v2122，本包要重写

def rd(p):
    return p.read_text(encoding='utf-8', newline='')

def wr(p, t):
    assert '\r' not in t, 'CRLF 混入: %s' % p
    p.write_text(t, encoding='utf-8', newline='\n')

def sub(path, old, new, tag):
    p = DST / path
    t = rd(p)
    n = t.count(old)
    assert n == 1, '%s: 命中 %d 次（要求 1）' % (tag, n)
    wr(p, t.replace(old, new))
    print('  OK %-8s %s' % (tag, path))

K = 'op_kernel/radius.cpp'
H = 'op_host/radius.cpp'

# ---------- K1：multiB 段循环的防呆硬化（写错序的唯一可能入口） ----------
sub(K,
"""            if (qseg <= qcur) { qseg = nq; }   // 防呆：ptr 自相矛盾时退回整段（只可能变慢，不会写错序）""",
"""            //   [v2123 · 硬化] 防呆不猜：`ptr_y` 非单调（题面禁止的自相矛盾输入）时 fail-closed
            //   回父包厚路径。旧写法 `qseg = nq` 会带着 `rbCur != 0` 把**一个批的环序**套到后面
            //   所有查询上（写错序；本地桩不带排序模型 ⇒ 看不出来）。此刻还没写过任何输出
            //   （写在下面 batch 循环里）⇒ `return false` 无副作用。
            if (qseg <= qcur) { return false; }""",
'K1-guard')

# ---------- K2：入口放行 c2（segB），并去掉对未初始化 `tvSpin` 的依赖 ----------
sub(K,
"""        const bool fastOK =
            (tvBx == 1u) && (tvSpin == 0u) &&             // [v1950] `tvBy==1u` 不要求；[v2121] 撤销 segB""",
"""        //   ===== [v2123 · 落地] 把上面这段注释对应的 `segB` 真正接进入口 =====
        //   `bx > 1` 的正确性**完全由** `RadiusSmallDirect` 的 `multiB` 支按批保证（批内按 x 扫描
        //   序、批内截断、禁止跨批配对）；这里只放行，不做任何语义判断。`DD == 3`（c1/c7）与
        //   fp16（c7/c8）的 `multiB` 恒 false ⇒ 它们仍走父包 v2122 的 `bx == 1` 分支，逐字节同。
        const bool segB = (tvBx > 1u) && (tvD == 2u) && (tvFp16 == 0u) && (tvBy >= 1u);
        const bool fastOK =
            ((tvBx == 1u) || segB) &&                     // [v1950] `tvBy==1u` 不要求；[v2123] 多批走 `segB`""",
'K2-segB')

# ---------- K3：删掉 `tvSpin`（未初始化读）——三处 ----------
sub(K, """    uint32_t tvSpin;\n""", '', 'K3a-decl')
sub(K, """        tvSpin = tilUb.GetValue(10u);\n""", '', 'K3b-getvalue')
sub(K, """    tiling_data.spin       = tvSpin;""",
       """    tiling_data.spin       = 0u;      // [v2123] 该槽位已无读者（计时尺整条移除）""",
       'K3c-slowcopy')

# ---------- K4：删掉计时尺的 beta 分支（唯一读 `td_.spin` 的地方） ----------
sub(K,
"""    if (td_.spin != 0u) {
        const int64_t iters = static_cast<int64_t>(td_.spin) * 30000LL;   // 1 权重 ≈ 30k 次乘加
        uint64_t acc = 0;
        for (int64_t t = 0; t < iters; ++t) {
            acc = acc * 6364136223846793005ULL + static_cast<uint64_t>(t);
        }
        if (acc == 0x5DEECE66DULL) { args_.o0[0] = -777777LL; }
    }""",
"""    //   ===== [v2123 · 清理] 删除 v131 计时尺的 beta 分支 =====
    //   host 侧一直只算 `spin = min(m>>9,24)` 却**从来没有写进 tiling**（`tiling->spin` 零处写入）
    //   ⇒ 内核在这里读的是一个**未初始化**的 tiling 槽位，再由它决定是否跑 `spin*30000` 次乘加
    //   （1 权重 ≈ 70 µs，比 µs 四格整格还大两个数量级 ⇒ 它从来不是可用的测量工具，只是隐患）。
    //   删除后 `td_.spin` **零读者**，未初始化读彻底消失；`fastOK` 也不再引用 `tvSpin`
    //   （上半段同一处修改），故本清理对 8 格分类**不可观测**。""",
'K4-burnloop')

# ---------- H1：host 真正写出 `spin`（字段完整初始化） ----------
sub(H,
"""    spin = mw;
""",
"""    spin = mw;
    //   ===== [v2123 · 清理] 把 `spin` 真正写进 tiling =====
    //   此前只算不写 ⇒ 内核 `KernelRadius::Process` 读到的是未初始化槽位（v2123 已把那个消费者
    //   连同 `fastOK` 里的 `tvSpin` 一起删掉）。这一行只为"结构体字段被完整初始化"，
    //   对 8 格读数零影响。
    tiling->spin = spin;
""",
'H1-write-spin')

# ---------- 体检 ----------
print('\n--- 体检 ---')
tot = 0
for rel in ('NOTES.md', K, H, 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
    p = DST / rel
    if not p.exists():
        print('  (缺) %s' % rel); continue
    b = p.read_bytes()
    tot += len(b)
    print('  %-34s %7d B  CRLF=%d  md5=%s' % (rel, len(b), b.count(b'\r\n'),
          hashlib.md5(b).hexdigest()[:12]))
print('  上传面合计 = %d B (上限 390000)' % tot)
assert all((DST / r).read_bytes().count(b'\r\n') == 0
           for r in (K, H, 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h')), 'CRLF 非空'
print('OK')
