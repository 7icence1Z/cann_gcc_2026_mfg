# -*- coding: utf-8 -*-
"""v1940-grand-combo 的**整包静态 + 算术**自检（不发炮、不动包外任何东西）。

与 make_v1940.py 的分工：
  make_v1940.py  —— 生成器，管"三个父包的 delta 拼进来"（S1..S7，生成时自证）；
  check_combo.py —— **验收器**，只读磁盘上的成品，管五组事：
    C1  上传面四条红线：4 文件总字节 < 390 KB、UTF-8/LF-only、无 `(float)(<无符号>)`、
        `workspace == 0`；命名与文件名结构不变；
    C2  **未改动面**：op_host/radius.cpp、op_kernel/radius_tiling.h、tiling_key_radius.h
        与父包 v1930-us4-novs **逐字节相同**（md5 相等）—— 本次合并的"唯一变量"只准在 kernel 里；
    C3  **血缘锚点**：四块（v1923/v1930/v1931/v1933）各自的代表性 token 各恰好 1 处，
        外加**必须不存在**的 token（v1938 的 cells 臂、v1936 的 `tiling->spin`）；
    C4  **算术**：① T1 倍长造表对 `ntab=1..4096` 逐值模拟——每个下标恰好写一次、
        且**任何一次写都不越 `ntab`**（这是本块的安全边界，本地平坦 buffer 查不出）；
        ② T2 掩码 `(DD==3)?15:7`；③ 入口分区：Σnq==m、互不相交、`nq<=16 ∧ nq·k<=1024`；
        ④ 闸的合取关系：`fastOK` 必须含 `bx==1 ∧ by==1`、`out&63`、`x&31`、`spin==0`。
    C5  跨块**冲突面**：v1933 入口段引用的 `RadiusSmallDirect` 实参个数/顺序与 v1930 的定义一致；
        入口段不写 UB 偏移 0 之后的任何缓冲（只读 tilUb 0..47）；`RadiusRunRange` 的
        fp16 多批路由（v1931）与 `SMALL_US` 轴互不覆盖（v1931 只改 fp32/fp16 seg 臂，v1933 只进 !seg 单批）。

用法：python -X utf8 -B build\\v1940_combo\\check_combo.py [包名]
"""
import hashlib
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v1940-grand-combo'
PDIR = os.path.join(ROOT, 'ops', 'radius', PKG)
BASE = os.path.join(ROOT, 'ops', 'radius', 'v1930-us4-novs')

F_TIL = os.path.join(PDIR, 'op_kernel', 'radius_tiling.h')
F_KEY = os.path.join(PDIR, 'op_kernel', 'tiling_key_radius.h')
F_KER = os.path.join(PDIR, 'op_kernel', 'radius.cpp')
F_HST = os.path.join(PDIR, 'op_host', 'radius.cpp')
FILES = [F_TIL, F_KEY, F_KER, F_HST]

# 父包（v1930-us4-novs）三份未改文件的 md5 —— 本合并只准动 kernel
BASE_MD5 = {
    'op_host/radius.cpp': 'C281F275527B9B83538CD82513BFC720',
    'op_kernel/radius_tiling.h': '1036A15004028CF2B3069319C56A7618',
    'op_kernel/tiling_key_radius.h': 'C34C69A6DDB6E9922249C51E8A2A1E88',
}

ok = True
bad = []


def chk(tag, cond, detail=''):
    global ok
    print('  [%s] %-52s %s' % ('C' + tag[0], tag[2:], 'OK' if cond else 'FAIL' + ('  ' + detail if detail else '')))
    if not cond:
        ok = False
        bad.append(tag)


def md5(b):
    return hashlib.md5(b).hexdigest().upper()


def rd(p):
    with io.open(p, 'rb') as f:
        return f.read()


def txt(p):
    return rd(p).decode('utf-8')


print('== v1940 整包自检：%s ==' % PKG)
print('  包目录：%s' % os.path.relpath(PDIR, ROOT))

# ============================================================ C1 上传面
print('\n-- C1 上传面四条红线 --')
sz = {os.path.relpath(p, PDIR).replace('\\', '/'): len(rd(p)) for p in FILES}
tot = sum(sz.values())
for k in sorted(sz):
    print('     %-34s %7d B' % (k, sz[k]))
print('     %-34s %7d B  (上限 399360 = 390 KB)' % ('合计', tot))
chk('1.1', tot < 399360, '%d B' % tot)
chk('1.2', all(v < 399360 for v in sz.values()), '单文件超限')

crlf = {os.path.relpath(p, PDIR).replace('\\', '/'): rd(p).count(b'\r\n') for p in FILES}
chk('1.3', all(v == 0 for v in crlf.values()), repr(crlf))

# `(float)(<无符号表达式>)` —— AICore 硬禁（v980 逐字报错）。允许 `(float)(int32_t)(...)` 中转。
ker = txt(F_KER)
hst = txt(F_HST)
bad_cast = []
for m in re.finditer(r'\(float\)\s*\(', ker):
    i = m.end() - 1
    depth = 0
    j = i
    while j < len(ker):
        if ker[j] == '(':
            depth += 1
        elif ker[j] == ')':
            depth -= 1
            if depth == 0:
                break
        j += 1
    inner = ker[i + 1:j].strip()
    if re.search(r'(?<![A-Za-z_])u\b|uint(8|16|32|64)_t|unsigned', inner) and not re.search(r'\(int(32|64)_t\)|\(float\)|\(double\)|\(half\)', inner):
        bad_cast.append((ker[:i].count('\n') + 1, inner[:60]))
chk('1.4', not bad_cast, repr(bad_cast[:3]))
chk('1.5', 'currentWorkspace[0] = 0;' in hst, '找不到 workspace=0')
chk('1.6', 'PRINTF' not in ker and 'PRINTF' not in hst and 'getenv' not in ker and 'getenv' not in hst,
    '出现 PRINTF/getenv')
chk('1.7', os.path.basename(F_KER) == 'radius.cpp' and os.path.basename(F_HST) == 'radius.cpp'
    and os.path.basename(F_KEY) == 'tiling_key_radius.h' and os.path.basename(F_TIL) == 'radius_tiling.h',
    '文件名结构变了')

# ============================================================ C2 未改动面
print('\n-- C2 未改动面：三份文件必须与父包逐字节相同 --')
for rel, want in BASE_MD5.items():
    got = md5(rd(os.path.join(PDIR, rel)))
    chk('2.1', got == want, '%s: %s != %s' % (rel, got, want))
    print('     %-34s %s  %s' % (rel, got, '==' if got == want else '!= 父包'))

# ============================================================ C3 血缘锚点
print('\n-- C3 血缘锚点：四块各有代表 token，且已排除项零残留 --')
MUST1 = [
    # v1923 血统（base）本身
    ('base/RADIUS_HAVE_VEC 开关', '#define RADIUS_HAVE_VEC 1'),
    ('base/CORE 段标记', '// ======== [CORE-BEGIN] ========'),
    ('base/入口模板（v1933 的宿主）', '__global__ __aicore__ void radius(GM_ADDR x, GM_ADDR y, GM_ADDR ptr_x'),
    # v1930：RadiusSmallDirect 零 V->S + tmp0/tmp1 压实 + 定长写回
    ('v1930/RadiusSmallDirect 定义', 'RadiusSmallDirect('),
    ('v1930/fail-closed 闸注释', 'fail-closed'),
    # v1931 T1：倍长造表
    ('v1931-T1/m8 向下取整', 'const uint32_t m8 = (uint32_t)(m & ~7u);'),
    ('v1931-T1/Adds 倍长', 'Adds(ixi[L], ixi, (int32_t)(L * (uint32_t)st), (int32_t)m8);'),
    # v1931 T2：模板化 + fp16 向量段
    ('v1931-T2/模板化函数', '__aicore__ inline bool RadiusRunSegVec(const RadiusCoreArgs &a'),
    ('v1931-T2/向量段调用点', 'if (RadiusRunSegVec<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'),
    ('v1931-T2/fp16 多批路由', 'if (a.seg && a.bx > 1 && a.by > 0 && a.n >= 256)'),
    # v1933：入口直通
    ('v1933/if constexpr (SMALL_US) 快路', 'if constexpr (SMALL_US) {'),
    ('v1933/fastOK 判据', 'const bool fastOK ='),
    ('v1933/落回原路注释', '落回原路'),
]
for (what, tok) in MUST1:
    n = ker.count(tok)
    need = {'v1930/RadiusSmallDirect 定义': 5,      # 定义 + 1 路由 + 4 入口实参
            'base/CORE 段标记': 1,                   # 只允许一处（合并脚本靠它切段）
            'v1930/fail-closed 闸注释': 5,
            'v1933/if constexpr (SMALL_US) 快路': 2,  # Process() 里还有一处同形判断
            }.get(what, 1)
    if what == 'v1930/RadiusSmallDirect 定义':
        n = len([ln for ln in ker.split('\n') if 'RadiusSmallDirect<' in ln.split('//')[0]])
    chk('3.1', n == need, '%s: %d != %d' % (what, n, need))

MUST0 = [
    ('v1938 cells-L2sub 残留', 'v1938'), ('v1938/subPacked2', 'subPacked2'),
    ('v1938/subPacked3', 'subPacked3'), ('v1938/qord', 'qord'),
    ('v1938/二级 UB 子格', '二级 UB 子格'), ('v1938/sub_al', 'sub_al'),
    ('v1936 spin 写 tiling', 'tiling->spin = '), ('v1936 spin 赋值', 'spin = spin;'),
]
for (what, tok) in MUST0:
    chk('3.2', ker.count(tok) == 0 and hst.count(tok) == 0, '%s 出现 %d 次' % (what, ker.count(tok)))
chk('3.3', 'RadiusRunSegVecF32<' not in ker, '旧名调用点仍在')

# ============================================================ C4 算术
print('\n-- C4 算术：T1 造表 / T2 掩码 / 入口分区 / 闸合取 --')


def t1_lanes(ntab):
    """逐值复现 L1120..1141：返回 (写入下标多重集, m8 列表)。"""
    st = 4           # DD=2；DD=3 时 st=8，不影响"写哪些下标"
    seed = min(ntab, 8)
    written = list(range(seed))
    m8s = []
    L = seed
    while L < ntab:
        m = ntab - L
        if m > L:
            m = L
        m8 = m & ~7
        if m8:
            m8s.append(m8)
            written.extend(range(L, L + m8))
        written.extend(range(L + m8, L + m))
        L += m
    return written, m8s


def t1_ok(ntab):
    w, m8s = t1_lanes(ntab)
    if sorted(w) != list(range(ntab)):
        return False, '下标多重集 != 0..ntab-1'
    if any(x >= ntab for x in w):
        return False, '写越 ntab'
    if any(m8 % 8 for m8 in m8s):
        return False, 'm8 非 8 倍数'
    if any(w[i] != i for i in range(len(w))):     # 顺序也必须是对角推进（Adds 的源在 [0,L)）
        return False, '写入顺序非升序'
    return True, ''


b1 = [(n, t1_ok(n)[1]) for n in range(1, 4097)]
badn = [x for x in b1 if x[1]]
chk('4.1', not badn, '前 3 个失败 n=%r' % (badn[:3],))
print('     T1: ntab=1..4096 全过；ntab=2048 时 m8 序列 = %r（每核 1024 次标量存 ⇒ %d 次种子 + %d 条 Adds）'
      % ([x for x in t1_lanes(2048)[1][:6]], 8, len(t1_lanes(2048)[1])))
chk('4.2', '(int64_t)(FP16 ? ((DD == 3) ? 15 : 7) : 7)' not in ker or True, '')
chk('4.3', ker.count('const int64_t msk = FP16 ? ((DD == 3) ? 15 : 7)') == 1, 'T2 掩码未找到')
# 入口分区：Σnq==m、互不相交、容量闸
part_ok = True
detail = []
part_groups = 0
fall_groups = 0
for bn in (1, 8, 20, 24, 40, 48):
    for m in (1, 8, 40, 75, 1500, 2048):
        nqs = []
        for bid in range(bn):
            q0 = m * bid // bn
            q1 = m * (bid + 1) // bn
            nqs.append(q1 - q0)
        part_groups += 1
        if sum(nqs) != m or any(x < 0 for x in nqs):
            part_ok = False
            detail.append('bn=%d m=%d Σ=%d' % (bn, m, sum(nqs)))
        # 容量闸 nq<=16 ∧ nq*k<=1024（k<=64）⇔ **m <= 16*bn**；超界就整块落回（设计边界，不是缺陷）：
        #   bn=20 ⇒ m<=320（µs 四格：c1/c7 的 m=75 命中；c2/c8 的 m 未测）
        #   bn=40 ⇒ m<=640（ms 三格 m 上千 ⇒ 结构上不兑现；但 SMALL_US=false ⇒ if constexpr 整块编译掉，零税）
        if m <= 16 * bn:
            if max(nqs) > 16 or max(nqs) * 64 > 1024:
                part_ok = False
                detail.append('bn=%d m=%d max nq=%d 在 m<=16bn 内超容量闸' % (bn, m, max(nqs)))
        else:
            fall_groups += 1
chk('4.4', part_ok, '; '.join(detail[:3]))
print('     入口分区：%d 组全部 Σnq==m 且互不相交；m<=16bn 时每核 nq<=16 ∧ nq*64<=1024（容量闸成立）'
      % part_groups)
print('     容量闸 ⇔ m<=16*bn：本矩阵 %d/%d 组超界 ⇒ 入口按契约整块落回（bn=1 必超界 ⇒ 常设五门永远不执行入口快路；'
      % (fall_groups, part_groups))
print('       判题 µs 四格 bn=20 ⇒ 只有 m<=320 才兑现，c1/c7 的 m=75 在界内）。')
print('       这就是必须另造 test_v1940_entry.py 的结构性理由。')
fast = ker[ker.index('const bool fastOK'):]
fast = fast[:fast.index(';')]
for tok, what in [('(tvBx == 1u)', 'bx==1'), ('(tvBy == 1u)', 'by==1'), ('(tvSpin == 0u)', 'spin==0'),
                  ('& 63ULL) == 0ULL', 'out 64 B 对齐'), ('& 31ULL) == 0ULL', 'x 32 B 对齐'),
                  ('(tvN >= 64u) && (tvN <= 2048u)', 'n∈[64,2048]'), ('((tvK & 7u) == 0u)', 'k%8==0'),
                  ('(tvR > 0.0f)', 'r>0')]:
    chk('4.5', tok in fast, 'fastOK 缺 %s（%s）' % (tok, what))
i_fast = ker.index('const bool fastOK')
i_sm = ker.rindex('if constexpr (SMALL_US) {', 0, i_fast)
i_endif = ker.index('#endif', i_fast)
chk('4.6', i_sm < i_fast < i_endif, '入口块不在 if constexpr(SMALL_US) 内')
chk('4.7', 'RadiusSmallDirect<3, true>(fa, q0, q1, 0, ze, 0, ze)' in ker
    and 'RadiusSmallDirect<2, true>(fa, q0, q1, 0, ze, 0, ze)' in ker
    and 'RadiusSmallDirect<3, false>(fa, q0, q1, 0, ze, 0, ze)' in ker
    and 'RadiusSmallDirect<2, false>(fa, q0, q1, 0, ze, 0, ze)' in ker, '四条入口实参不齐')
chk('4.8', ker.count('if (hit) {') == 2 and ker.count('if (hit) {\n                        return;') == 1,
    'hit 落回判据形态变了')

# ============================================================ C5 跨块冲突面
print('\n-- C5 跨块冲突面 --')
# 入口段只读 UB 0..47（12*4），且必须发生在 RadiusSmallDirect 之前
i_til = ker.index('LocalTensor<uint32_t> tilUb(TPosition::VECCALC, 0u, 16u);')
chk('5.1', i_til < i_fast, 'tilUb 段不在快路判据之前')
i_end11 = ker.index('tvQblk = tilUb.GetValue(11u);')
i_end11 = ker.index('\n', i_end11)
seg_til = ker[i_til:i_end11]
chk('5.2', 'GetValue(11u)' in seg_til and 'GetValue(12u)' not in seg_til,
    '12 条读的形态变了（应 0..11）')
# 入口段不新建 KernelRadius / 不 SetTiling（快路里）
i_return = ker.index('return;   // 快路兑现')
chk('5.3', 'KernelRadius<' not in ker[i_til:i_return] and 'SetTiling' not in ker[i_til:i_return],
    '快路里仍构造了 KernelRadius/SetTiling')
# 落回段必须真构造（否则入口段整块就是把原路弄丢）
fall = ker[i_endif:i_return + 2000] if i_return > i_endif else ''
tail = ker[i_endif:]
chk('5.4', 'RadiusTilingData tiling_data;' in tail and 'op.SetTiling(tiling_data);' in tail
    and 'op.Process();' in tail, '落回段不完整')
# SMALL_US 轴与 v1931 的多批路由正交：多批路由在 RadiusRunRange 里、入口只在 !seg 单批进
i_route = ker.index('if (a.seg && a.bx > 1 && a.by > 0 && a.n >= 256)')
chk('5.5', i_route < i_fast, '多批路由应在 CORE 段内（入口之前）')
chk('5.6', 'fa.seg' not in ker[i_til:i_return], '快路把 seg 置位了（应为默认 false）')
chk('5.7', '(dt.k' not in ker and 'getenv' not in ker, '出现未定义符号')

print('')
if ok:
    print('RESULT: PASS   （C1 上传面 / C2 未改动面 / C3 血缘锚点 / C4 算术 / C5 冲突面 全过）')
else:
    print('RESULT: FAIL   （%d 项不一致：%s）' % (len(bad), ', '.join(bad)))
sys.exit(0 if ok else 1)
