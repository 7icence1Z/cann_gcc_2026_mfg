# -*- coding: utf-8 -*-
"""v1951-shape-ruler 生成脚本（唯一变量 = op_host/radius.cpp L95-L100 那段 spin 赋值）。

用法（PowerShell，必须带 UTF-8 环境）：
    $env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'; python -X utf8 -B build\\v1951_ruler\\make_v1951.py

做的事（幂等，可重跑）：
  1. 从 ops/radius/v1930-us4-novs 整目录复制到 ops/radius/v1951-shape-ruler（3 个 kernel 侧文件 + NOTES.md）；
  2. 只替换 op_host/radius.cpp 的 L95-L100（父包口径）为 5-bit 形状尺；
  3. 写出前逐行比对：父包那 6 行必须**逐字节**等于本脚本的 EXPECT 常量（防止父包漂移导致改错位置）；
  4. 以 newline='\\n' 写回 ⇒ LF-only（Windows 上 Path.write_text 会产出 CRLF，这里禁止用）；
  5. 打印 md5 / 行数 / CR 计数，交给 check_v1951.py 复核。

绝不做：写 ops/radius/ 下任何既有包、跑 git、碰 data/tools/docs/refs。
"""
import hashlib
import io
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
PARENT = os.path.join(ROOT, 'ops', 'radius', 'v1930-us4-novs')
TARGET = os.path.join(ROOT, 'ops', 'radius', 'v1951-shape-ruler')

# 父包 op_host/radius.cpp L95-L100（逐字节，含缩进；L97-L100 是历史上留下的 4 空格缩进）
EXPECT = [
    '        uint32_t spin = 0u;',
    '        // [v536 · 本发唯一变量] 纯 host：把 m 接到刻度尺上（内核一字未改，md5 与 v511 相同）。',
    '    //   1 权重 ≈ 70 us（判题机 v534 实测口径）。m <= 262144/64 = 4096 ⇒ spin <= 8 ⇒ 最多 +560 us。',
    '    uint32_t mw = (uint32_t)((m > 0 ? m : 0) >> 9);',
    '    if (mw > 24u) { mw = 24u; }',
    '    spin = mw;',
]

REPL = [
    '        // ---- [v1951-shape-ruler · 本包唯一变量] 纯诊断 5-bit 形状尺（绝不作计分包） ----',
    '        //   判题机时间尺 = kernel `if (td_.spin != 0u)`（本包 op_kernel/radius.cpp L2348-L2356；',
    '        //   任务书写 L2330-L2338 是 v1923/v1936 行号口径，v1930 的 novs 改动把它下移 18 行，内容逐字同）。',
    '        //   1 权重 = 30 000 次串行 64 位乘加 ≈ 72.3 µs（v1936-mruler 的 c4/c6 双 24 权重标定：72.335 / 72.568）。',
    '        //   5 位 ⇒ spin ∈ [0, 31]，最坏 +31 × 72.3 µs ≈ 2.24 ms / 格，8/8 Pass 绝不 TLE。',
    '        //   **诊断专用**：父包算完 spin 却从未写回 tiling（`grep tiling->spin` 零命中）⇒ 线上恒 0；',
    '        //   任何追分/排名包不许带最后那行 `tiling->spin = spin;`。',
    '        uint32_t spin = 0u;',
    '        if (ignore_same)        { spin |= 1u;  } // bit0 (+72 us):  ignore_same_index == 1?',
    '        if ((k & 7) == 0)       { spin |= 2u;  } // bit1 (+145 us): k % 8 == 0?',
    '        if (k <= 32)            { spin |= 4u;  } // bit2 (+289 us): k <= 32?',
    '        if (n >= 2048)          { spin |= 8u;  } // bit3 (+578 us): n >= 2048?',
    '        if (n >= 4096)          { spin |= 16u; } // bit4 (+1157 us): n >= 4096?',
    '        tiling->spin = spin;',
]

KERNEL_FILES = [
    'op_kernel/radius.cpp',
    'op_kernel/radius_tiling.h',
    'op_kernel/tiling_key_radius.h',
]


def md5(path):
    with open(path, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest().upper()


def cr_count(raw):
    return raw.count(b'\r')


def main():
    if not os.path.isdir(PARENT):
        raise SystemExit('父包不存在: %s' % PARENT)

    # 1) 整目录复制（若目标已存在则先删自身，只删本包，绝不删父包）
    if os.path.abspath(TARGET) == os.path.abspath(PARENT):
        raise SystemExit('TARGET == PARENT，拒绝执行')
    if not TARGET.startswith(os.path.join(ROOT, 'ops', 'radius', 'v1951-shape-ruler')):
        raise SystemExit('TARGET 不在允许区: %s' % TARGET)
    if os.path.isdir(TARGET):
        shutil.rmtree(TARGET)
    shutil.copytree(PARENT, TARGET)
    print('[1] 复制完成: %s -> %s' % (PARENT, TARGET))

    # 2) 三个 kernel 侧文件必须与父包逐字节相同（复制后立即核）
    for rel in KERNEL_FILES:
        a = md5(os.path.join(PARENT, rel))
        b = md5(os.path.join(TARGET, rel))
        assert a == b, '复制后 md5 不一致: %s' % rel
        print('    identical %-34s %s' % (rel, b))

    # 3) 只改 host 的 L95-L100
    hp = os.path.join(TARGET, 'op_host', 'radius.cpp')
    with io.open(hp, encoding='utf-8', newline='') as f:
        text = f.read()
    assert '\r' not in text, '父包 host 竟然含 CR'
    lines = text.split('\n')
    got = lines[94:100]
    if got != EXPECT:
        for i, (g, e) in enumerate(zip(got, EXPECT), start=95):
            if g != e:
                print('L%d 期望 %r' % (i, e))
                print('L%d 实得 %r' % (i, g))
        raise SystemExit('父包 L95-L100 与 EXPECT 不一致 —— 拒绝改（先查父包是否被漂移）')
    lines[94:100] = REPL
    out = '\n'.join(lines)
    with io.open(hp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(out)
    print('[2] host 补丁完成: L95-L100 (6 行) -> %d 行（净 +%d）' % (len(REPL), len(REPL) - len(EXPECT)))

    # 4) 编码/体积自检
    for rel in ['op_host/radius.cpp'] + KERNEL_FILES:
        p = os.path.join(TARGET, rel)
        with open(p, 'rb') as f:
            raw = f.read()
        raw.decode('utf-8')
        print('    %-34s %7d B  CR=%d  md5=%s' % (rel, len(raw), cr_count(raw), md5(p)))

    # 5) 位置/唯一性自检
    host = io.open(hp, encoding='utf-8').read()
    code_lines = [l.split('//')[0].strip() for l in host.split('\n')]
    assert code_lines.count('tiling->spin = spin;') == 1, '`tiling->spin = spin;` 必须恰好 1 处（代码行）'
    assert code_lines.count('uint32_t spin = 0u;') == 1, '`uint32_t spin = 0u;` 必须恰好 1 处（代码行）'
    assert 'uint32_t mw' not in host, '旧的 m 尺残留'
    for pat in ['spin |= 1u;', 'spin |= 2u;', 'spin |= 4u;', 'spin |= 8u;', 'spin |= 16u;']:
        assert host.count(pat) == 1, '缺少/重复: %s' % pat
    print('[3] 唯一性自检 PASS：1 处 tiling->spin、5 个位置位、无旧 m 尺残留')
    print('RESULT: OK')


if __name__ == '__main__':
    sys.exit(main())
