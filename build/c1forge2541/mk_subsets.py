# -*- coding: utf-8 -*-
# [v2541-c1forge 派生] 从 v2541-c1forge 造两个子集包：
#   v2549-c1ops   = 只保留站点 ②③（站点 ① 整段回滚成父包 v2523-c4dbl 原样）
#   v2550-c1entry = 只保留站点 ① （站点 ②③ 整段回滚成父包原样）
# 做法：整目录复制 => 用**逐字剪贴**父包原文替换目标站点 => 用 difflib 断言"改动只落在该站点"。
import difflib
import hashlib
import io
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OPS = os.path.join(ROOT, 'ops', 'radius')
BASE = 'v2523-c4dbl'
SRC = 'v2541-c1forge'

KERN = os.path.join('op_kernel', 'radius.cpp')


def rd(p):
    return io.open(p, encoding='utf-8', newline='').read()


def wr(p, t):
    assert '\r' not in t, p + ' 出现 CR'
    io.open(p, 'w', encoding='utf-8', newline='\n').write(t)


def md5(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest()


PS = rd(os.path.join(OPS, BASE, KERN)).split('\n')          # 父包行表
PS_BLOCK = {
    # 逐字剪贴的父亲原文（1-based 闭区间）
    'site1': '\n'.join(PS[6033:6066]),   # L6034-L6066  12 次 4 B `tg[0..11]` 读 + 其原注释
    'site2': '\n'.join(PS[2685:2698]),   # L2686-L2698  `for (t < rem)` 的 rem 条 Duplicate
    'site3': '\n'.join(PS[2815:2818]),   # L2816-L2818  循环 nq 条 Duplicate（那一道 PIPE_V 留在原处不复制）
}


def diff_ranges(a, b, name):
    """返回两段文本的行级改动区间（1-based，仅 replace/insert/delete）。"""
    A = a.split('\n')
    B = b.split('\n')
    sm = difflib.SequenceMatcher(None, A, B, autojunk=False)
    out = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag != 'equal':
            out.append((tag, i1 + 1, i2, j1 + 1, j2))
    print('  DIFF %-28s 改动块 %d 个' % (name, len(out)))
    for tag, i1, i2, j1, j2 in out:
        print('       %-8s A[%d:%d] -> B[%d:%d]' % (tag, i1, i2, j1, j2))
    return out


def build(dst, keep):
    """keep = 要保留的站点集合；其余站点回滚成父包原文。"""
    dp = os.path.join(OPS, dst)
    assert not os.path.exists(dp), dst + ' 已存在，不覆盖'
    shutil.copytree(os.path.join(OPS, SRC), dp)
    kp = os.path.join(dp, KERN)
    t = rd(kp)
    print('=== %s ===' % dst)

    if 'site1' not in keep:
        s = t.index('    {\n        //   ===== [v2541-c1forge · 唯一变量] 入口 tiling 取数')
        e = t.index('#ifdef RADIUS_HAVE_VEC', s)
        t = t[:s] + PS_BLOCK['site1'] + '\n' + t[e:]
        # `tg8` 在父包里本来就有 3 处（L4705-L4707，与站点①无关），故比个数而不比有无
        assert t.count('tg8') == '\n'.join(PS).count('tg8') == 3, t.count('tg8')
        assert 'tiling) & 7u' not in t and '6 次 8 B GM 标量读' not in t
        assert t.count('[v2541-c1forge') == 2
        print('  站点① 已回滚成父包 L6034-L6066 原文')

    if 'site2' not in keep:
        s = t.index('        //   ===== [v2541-c1forge · 站点②]')
        e = t.index('        if (!segA) {\n        PipeBarrier<PIPE_V>();'
                    '                       // 预填 → GatherMask', s)
        t = t[:s] + PS_BLOCK['site2'] + '\n' + t[e:]
        assert 'Duplicate(tmpf, -1.0f, (int32_t)(rem * asw))' not in t
        assert 'v2541-c1forge · 站点②' not in t
        print('  站点② 已回滚成父包 L2686-L2698 原文')

    if 'site3' not in keep:
        s = t.index('    //   ===== [v2541-c1forge · 站点③]')
        e = t.index('    PipeBarrier<PIPE_V>();\n    Cast(o1i, cS, RoundMode::CAST_ROUND, tot8i);', s)
        t = t[:s] + PS_BLOCK['site3'] + '\n' + t[e:]
        assert 'for (int64_t sp = 1; sp < nq; sp <<= 1)' not in t
        assert 'v2541-c1forge · 站点③' not in t
        print('  站点③ 已回滚成父包 L2816-L2819 原文')

    wr(kp, t)
    # 逐文件体检
    for rel in (KERN, 'op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        b = open(os.path.join(dp, rel), 'rb').read()
        tt = b.decode('utf-8')
        assert b.count(b'\r\n') == 0 and b.count(b'\r') == 0
        assert not [c for c in tt if ord(c) < 0x20 and c not in '\n\t']
        assert tt.count('\ufffd') == 0
        print('  %-30s %8d B  %s' % (rel, len(b), md5(os.path.join(dp, rel))))
    cur = rd(kp)
    print('  相对父包的改动：')
    d_p = diff_ranges('\n'.join(PS), cur, dst + ' vs 父包')
    print('  相对 v2541 的改动：')
    diff_ranges(rd(os.path.join(OPS, SRC, KERN)), cur, dst + ' vs v2541')
    return d_p, cur


build('v2549-c1ops', keep=('site2', 'site3'))
build('v2550-c1entry', keep=('site1',))
print('DONE')
