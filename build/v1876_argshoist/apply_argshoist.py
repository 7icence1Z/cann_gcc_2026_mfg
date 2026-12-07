# -*- coding: utf-8 -*-
"""build/v1876_argshoist/apply_argshoist.py

用途：从 `ops/radius/v1791-small-direct-gm` 整目录复制出 `ops/radius/v1876-c4-argshoist`，
      并在其 `op_kernel/radius.cpp` 上打唯一变量补丁（BLUEPRINT §5.5 / §7 P2）。

唯一变量：`RadiusCellExact<DD>` 与 `RadiusCellGroup<DD, FP16>` 入口把 `const RadiusCoreArgs &a`
          的循环不变量提升为函数局部 const（ak / an / ar2 / aign / ao0 / ao1），热循环只读局部量。
          —— 不增 UB、不碰 SMALL_US、不动其余 3 个上传文件。

纪律：
  * 全程二进制读写，显式 UTF-8 + LF（写完自检 CRLF == 0）。
  * 绝不修改 `ops/radius/v1791-small-direct-gm`（只读基线），绝不 git 写操作。
  * `--check` 只校验，不重写；`--dry` 只报告替换命中次数。

用法：
  python -X utf8 -B build\\v1876_argshoist\\apply_argshoist.py          # 重建包（copy + patch）
  python -X utf8 -B build\\v1876_argshoist\\apply_argshoist.py --check  # 校验
"""
import hashlib
import pathlib
import re
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
BASE = ROOT / 'ops' / 'radius' / 'v1791-small-direct-gm'
DST = ROOT / 'ops' / 'radius' / 'v1876-c4-argshoist'
KSRC = 'op_kernel/radius.cpp'
UP_FILES = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
            'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']

BASE_MD5 = {
    'op_kernel/radius.cpp': '849c2e251f4bf0b7f8f81b89c2a31285',
    'op_kernel/radius_tiling.h': '1036a15004028cf2b3069319c56a7618',
    'op_kernel/tiling_key_radius.h': 'c34c69a6ddb6e9922249c51e8a2a1e88',
    'op_host/radius.cpp': 'c281f275527b9b83538cd82513bfc720',
}

MARK = '[v1876'

# ---------------------------------------------------------------- 补丁（唯一变量）
P = []


def add(label, old, new):
    P.append((label, old, new))


# ==== RadiusCellExact ====
add('E0 入口提升',
    """    const int al = (used+63)&~63;
    int pending = 0;
""",
    """    // [v1876 · 唯一机制变量] 别名重载消除（BLUEPRINT §5.5 / §7 P2）：把 `const RadiusCoreArgs &a`
    //   的循环不变量一次性提升为函数局部 const 标量/指针。
    //   机理：热循环内 `a.o0[...] = ...` 写穿 GM 后，编译器无法排除它改写 `a`（字段在 scalar memory）
    //   ⇒ 每次内层迭代重新加载 a.k / a.r2 / a.ignSame / a.o0 / a.o1（各 ≈73 cycle，见 OPLAW §2）。
    //   提升后循环体不再触碰 `a.*` ⇒ 无重载；这些值在本次调用内恒不变 ⇒ 输出逐位不变。
    //   注：本仓 ops/radius 与 refs/ 均无 `__restrict__` 真机先例 ⇒ 按纪律只用普通局部 const 指针。
    const int64_t ak = a.k;
    const float ar2 = a.r2;
    const bool aign = a.ignSame;
    __gm__ int64_t * const ao0 = a.o0;
    __gm__ int64_t * const ao1 = a.o1;
    const int al = (used+63)&~63;
    int pending = 0;
""")
add('E1 kk 用 ak', '    const int kk = (int)a.k;', '    const int kk = (int)ak;')
add('E2 满槽判断', '            if (count == a.k) { continue; }', '            if (count == ak) { continue; }')
add('E3 半径比较', """            CompareScalar(u.mask,u.dist,a.r2,CMPMODE::LE,al);
            PipeBarrier<PIPE_V>();
            uint64_t nh = 0;
""", """            CompareScalar(u.mask,u.dist,ar2,CMPMODE::LE,al);
            PipeBarrier<PIPE_V>();
            uint64_t nh = 0;
""")
add('E4 对齐探测指针', """                __gm__ int64_t *p0 = &a.o0[i*a.k];
                __gm__ int64_t *p1 = &a.o1[i*a.k];
""", """                __gm__ int64_t *p0 = &ao0[i*ak];
                __gm__ int64_t *p1 = &ao1[i*ak];
""")
add('E5 ignSame 二分门', '                    if (ok && a.ignSame) {', '                    if (ok && aign) {')
add('E6 标量回退循环门', '            for (int j=0; j<(int)nh && count<a.k; ++j) {',
    '            for (int j=0; j<(int)nh && count<ak; ++j) {')
add('E7 标量回退剔自身', '                if (id<0 || (a.ignSame && id==i)) { continue; }',
    '                if (id<0 || (aign && id==i)) { continue; }')
add('E8 逐槽写', """                a.o0[i*a.k+count] = i;
                a.o1[i*a.k+count] = id;
""", """                ao0[i*ak+count] = i;
                ao1[i*ak+count] = id;
""")
add('E9 pending 统计', '            pending += count < a.k;', '            pending += count < ak;')
add('E10 整行落盘缓冲', """                g0.SetGlobalBuffer(&a.o0[hi * a.k]);
                g1.SetGlobalBuffer(&a.o1[hi * a.k]);
""", """                g0.SetGlobalBuffer(&ao0[hi * ak]);
                g1.SetGlobalBuffer(&ao1[hi * ak]);
""")

# ==== RadiusCellGroup ====
add('G0 入口提升', """                                       int first, int nq) {
    float lo[3]={}, hi[3]={};
""", """                                       int first, int nq) {
    // [v1876 · 同一机制] group 侧：a.n / a.r2 / a.k / a.o0 / a.o1 提升为局部 const（理由同 RadiusCellExact）。
    const int64_t ak = a.k;
    const int64_t an = a.n;
    const float ar2 = a.r2;
    __gm__ int64_t * const ao0 = a.o0;
    __gm__ int64_t * const ao1 = a.o1;
    float lo[3]={}, hi[3]={};
""")
add('G1 slab 循环', """    for (int st=0; st<a.n; st+=u.slab) {
        int len = a.n-st < u.slab ? (int)(a.n-st) : u.slab;
""", """    for (int st=0; st<an; st+=u.slab) {
        int len = an-st < u.slab ? (int)(an-st) : u.slab;
""")
add('G2 首轮半径比较', """        CompareScalar(u.mask,u.dist,a.r2,CMPMODE::LE,al);
        PipeBarrier<PIPE_V>();
        auto mask = u.mask.ReinterpretCast<uint32_t>();
""", """        CompareScalar(u.mask,u.dist,ar2,CMPMODE::LE,al);
        PipeBarrier<PIPE_V>();
        auto mask = u.mask.ReinterpretCast<uint32_t>();
""")
add('G3 重载后半径比较', """                CompareScalar(u.mask,u.dist,a.r2,CMPMODE::LE,al);
                PipeBarrier<PIPE_V>();
            }
        }
""", """                CompareScalar(u.mask,u.dist,ar2,CMPMODE::LE,al);
                PipeBarrier<PIPE_V>();
            }
        }
""")
add('G4 末 slab 判据', '        if (used && st+len==a.n) {', '        if (used && st+len==an) {')
add('G5 尾部补 -1', """        int64_t slot=(epoch+u.rows.GetValue(first+q))*a.k;
        for (int64_t j=u.counts.GetValue(q); j<a.k; ++j) { a.o0[slot+j]=-1; a.o1[slot+j]=-1; }
""", """        int64_t slot=(epoch+u.rows.GetValue(first+q))*ak;
        for (int64_t j=u.counts.GetValue(q); j<ak; ++j) { ao0[slot+j]=-1; ao1[slot+j]=-1; }
""")

EXACT_HEAD = 'template<int DD>\n__aicore__ inline int RadiusCellExact('
GROUP_HEAD = 'template<int DD, bool FP16>\n__aicore__ inline void RadiusCellGroup('
AFTER_GROUP = 'template<int DD, bool FP16>\n__aicore__ inline bool RadiusQueryCells('
SCOPE_FIELDS = ('k', 'n', 'r2', 'ignSame', 'o0', 'o1')


def md5b(b):
    return hashlib.md5(b).hexdigest()


def die(msg):
    print('RESULT: FAIL — ' + msg)
    sys.exit(1)


def patch(text):
    for label, old, new in P:
        n = text.count(old)
        if n != 1:
            die('%s: 命中 %d 次（要求 1 次）' % (label, n))
        text = text.replace(old, new)
    return text


HOIST_RE = re.compile(r'^\s*(?:const\s+)?(?:int64_t|float|bool|__gm__)'
                      r'[^=]*=\s*a\.(?:k|n|r2|ignSame|o0|o1)\s*;$')


def scope_report(text, hoist_expect):
    """确认两个函数体内除入口提升这 5 行外，再无 `a.<field>` 访问（注释行除外）。"""
    bad, hoisted = [], {}
    for name, head, tail in (('RadiusCellExact', EXACT_HEAD, GROUP_HEAD),
                             ('RadiusCellGroup', GROUP_HEAD, AFTER_GROUP)):
        i = text.index(head)
        j = text.index(tail, i)
        hoisted[name] = 0
        for off, line in enumerate(text[i:j].split('\n')):
            code = line.split('//')[0]
            if HOIST_RE.match(line):
                hoisted[name] += 1
                continue
            for f in SCOPE_FIELDS:
                if ('a.' + f) in code:
                    bad.append('%s +%d: %s' % (name, off, line.strip()))
    for name, n in hoisted.items():
        if n != hoist_expect[name]:
            bad.append('%s 入口提升行数 = %d（期望 %d）' % (name, n, hoist_expect[name]))
    return bad


def main():
    check = '--check' in sys.argv[1:]
    dry = '--dry' in sys.argv[1:]

    if not BASE.is_dir():
        die('基线包不存在: %s' % BASE)
    for f, h in BASE_MD5.items():
        if md5b((BASE / f).read_bytes()) != h:
            die('基线 %s 的 md5 变了（已被改动？）' % f)

    if not check:
        assert DST.name == 'v1876-c4-argshoist' and DST.parent == ROOT / 'ops' / 'radius'
        if DST.exists():
            shutil.rmtree(DST)
        shutil.copytree(BASE, DST)
        src = (DST / KSRC).read_bytes()
        text = src.decode('utf-8')
        if '\r' in text:
            die('基线 radius.cpp 含 CR（不应发生）')
        if dry:
            for label, old, new in P:
                print('  %-22s old x%d' % (label, text.count(old)))
            return
        text = patch(text)
        (DST / KSRC).write_bytes(text.encode('utf-8'))

    # ---------------- 校验 ----------------
    text = (DST / KSRC).read_text(encoding='utf-8')
    raw = (DST / KSRC).read_bytes()
    errs = []
    if b'\r\n' in raw or b'\r' in raw:
        errs.append('CRLF/CR 残留')
    for f in UP_FILES:
        if f == KSRC:
            continue
        if (DST / f).read_bytes() != (BASE / f).read_bytes():
            errs.append('%s 与 v1791 不逐字节一致' % f)
    if text.count(MARK) < 2:
        errs.append('缺 %s 补丁标记' % MARK)
    bad = scope_report(text, {'RadiusCellExact': 5, 'RadiusCellGroup': 5})
    if bad:
        errs.append('函数体内仍有 a.* 访问: ' + '; '.join(bad[:5]))
    # 上传文件集必须齐全
    for f in UP_FILES:
        if not (DST / f).is_file():
            errs.append('缺上传文件 %s' % f)
    if errs:
        die('；'.join(errs))
    print('RESULT: OK')
    print('  包       : ops/radius/v1876-c4-argshoist')
    print('  radius.cpp md5 = %s  (%d B)' % (md5b(raw), len(raw)))
    print('  CRLF = %d' % raw.count(b'\r\n'))
    print('  其余 3 个上传文件与 v1791 逐字节一致')
    print('  两函数体内 a.{k,n,r2,ignSame,o0,o1} 残留 = 0')


if __name__ == '__main__':
    main()
