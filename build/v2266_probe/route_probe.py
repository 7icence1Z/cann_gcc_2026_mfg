# -*- coding: utf-8 -*-
"""v2266-c2-revert 的路由取证 + 薄路径语义取证（只读冻结文件，不动任何 `ops/radius/` 包）。

⚠️ 为什么不能用 `build/v2202_suite/run_suite.py` 直接交差：
   它的 RUNTIME 里写的是 `RadiusRunRange<DD, FP16>(av[bid])`，而 `SMALL_US` 的默认模板实参是
   **false** ⇒ `if constexpr (SMALL_US)` 整个 `RadiusSmallDirect` 薄路径**一次都不跑**
   （实测：34/34 全绿的跑法下 `thin_ent` 恒 0，连 `v2265` 都进不了薄核）。
   ⇒ 那套 34 例对 µs 四格的机身**零覆盖**。本探针把 `RadiusRunRange` 显式实例化成 `SMALL_US=true`，
      才真正跑到 c1/c2/c7/c8 的机身。

本探针做两件事：
  A. 路由：三颗原子计数器（thin_ent / thin_rej / runseg），证 `v2265` 的 c2 被 `segA` 臂吃下，
     `v2266` 的 c2 被入口闸拒后落回 `RadiusRunSegVec`。
  B. 语义：同一批薄形状（c1/c2/c7/c8 各一）在两版 exe 下的输出**逐字节相同**，且都等于 golden。
"""
import io
import os
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as rs  # noqa: E402

# ---- ① 把驱动改成显式 `SMALL_US = true`（只在内存里改，不落盘到冻结目录）----
#   驱动正文来自 `ab.DRV`（drv.cpp），`RadiusRunRange<DD, FP16>(av[bid])` 出现在 DRVFIX 的"新文本"里，
#   `SMALL_US` 走默认模板实参 false ⇒ 薄路径一次都不跑。这里只改 DRVFIX 的新文本。
_n = 0
_newfix = []
for _old, _new in rs.DRVFIX:
    _c = _new.count('RadiusRunRange<DD, FP16>')
    _n += _c
    _newfix.append((_old, _new.replace('RadiusRunRange<DD, FP16>', 'RadiusRunRange<DD, FP16, true>')))
assert _n == 2, 'DRVFIX 新文本里 `RadiusRunRange<DD, FP16>` 命中 %d 次（期望 2）' % _n
rs.DRVFIX = _newfix

# ---- ② 三颗路由计数器 ----
rs.DECL += (
    'static long long g_v2266_thin_ent = 0;   // 以 seg ∧ bx>1 形状进 RadiusSmallDirect 的次数\n'
    'static long long g_v2266_thin_rej = 0;   // 被薄路径入口闸 return false 的次数\n'
    'static long long g_v2266_thin_ok  = 0;   // 通过入口闸、薄路径机身真跑的次数\n'
    'static long long g_v2266_runseg   = 0;   // 进 RadiusRunSegVec 的次数\n'
)
rs.DUMP = rs.DUMP + (
    '\nnamespace { struct V2266Dump { ~V2266Dump() {\n'
    '    fprintf(stderr, "SORT route_thin=%lld route_rej=%lld route_ok=%lld route_runseg=%lld\\n",\n'
    '        g_v2266_thin_ent, g_v2266_thin_rej, g_v2266_thin_ok, g_v2266_runseg);\n'
    '} } g_v2266_dump; }\n'
)
rs.INJ = rs.INJ + [
    ('    if (!((!a.seg) || (a.bx == 1) || segA) || n < 64',
     '    if (a.seg && (a.bx > 1)) { __atomic_fetch_add(&g_v2266_thin_ent, 1, __ATOMIC_RELAXED); }\n'
     '    if (!((!a.seg) || (a.bx == 1) || segA) || n < 64'),
    ('        a.m >= 16777215) {\n        return false;',
     '        a.m >= 16777215) {\n'
     '        __atomic_fetch_add(&g_v2266_thin_rej, 1, __ATOMIC_RELAXED);\n'
     '        return false;'),
    ('    const int64_t sLo = qs0 * kk;',
     '    __atomic_fetch_add(&g_v2266_thin_ok, 1, __ATOMIC_RELAXED);\n'
     '    const int64_t sLo = qs0 * kk;'),
    ('    const int64_t msk = FP16 ? ((DD == 3) ? 15 : 7) : ((DD == 3) ? 7 : 3);',
     '    __atomic_fetch_add(&g_v2266_runseg, 1, __ATOMIC_RELAXED);\n'
     '    const int64_t msk = FP16 ? ((DD == 3) ? 15 : 7) : ((DD == 3) ? 7 : 3);'),
]

# ---- ③ 薄形状用例：`SMALL_US=true` ∧ 薄闸 `n ∈ [64,2048]` ∧ `(kk&7)==0` ∧ `m*k < 65536` ----
#    c2 还必须 `bx>1 ∧ by>0 ∧ D=2 ∧ !fp16 ∧ kk<64` 才会命中 `segA`。
PROBE_CASES = [
    ('c2thin-d2k32-f32-bx2by2', dict(n=1024, m=448, d=2, k=32, r=6.0, dtype='f32', bx=2, by=2, half=400)),
    ('c1thin-d3k8-f32', dict(n=1024, m=75, d=3, k=8, r=6.0, dtype='f32', bx=1, by=1, half=400)),
    ('c7thin-d3k8-f16', dict(n=1024, m=75, d=3, k=8, r=6.0, dtype='f16', bx=1, by=1, half=400)),
    ('c8thin-d2k8-f16-by2', dict(n=1024, m=40, d=2, k=8, r=6.0, dtype='f16', bx=1, by=2, half=400)),
]
BNS = (1, 20, 40)


def one_pkg(pkg, out, rawmap, cdtbox):
    exe, cdt = rs.build_exe(pkg, '_route')
    cdtbox[0] += cdt
    out.write('  [%s] 编译 OK %.2f s -> %s\n' % (pkg, cdt, os.path.basename(exe)))
    for name, kw, in PROBE_CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _, case = rs.ab.case_of(name, kw['n'], kw['m'], kw['d'], kw['k'], kw['r'],
                                ign=False, dtype=kw['dtype'], seed=seed, nohit=False,
                                same=False, bx=kw['bx'], by=kw['by'], half=kw['half'])
        for bn in BNS:
            op = os.path.join(rs.OUTD, 'probe_%s_%s_b%d.txt' % (pkg, name, bn))
            raw, err = rs.ab.run(exe, case, op, bn)
            st = rs.parse_all(err or '')
            ok = raw is not None
            gok, gmsg, _ = rs.cmp_gold(raw, case) if ok else (False, 'CRASH', '')
            rawmap[(name, bn)] = raw
            out.write('  %-22s b%-2d %-5s thin_ent=%-4d rej=%-4d thin_ok=%-4d runseg=%-4d golden=%s\n'
                      % (name, bn, 'RUN' if ok else 'CRASH',
                         st.get('route_thin', 0), st.get('route_rej', 0),
                         st.get('route_ok', 0), st.get('route_runseg', 0),
                         'OK' if gok else (gmsg + ' ' + (err or '')[-100:].replace('\n', ' '))))


def main():
    path = os.path.join(ROOT, 'build', '_tmp_v2266_route.txt')
    out = io.open(path, 'w', encoding='utf-8', newline='\n')
    out.write('=' * 104 + '\n')
    out.write('[v2266 路由/语义插桩] 驱动已改为 `RadiusRunRange<DD, FP16, **true**>`（= 真机 µs 四格的实例化）\n')
    out.write('  计数器：thin_ent（seg∧bx>1 进薄核）/ thin_rej（入口闸拒）/ runseg（进 RadiusRunSegVec）\n')
    out.write('=' * 104 + '\n')
    a, b, cdtb = {}, {}, [0.0]
    try:
        out.write('---- 对照：v2265-c5-postS-ign（`segA` 原式 = v2136 起 T85 的机身）----\n')
        one_pkg('v2265-c5-postS-ign', out, a, cdtb)
        out.write('---- 本包：v2266-c2-revert（`segA = false`）----\n')
        one_pkg('v2266-c2-revert', out, b, cdtb)
        out.write('-' * 104 + '\n')
        same = diff = 0
        for k in a:
            if a[k] is None or b.get(k) is None:
                out.write('  %-22s b%-2d  ✗ 缺输出\n' % (k[0], k[1]))
                diff += 1
            elif a[k] == b[k]:
                same += 1
            else:
                out.write('  %-22s b%-2d  ✗ 两版输出不同（%d vs %d tok）\n'
                          % (k[0], k[1], len(a[k].split()), len(b[k].split())))
                diff += 1
        out.write('两版输出逐字节比对: 相同 %d / 不同 %d（共 %d 组）\n' % (same, diff, len(a)))
        out.write('总编译 %.2f s\n' % cdtb[0])
    finally:
        out.close()
    sys.stdout.write(io.open(path, encoding='utf-8').read())


if __name__ == '__main__':
    main()
