# -*- coding: utf-8 -*-
# =====================================================================
# [v2225_gate] 低 B / 薄路径门禁（v2222_us4_gate 的可参数化升级版）
#
# 相对 v2222_us4_gate 新增三件东西：
#   ① `--pkg=<包名>`：不再写死 v2222。
#   ② `--cases=thin`：追加一批 **真正能进 `RadiusSmallDirect`** 的合成用例。
#      为什么必须有：官方 34 例里只有 `c7-d3k8-f16`（n=1025）落在 n∈[64,2048]，
#      c1/c2/c8 的 n 全是 4097/8192 ⇒ **连 `SMALL_US=true` 也只是把它们打回厚路径**。
#      本表把 n 收到 [448, 2048]，覆盖 m=28/64/75/80 × bn=4/6/8/10/15/19。
#   ③ `--probe=skip`：**入口探针**。在 `RadiusSmallDirect` 开头插 `return true;`
#      ⇒ 凡进过该函数的用例**必红**（输出不写），没进过的**必绿**。
#      这是"零回退"的唯一硬证据：`h0`/`h3` 这类数值变异体在稠密用例上会被
#      "距离/哨兵不敏感"吞掉（v2222 实测 h0 在 SMALL_US=true 下仍存活），不可当探针。
#
# 用法：
#   python -B build/v2225_gate.py --pkg=v2225-us4-lowb                  # 34/34
#   python -B build/v2225_gate.py --pkg=v2225-us4-lowb --cases=thin     # 低 B 合成用例
#   python -B build/v2225_gate.py --pkg=v2225-us4-lowb --cases=thin --probe=skip   # 应全红
#   python -B build/v2225_gate.py --pkg=v2225-us4-lowb --shake=h3
# =====================================================================
import hashlib
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SUITE = os.path.join(ROOT, 'build', 'v2202_suite')

SHAKES = {
    'h3': ('Duplicate(cS[(uint32_t)((q0 + (int64_t)t) * kk8)], -1.0f, kk8i);',
           'Duplicate(cS[(uint32_t)((q0 + (int64_t)t) * kk8)], -2.0f, kk8i);',
           'H3 `!segA` 预填 -1 → -2（空槽哨兵改错）'),
    'h4': ('scXbe = a.px[scB + 1];', 'scXbe = a.px[scB + 1] + 1;',
           'H4 `segA` 的 px 上端点 +1'),
    'h0': ('Adds(d2[t * asw], c0, -yy0[t], al);', 'Adds(d2[t * asw], c0, -yy0[t] - 1.0f, al);',
           'H0 距离算式立刻 -1.0f'),
}
PROBE_ANCHOR = '    if (kk8 == kk) {\n        // [v2225 · H6]'
PROBE_INSERT = '    if (nq >= 0) { return true; }   // [probe] 入口探针：进过本函数 ⇒ 输出不写 ⇒ 必红\n'


def rd(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def wr(p, s):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


def thin_cases():
    """n∈[64,2048] ⇒ 必过 L2311 的 n 闸；k=32(D=3) / k=8(D=2 seg)。"""
    out = []
    for bn in (4, 6, 8, 10, 15, 19):
        out.append(('lb-c1-m75-b%-2d' % bn, 448, 75, 3, 32, 6.0, 'f32', 0, False, 400, 1, 1, (bn,)))
        out.append(('lb-c7-m75-b%-2d' % bn, 448, 75, 3, 32, 6.0, 'f16', 0, False, 400, 1, 1, (bn,)))
    for bn in (4, 6, 8, 10):
        out.append(('lb-c1-m64-b%-2d' % bn, 1024, 64, 3, 32, 6.0, 'f32', 0, False, 400, 1, 1, (bn,)))
        out.append(('lb-c1-m80-b%-2d' % bn, 2048, 80, 3, 32, 6.0, 'f32', 0, False, 400, 1, 1, (bn,)))
        out.append(('lb-c8-m28-b%-2d' % bn, 2048, 28, 2, 8, 6.0, 'f16', 0, False, 400, 1, 2, (bn,)))
        out.append(('lb-c2-m28-b%-2d' % bn, 2048, 28, 2, 8, 6.0, 'f32', 0, False, 400, 2, 2, (bn,)))
    return out


def main(argv):
    pkg, shake, cases, probe = 'v2225-us4-lowb', 'none', 'base', 'none'
    for a in argv[1:]:
        if a.startswith('--pkg='):
            pkg = a.split('=', 1)[1]
        elif a.startswith('--shake='):
            shake = a.split('=', 1)[1]
        elif a.startswith('--cases='):
            cases = a.split('=', 1)[1]
        elif a.startswith('--probe='):
            probe = a.split('=', 1)[1]
        elif a.startswith('--file='):
            cases = 'file:' + a.split('=', 1)[1]

    sys.path.insert(0, SUITE)
    import run_suite as rs                                     # noqa: E402

    nfix = 0
    for i in range(len(rs.DRVFIX)):
        key, val = rs.DRVFIX[i]
        if 'RadiusRunRange<DD, FP16>(' in val:
            nfix += val.count('RadiusRunRange<DD, FP16>(')
            rs.DRVFIX[i] = (key, val.replace('RadiusRunRange<DD, FP16>(',
                                             'RadiusRunRange<DD, FP16, true, false>('))
    if nfix < 2:
        raise SystemExit('[FATAL] 注入段只找到 %d 处调用点，期望 2' % nfix)
    print('[v2225_gate] SMALL_US=true 注入点 %d 处' % nfix)

    if cases == 'thin':
        rs.CASES = thin_cases()
    elif cases.startswith('file:'):
        import json
        with io.open(cases[5:], 'r', encoding='utf-8') as f:
            rows = json.load(f)
        rs.CASES = [(r[0], int(r[1]), int(r[2]), int(r[3]), int(r[4]), float(r[5]), r[6],
                     int(r[7]), bool(r[8]), int(r[9]), int(r[10]), int(r[11]),
                     tuple(int(x) for x in r[12])) for r in rows]
    elif cases == 'both':
        rs.CASES = list(rs.CASES) + thin_cases()
    print('[v2225_gate] 用例数 = %d（cases=%s）' % (len(rs.CASES), cases))

    kp = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    orig = rd(kp)
    src_md5 = hashlib.md5(orig.encode('utf-8')).hexdigest()
    mutated = None
    if probe == 'skip':
        if orig.count(PROBE_ANCHOR) != 1:
            raise SystemExit('[FATAL] 探针锚点命中 %d 次' % orig.count(PROBE_ANCHOR))
        mutated = orig.replace(PROBE_ANCHOR, PROBE_INSERT + PROBE_ANCHOR, 1)
        print('[v2225_gate] 入口探针已插入（预期：进薄路径的用例全红）')
    elif shake != 'none':
        frm, to, desc = SHAKES[shake]
        if orig.count(frm) != 1:
            raise SystemExit('[FATAL] shake %s 锚点命中 %d 次' % (shake, orig.count(frm)))
        mutated = orig.replace(frm, to, 1)
        print('[v2225_gate] 变异体 %s：%s' % (shake, desc))
    try:
        if mutated is not None:
            wr(kp, mutated)
        rc = rs.main(['run_suite.py', pkg, '--keep'])
    finally:
        if mutated is not None:
            wr(kp, orig)
            assert hashlib.md5(rd(kp).encode('utf-8')).hexdigest() == src_md5
    print('[v2225_gate] kernel md5 复原 = %s  rc=%d' % (src_md5, rc))
    return rc


if __name__ == '__main__':
    sys.exit(main(sys.argv))
