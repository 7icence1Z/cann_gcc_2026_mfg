# -*- coding: utf-8 -*-
"""建 `ops/radius/v380-tabmerge/`：基线 v373-ntab，唯一变量 = 两表建表循环合一 + 拆中间 PIPE_ALL。

幂等：每次都从 v373-ntab 重新拷，再打补丁；重复跑结果逐字节相同。
"""
import hashlib
import io
import os
import re
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v373-ntab')
DST = os.path.join(ROOT, 'ops', 'radius', 'v380-tabmerge')

OLD = '''#if !NRC_GM_PLANE
    // 字节偏移表（只给 Gather 用；**保持 uint32**，这是第 140/144 炮真机证过的形态，不并为 int32）
    for (uint32_t e = 0; e < ntab; ++e) {
        ix.SetValue(e, e * (uint32_t)(DD * 4));
    }
#endif
    PipeBarrier<PIPE_ALL>();
    // [v358] 恒等表 ixs[e] = e（GatherMask 的 src）。标量建表 = v327 的真机形态；
    //   一次性、每核 2048 次 SetValue，相对稠密扫的 M·n 成本可忽略。
    for (uint32_t e = 0; e < ntab; ++e) { ixs.SetValue(e, (int32_t)e); }
'''

NEW = '''    // [v358] 恒等表 ixs[e] = e（GatherMask 的 src）。标量建表 = v327 的真机形态；
    //   一次性、每核 2048 次 SetValue，相对稠密扫的 M·n 成本可忽略。
    // 字节偏移表 ix[e] = e*(DD*4)（只给 Gather 用；**保持 uint32**，这是第 140/144 炮真机证过的形态，不并为 int32）
    // ===== [v380] 本炮唯一变量：两表合一 = 2xntab 次循环控制 => ntab 次；拆掉中间那道 PIPE_ALL =====
    //   两槽相邻不重叠（ixs @ oIX、ix @ oIXB = oIX + NB*4，8192 是 64 的倍数；各 NB 个元素）
    //   => 两次标量写之间无 RAW/WAR，原屏障无 hazard 可护；读者前的屏障仍在（见 NOTES §3）。
    for (uint32_t e = 0; e < ntab; ++e) {
#if !NRC_GM_PLANE
        ix.SetValue(e, e * (uint32_t)(DD * 4));
#endif
        ixs.SetValue(e, (int32_t)e);
    }
'''


def md5(b):
    return hashlib.md5(b).hexdigest().upper()


def main():
    if os.path.isdir(DST):
        # 幂等重建：只覆盖基线带的 8 个文件，**保留**本包自己的 NOTES.md / README.md
        for dp, dn, fn in os.walk(SRC):
            for f in fn:
                s = os.path.join(dp, f)
                rel = os.path.relpath(s, SRC)
                if rel in ('README.md', 'NOTES.md'):
                    continue
                d = os.path.join(DST, rel)
                os.makedirs(os.path.dirname(d), exist_ok=True)
                shutil.copyfile(s, d)
    else:
        shutil.copytree(SRC, DST)

    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    raw = io.open(kp, 'rb').read()
    txt = raw.decode('utf-8')
    assert '\r\n' not in txt, 'CRLF in source'
    n = txt.count(OLD)
    assert n == 1, 'OLD block matched %d times (want 1)' % n
    txt = txt.replace(OLD, NEW)
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(txt)

    out = io.open(kp, 'rb').read()
    ks = os.path.join(SRC, 'op_kernel', 'radius.cpp')
    print('kernel: v373 %d B md5 %s' % (os.path.getsize(ks), md5(io.open(ks, 'rb').read())))
    print('        v380 %d B md5 %s' % (len(out), md5(out)))
    print('        delta %+d B, lines %d -> %d'
          % (len(out) - os.path.getsize(ks),
             len(io.open(ks, encoding='utf-8').read().split('\n')),
             len(txt.split('\n'))))
    print('CR count = %d ; BOM = %s'
          % (out.count(b'\r'), out[:3] == b'\xef\xbb\xbf'))

    # 另三个上传文件必须逐字节不变
    for rel in ('op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        a = io.open(os.path.join(SRC, rel), 'rb').read()
        b = io.open(os.path.join(DST, rel), 'rb').read()
        print('%-34s %-8s %d B' % (rel, 'SAME' if a == b else '*** DIFF ***', len(b)))

    # 24-hex 计数必须为 0（shots.py 会把它当 sid 抢行）
    tot = 0
    for dp, dn, fn in os.walk(DST):
        for f in fn:
            t = io.open(os.path.join(dp, f), encoding='utf-8', errors='replace').read()
            tot += len(re.findall(r'[0-9a-fA-F]{24}', t))
    print('24-hex count in package = %d' % tot)


main()
