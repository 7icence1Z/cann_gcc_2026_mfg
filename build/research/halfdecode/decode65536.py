# -*- coding: utf-8 -*-
"""[v327-halfdecode] fp16 -> fp32 解码：65536 全量逐位对拍。

三个实现同文件编译：
  OLD  = v325-multiplex 里那段（次正规用 while 循环逐位左移归一）
  NEW  = v327 采用的无分支版（次正规 = static_cast<float>(m) * 2^-24，再把符号位 OR 回去）
  ALT  = 备选无分支版（次正规 = 幅值 × (±1.0f)，靠 IEEE 的 sign(0*±1) 保留 ±0）

对比口径（三组，全部要求 0 失败）：
  A) NEW vs numpy float16->float32：65536 个输入的 uint32 位模式逐个相等
  B) OLD vs numpy：同样的全量相等（证明 v325 基线本来就是逐位对）
  C) NEW vs OLD：逐位相等（证明本次替换是严格 no-op）
另打印特殊值表（±0/最小次正规/最大次正规/最小正规/0x7BFF/0x7C00/0x7E00）
并检查 NaN payload 是否也被保留（numpy 对 half NaN 保留 payload ⇒ 我们也必须）。

脚本自己写 .cpp / .log，全部 newline='\n'。
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CPP = os.path.join(HERE, 'decode65536.cpp')
EXE = os.path.join(HERE, 'decode65536.exe')
LOG = os.path.join(HERE, 'decode65536.log')

CPP_SRC = r'''// 自动生成：build/research/halfdecode/decode65536.py
#include <cstdint>
#include <cstdio>
#include <cstring>

static inline float RadiusBitsToFloat(uint32_t u) {
    union { uint32_t u; float f; } cv;
    cv.u = u;
    return cv.f;
}

// ---- OLD：v325-multiplex 原样（含 while 循环） ----
static float HalfOld(uint16_t h) {
    uint32_t s = (static_cast<uint32_t>(h) & 0x8000u) << 16;
    uint32_t e = (static_cast<uint32_t>(h) >> 10) & 0x1Fu;
    uint32_t m = static_cast<uint32_t>(h) & 0x3FFu;
    if (e == 0u) {
        if (m == 0u) {
            return RadiusBitsToFloat(s);
        }
        uint32_t shift = 0u;
        while ((m & 0x400u) == 0u) {
            m <<= 1;
            ++shift;
        }
        m &= 0x3FFu;
        return RadiusBitsToFloat(s | ((113u - shift) << 23) | (m << 13));
    }
    if (e == 31u) {
        return RadiusBitsToFloat(s | 0x7F800000u | (m << 13));
    }
    return RadiusBitsToFloat(s | ((e + 112u) << 23) | (m << 13));
}

// ---- NEW：v327 采用版（次正规走 int->float * 2^-24，符号按位 OR 回去） ----
static float HalfNew(uint16_t h) {
    const uint32_t u = static_cast<uint32_t>(h);
    const uint32_t s = (u & 0x8000u) << 16;
    const uint32_t e = (u >> 10) & 0x1Fu;
    const uint32_t m = u & 0x3FFu;
    if (e == 0u) {
        union { float f; uint32_t u; } cv;
        cv.f = static_cast<float>(m) * 5.9604644775390625e-08f;   // m * 2^-24
        cv.u |= s;                                                 // 挂回符号位（m=0 ⇒ ±0）
        return cv.f;
    }
    if (e == 31u) {
        return RadiusBitsToFloat(s | 0x7F800000u | (m << 13));
    }
    return RadiusBitsToFloat(s | ((e + 112u) << 23) | (m << 13));
}

// ---- ALT：备选无分支版（幅值乘 ±1.0f） ----
static float HalfAlt(uint16_t h) {
    const uint32_t u = static_cast<uint32_t>(h);
    const uint32_t s = (u & 0x8000u) << 16;
    const uint32_t e = (u >> 10) & 0x1Fu;
    const uint32_t m = u & 0x3FFu;
    if (e == 0u) {
        const float mag = static_cast<float>(m) * 5.9604644775390625e-08f;  // m * 2^-24
        return mag * RadiusBitsToFloat(s | 0x3F800000u);                    // * (s ? -1 : +1)
    }
    if (e == 31u) {
        return RadiusBitsToFloat(s | 0x7F800000u | (m << 13));
    }
    return RadiusBitsToFloat(s | ((e + 112u) << 23) | (m << 13));
}

static uint32_t Bits(float f) {
    uint32_t u;
    memcpy(&u, &f, 4);
    return u;
}

int main() {
    for (uint32_t h = 0; h < 65536u; ++h) {
        printf("%04x %08x %08x %08x\n", h, Bits(HalfOld((uint16_t)h)),
               Bits(HalfNew((uint16_t)h)), Bits(HalfAlt((uint16_t)h)));
    }
    return 0;
}
'''

SPECIAL = [0x0000, 0x0001, 0x0002, 0x03FF, 0x0400, 0x7BFF, 0x7C00, 0x7C01,
           0x7E00, 0x7FFF, 0x8000, 0x8001, 0x83FF, 0xFBFF, 0xFC00, 0xFE00, 0xFFFF]


def main():
    with open(CPP, 'w', encoding='utf-8', newline='\n') as f:
        f.write(CPP_SRC)
    p = subprocess.run(['g++', '-O2', '-std=c++17', '-w', '-o', EXE, CPP],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        print('编译失败:\n' + (p.stderr or '')[:4000])
        return 2
    r = subprocess.run([EXE], capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode != 0:
        print('运行失败 rc=%d\n%s' % (r.returncode, (r.stderr or '')[-2000:]))
        return 2

    import numpy as np
    bits = np.arange(65536, dtype=np.uint16)
    want = bits.view(np.float16).astype(np.float32).view(np.uint32)

    old = [0] * 65536
    new = [0] * 65536
    alt = [0] * 65536
    for line in r.stdout.splitlines():
        t = line.split()
        h = int(t[0], 16)
        old[h] = int(t[1], 16)
        new[h] = int(t[2], 16)
        alt[h] = int(t[3], 16)

    def cmp(name, got):
        bad = [h for h in range(65536) if got[h] != int(want[h])]
        return name, len(bad), bad[:8]

    checks = [cmp('NEW_vs_numpy', new), cmp('OLD_vs_numpy', old), cmp('ALT_vs_numpy', alt)]
    new_vs_old = [h for h in range(65536) if new[h] != old[h]]
    new_vs_alt = [h for h in range(65536) if new[h] != alt[h]]

    lines = []
    lines.append('[v327-halfdecode] fp16->fp32 解码 65536 全量逐位对拍')
    lines.append('g++ %s' % subprocess.run(['g++', '--version'], capture_output=True, text=True).stdout.splitlines()[0])
    lines.append('')
    for name, nbad, sample in checks:
        lines.append('%-16s 65536 组，失败 %d%s' % (name, nbad,
                     '' if not sample else '  样例 h=' + ','.join('0x%04x' % x for x in sample)))
    lines.append('%-16s 65536 组，失败 %d%s' % ('NEW_vs_OLD', len(new_vs_old),
                 '' if not new_vs_old else '  样例 h=' + ','.join('0x%04x' % x for x in new_vs_old[:8])))
    lines.append('%-16s 65536 组，失败 %d%s' % ('NEW_vs_ALT', len(new_vs_alt),
                 '' if not new_vs_alt else '  样例 h=' + ','.join('0x%04x' % x for x in new_vs_alt[:8])))
    lines.append('')
    lines.append('特殊值表（hex: OLD / NEW / ALT / numpy）:')
    for h in SPECIAL:
        lines.append('  %04x: %08x / %08x / %08x / %08x' % (h, old[h], new[h], alt[h], int(want[h])))
    lines.append('')
    # NaN payload 专项：所有 e==31 且 m!=0 的输入，payload 必须 = m<<13
    nan_bad = [h for h in range(65536)
               if ((h >> 10) & 0x1F) == 31 and (h & 0x3FF) != 0
               and new[h] != ((((h & 0x8000) << 16) | 0x7F800000 | ((h & 0x3FF) << 13)) & 0xFFFFFFFF)]
    lines.append('NaN payload（e==31 ∧ m!=0）: %d 组，失败 %d' % (1024 * 2, len(nan_bad)))
    # ±0 专项
    zero_bad = [h for h in (0x0000, 0x8000) if new[h] != int(want[h])]
    lines.append('±0（0x0000/0x8000）: 2 组，失败 %d' % len(zero_bad))
    # 次正规专项（e==0 ∧ m!=0，共 2046 组）
    sub_bad = [h for h in range(65536)
               if (h >> 10) & 0x1F == 0 and (h & 0x3FF) != 0 and new[h] != int(want[h])]
    lines.append('次正规（e==0 ∧ m!=0）: %d 组，失败 %d' % (1023 * 2, len(sub_bad)))

    txt = '\n'.join(lines) + '\n'
    with open(LOG, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    print(txt, end='')
    ok = all(n == 0 for _, n, _ in checks) and not new_vs_old and not nan_bad and not sub_bad and not zero_bad
    print('\nRESULT:', 'PASS 65536 组逐位全等' if ok else 'FAIL')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
