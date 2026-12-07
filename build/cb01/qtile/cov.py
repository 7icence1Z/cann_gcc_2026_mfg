# -*- coding: utf-8 -*-
"""build/cb01/qtile/cov.py —— 自建覆盖度读数（只在本地 CPU 桩上跑；不碰真机、不碰平台、不发炮）

回答的是 AGENTS ⑳ 要求的那件事：新路径**真的执行了几次**，而不是"门禁条件成立过"。
做法：把 `ops/radius/<pkg>/op_kernel/radius.cpp` 的 [CORE-BEGIN]..[CORE-END] 抽出来，
     按 `build/research/2dtile/ab2dt.py` 同一套 TU 拼装（shim2dt.h + 驱动）**只编 B 列**，
     并在我自己这份驱动副本里插一条**逐块**打印（原 `drv.cpp` 一个字节都不改）。
     内核里的计数器定义在 `#if defined(FPGATE_LAND)` 里 ⇒ 只有本机门禁看得到，真机不存在。

用法：
    python -B build\\cb01\\qtile\\cov.py [包名]
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))


def _load(path, name):
    sp = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


SIM = _load(os.path.join(ROOT, 'tools', 'radius_hostsim.py'), 'radius_hostsim')
AB = _load(os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'), 'ab2dt')

PKG = sys.argv[1] if len(sys.argv) > 1 else 'v1290-qtile8'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
SHIM = os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h')
DRV = os.path.join(ROOT, 'build', 'research', '2dtile', 'drv.cpp')
OUTD = os.path.join(HERE, 'cov')
os.makedirs(OUTD, exist_ok=True)
AB.CASE = os.path.join(OUTD, '_case.txt')          # 不占原目录的临时名，避免并发串味

# ---- 我在驱动副本里插的逐块打印（`a.q1-a.q0` = 本核拿到的查询数 nq）----
ANCHOR = '        RadiusRunRange<DD, FP16>(a);'
INJECT = ANCHOR + '''
#if defined(FPGATE_LAND)
        { static long long pb = 0, ps = 0, pt = 0, pk = 0;
          fprintf(stderr, "COVB bid=%lld nq=%lld bat=%lld sca=%lld skip=%lld tail=%lld\\n",
                  (long long)bid, (long long)(a.q1 - a.q0),
                  (long long)(g_qt8_bat - pb), (long long)(g_qt8_sca - ps),
                  (long long)(g_qt8_skip - pk), (long long)(g_qt8_tail - pt));
          pb = g_qt8_bat; ps = g_qt8_sca; pk = g_qt8_skip; pt = g_qt8_tail; }
#endif
'''

DUMP = '''
// [cb01/qtile] 进程退出时打总量（只在本脚本的 TU 里存在）
static struct Qt8Dump { ~Qt8Dump() {
    fprintf(stderr, "COV8 grp=%lld bat=%lld sca=%lld skip=%lld tail=%lld\\n",
            g_qt8_grp, g_qt8_bat, g_qt8_sca, g_qt8_skip, g_qt8_tail);
} } g_qt8_dump;
'''


def compose():
    shim = io.open(SHIM, encoding='utf-8').read()
    drv = io.open(DRV, encoding='utf-8').read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = SIM.extract_core(KERNEL)
    if 'g_qt8_bat' not in core:
        raise SystemExit('这个包没有 g_qt8_bat 计数器：%s' % KERNEL)
    if ANCHOR not in drv:
        raise SystemExit('驱动锚点找不到，drv.cpp 变了？')
    drv = drv.replace(ANCHOR, INJECT, 1) + DUMP
    parts = [
        '// build/cb01/qtile/cov.py 生成，勿手改  %s' % PKG,
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        shim, 'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_cov.cpp' % PKG)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_cov.exe' % PKG)
    p = subprocess.run([AB.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % PKG)
    return exe, tu


# name, n, m, d, k, r, dtype, ign, same, half   （前 8 条与 build/v1032_pc.py 逐字相同）
CASES = [
    ('cells-c4like-k64',      20000,  6000, 2, 64,  6.0, 'f32', False, False, 400),
    ('cells-c4like-dense64',  20000,  6000, 2, 64,  2.0, 'f32', False, False, 4),
    ('cells-c4like-k8',       16384,  6144, 2, 8,   6.0, 'f32', False, False, 400),
    ('cells-c4like-k128',     24576,  6144, 2, 128, 6.0, 'f32', False, False, 400),
    ('cells-c4like-d3-k32',   20000,  6000, 3, 32,  6.0, 'f32', False, False, 400),
    ('cells-c5like-f16-k64',  61440,  5100, 3, 64,  6.0, 'f16', False, False, 400),
    ('cells-c5like-f16-d2',   61440,  5100, 2, 32,  6.0, 'f16', False, False, 400),
    ('cells-ign-k16',         20000, 20000, 2, 16,  6.0, 'f32', True,  True,  400),
    # ---- 我自己加的稠密档：把"新路径到底能跑满"这件事逼出来（判题密度只有 h≈37<k）----
    ('qt8-dense-half2-k64',   20000,  6000, 2, 64,  2.0, 'f32', False, False, 2),
    ('qt8-dense-half1-k64',   20000,  6000, 2, 64,  2.0, 'f32', False, False, 1),
    ('qt8-dense-r4-k64',      20000,  6000, 2, 64,  4.0, 'f32', False, False, 2),
    ('qt8-dense-k32-half1',   20000,  6000, 2, 32,  2.0, 'f32', False, False, 1),
    ('qt8-dense-d3-k64',      20000,  6000, 3, 64,  2.0, 'f32', False, False, 1),
    ('qt8-tail-m5100',        61440,  5100, 2, 64,  2.0, 'f32', False, False, 2),
]


def parse(stderr_text):
    tot, per = {}, []
    for ln in stderr_text.split('\n'):
        ln = ln.strip()
        if ln.startswith('COV8 '):
            for it in ln[5:].split():
                k, v = it.split('=')
                tot[k] = int(v)
        elif ln.startswith('COVB '):
            d = {}
            for it in ln[5:].split():
                k, v = it.split('=')
                d[k] = int(v)
            per.append(d)
    return tot, per


def main():
    exe, tu = compose()
    print('== cov: %s   TU=%s' % (PKG, os.path.basename(tu)))
    print('（本脚本只证"新路径真跑了几次"，不是性能证据；本地桩无排序模型）')
    bad = 0
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = AB.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        for bn in (1, 40):
            out = os.path.join(OUTD, '%s.%s.%d.cov.txt' % (PKG, name, bn))
            rB, eB = AB.run(exe, c, out, bn)
            if rB is None:
                print('  %-22s bn=%-2d 运行失败 %s' % (name, bn, eB[:120]))
                bad += 1
                continue
            tot, per = parse(eB)
            if not tot:
                print('  %-22s bn=%-2d 计数器没打印出来（探针没被编进去？）' % (name, bn))
                bad += 1
                continue
            # 逐核汇总（bn=1 时只有一个核 ⇒ 即全量）
            sq = sum(x['nq'] for x in per)
            sbat = sum(x['bat'] for x in per)
            ssca = sum(x['sca'] for x in per)
            sskip = sum(x['skip'] for x in per)
            stail = sum(x['tail'] for x in per)
            nbat = sum(1 for x in per if x['bat'] > 0)
            ntail = sum(1 for x in per if x['nq'] % 8 != 0)
            ncores = len(per)
            acc = sbat + ssca + sskip
            # `RadiusCellExact` 是**每个 packet 冲刷调一次**，所以一条查询会被访问多次
            #   ⇒ Σ(bat+sca+skip) = 访问次数 ≥ m，不能拿来判 ==m。判据只认 Σnq==m（AGENTS ⑳ 的硬要求）。
            tag = 'OK ' if sq == m else '!! '
            if tag != 'OK ':
                bad += 1
            print('  %s%-22s bn=%-2d cores=%-2d nq=%-6d Σnq=%-6d(m=%d) bat=%-6d sca=%-6d '
                  'skip=%-4d 关组=%-4d grp=%-5d 访问=%-6d 批量覆盖=%.1f%% 核内有批量=%-3d'
                  % (tag, name, bn, ncores, sq // max(ncores, 1), sq, m, sbat, ssca,
                     sskip, stail, tot.get('grp', 0), acc, 100.0 * sbat / m, nbat))
            if bn == 40 and (name == 'cells-c4like-dense64' or name == 'qt8-dense-half1-k64'):
                for x in per:
                    print('      bid=%-2d nq=%-4d nq%%8=%-3d bat=%-4d sca=%-4d skip=%-3d tail=%d'
                          % (x['bid'], x['nq'], x['nq'] % 8, x['bat'], x['sca'],
                             x['skip'], x['tail']))
    print()
    print('RESULT: %s   (%d 处异常 / %d 个用例 × 2 档 bn)'
          % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
