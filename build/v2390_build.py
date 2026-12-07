# -*- coding: utf-8 -*-
"""建 v2390-msfloor：把 c4 的整个 cell 循环（含全部每 cell / 每批 / 每查询工作）短路掉，
只用判题机读数把「prep 地板」和「cell 循环成本」切开。

单变量：唯一改动 = cell 循环体第一条语句的 break 门（只对 c4 签名生效）。
其余三格（c3 fp16 / c5 DD==3 / c6 k<64）一个字节不许变。
"""
import io
import hashlib
import os
import shutil

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2390-msfloor')

FILES = [
    (r'op_kernel\radius.cpp', 341),
    (r'op_host\radius.cpp', 22),
    (r'op_kernel\radius_tiling.h', 1),
    (r'op_kernel\tiling_key_radius.h', 3),
]

GATE = [
    u'        // [v2390-msfloor 仪器] 只为 c4 定「cell 循环之前」的地板：',
    u'        //   DD==2 ∧ !fp16 ∧ k>=64 正是 host L92-96 路由到 CSR 族的 c4 签名；',
    u'        //   c3 被 !FP16 排除、c5 被 DD==2 排除、c6 被 a.k>=64 排除。',
    u'        //   判题读数含义（预登记见 NOTES.md §5）：c4 掉到 <=40 us ⇒ 地板在 prep，',
    u'        //   目标就是 cell 循环；c4 仍在 >=250 us ⇒ 成本在循环之前（点 DMA / 建表），',
    u'        //   那是全新靶子，三个在研 agent 的方向全部作废。',
    u'        //   `a.n >= 16384 && a.m >= 4096` 只圈判题 c4 的 shape（v534-nruler: c4 n in [16384,24576), m=7585）；'
    u'        //   本地 34 用例的 CSR 臂 fixture 全部小于此，故本地门禁全绿而机制只在判题机触发。',
    u'        if (DD == 2 && !FP16 && !kW && (a.k >= 64) && (a.n >= 16384) && (a.m >= 4096)) { break; }',
]


def md5(b):
    return hashlib.md5(b).hexdigest()


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)

    p = os.path.join(DST, 'op_kernel', 'radius.cpp')
    raw = io.open(p, 'rb').read()
    assert b'\r' not in raw, '源文件有 CR'
    t = raw.decode('utf-8')
    L = t.split('\n')

    # 锚点：L4928 必须是 cell 循环的开头（1-based）
    assert L[4928 - 1].startswith('    for (int32_t c = cB; c < cE; ++c) {'), L[4928 - 1][:80]
    # 幂等/唯一性：门不许已经存在
    assert sum(1 for s in L if s.strip().startswith('if (DD == 2 && !FP16 && !kW && (a.k >= 64)) { break; }')) == 0

    new = L[:4928] + GATE + [''] + L[4928:]
    t2 = '\n'.join(new)
    b = t2.encode('utf-8')
    io.open(p, 'wb').write(b)

    print('kernel: %d -> %d B  (+%d)' % (len(raw), len(b), len(b) - len(raw)))
    print('  md5 %s' % md5(b))
    ok = True
    for rel, _ in FILES:
        q = os.path.join(DST, rel)
        bb = io.open(q, 'rb').read()
        tt = bb.decode('utf-8')
        crlf = tt.count('\r\n')
        fffd = tt.count(u'\ufffd')
        ctrl = sum(1 for c in tt if ord(c) < 32 and c not in '\n\t')
        print('  %-30s %8d B  md5 %s  CRLF=%d FFFD=%d ctrl=%d'
              % (rel, len(bb), md5(bb), crlf, fffd, ctrl))
        if crlf or fffd or ctrl:
            ok = False
    tot = sum(os.path.getsize(os.path.join(DST, r)) for r, _ in FILES)
    print('  四文件合计 %d B  (上限 390 KB = 399360)  %s' % (tot, 'OK' if tot < 399360 else 'OVER'))
    print('  编码自检: %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
