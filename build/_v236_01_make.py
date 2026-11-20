# -*- coding: utf-8 -*-
"""[v236] 生成 ops/radius/v236-dgeneric/（底座 = ops/radius/v218-wrapscan，唯一语义改动 = 通用 D 路径 + 三态分派）。

输出：8 个上传文件（7 个与 v218 逐字节相同，只有 op_kernel/radius.cpp 改）+ 统一 diff + 日志。
纪律：
  * LF-only（newline='\n' / 二进制写）；改完数 b'\\r\\n' 必须 0；
  * op_host/CMakeLists.txt 的 24 处 CRLF **原样二进制复制**（v218 原样）；
  * 不改 tools/、data/、docs/，不碰其它包。
"""
import hashlib
import io
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan')
DST = os.path.join(ROOT, 'ops', 'radius', 'v236-dgeneric')
LOG = os.path.join(ROOT, 'build', '_v236_build.log')
DIFF = os.path.join(ROOT, 'build', '_v236_01_kernel.diff')

FILES = [
    'CMakeLists.txt',
    'README.md',
    os.path.join('op_host', 'CMakeLists.txt'),
    os.path.join('op_host', 'radius.cpp'),
    os.path.join('op_kernel', 'CMakeLists.txt'),
    os.path.join('op_kernel', 'radius_tiling.h'),
    os.path.join('op_kernel', 'tiling_key_radius.h'),
]

OUT = []


def say(s=''):
    print(s)
    OUT.append(s)


# ---------------------------------------------------------------- 新代码块
NEW_FUNC = '''// ======== [v236] 通用 D 路径（运行期 D；只在 D 不属于 {2, 3} 时进入） ========
//
// 底座 v218 的维度分派只有两态（`radius.cpp:314-320`）：`D == 3` 走 `<3>`，**其余全部**走 `<2>`。
// 于是 `D == 1` 或 `D >= 4` 的输入会被当成 2 维来算（只累加前两维、地址步长按 2 算）
// ⇒ 距离错、命中集错；`D == 1` 时还会读到 x 行尾之后（越界读）。
// 这里补一条**通用标量路径**：D 用运行期值（不做模板特化、不开变长数组），逐点读 GM、
// 逐维累加 `(x[j*D+t] - y[i*D+t])^2`（float32 累加）。除"距离怎么算"外，其余逻辑与 2D/3D 路径逐条等价：
//   环绕扫描两段、`cnt < k` 早退、`row0 = i`、`row1` = 全局 j、`d2 <= r*r`、未命中 (-1,-1)、
//   剔除式 `(j - xb) == (i - yb)` 受 ignSame 门控、`b` 的二分 + 单调前进、`xb/xe` 的 `if (b < a.bx)` 分支。
// 注意：`D == 2` / `D == 3` **不**走这里（分派见 Process），所以这两个维度上的输出与 v218 逐字节相同。

// 运行期 D 的平方距离：x 的第 j 行 vs 查询 i 的 y 行（yrow 指向 y[i*D]）。FP16 先无损转 fp32。
template <bool FP16>
__aicore__ inline float RadiusDist2Generic(__gm__ uint8_t *xbase, int64_t j,
                                           __gm__ uint8_t *yrow, int64_t d) {
    float d2 = 0.0f;
    if (FP16) {
        __gm__ uint16_t *p = reinterpret_cast<__gm__ uint16_t *>(xbase) + j * d;
        __gm__ uint16_t *q = reinterpret_cast<__gm__ uint16_t *>(yrow);
        for (int64_t t = 0; t < d; ++t) {
            const float a = RadiusHalf2Float(p[t]) - RadiusHalf2Float(q[t]);
            d2 = d2 + a * a;
        }
    } else {
        __gm__ float *p = reinterpret_cast<__gm__ float *>(xbase) + j * d;
        __gm__ float *q = reinterpret_cast<__gm__ float *>(yrow);
        for (int64_t t = 0; t < d; ++t) {
            const float a = p[t] - q[t];
            d2 = d2 + a * a;
        }
    }
    return d2;
}

// 一条查询的通用扫描：与 RadiusScanQuery 的环绕两段逐条等价，只是不做 4 点展开、距离按运行期 D 算。
//   pass 0 = [xb, xe)，pass 1 = [0, xb)，两段共用一个 cnt 与同一个上限 k；
//   满 k 立即停，剩余槽位补 (-1,-1)。
template <bool FP16>
__aicore__ inline void RadiusScanQueryGeneric(int64_t i, int64_t xb, int64_t xe, int64_t yb,
                                              __gm__ uint8_t *xbase, __gm__ uint8_t *yrow, int64_t d,
                                              float r2, int64_t k, bool ignSame,
                                              __gm__ int64_t *o0, __gm__ int64_t *o1) {
    const int64_t slot = i * k;
    int64_t cnt = 0;
    // C3: r <= 0 ⇒ 无命中（与 2D/3D 路径同一判据）
    if (r2 > 0.0f) {
        for (int64_t pass = 0; pass < 2 && cnt < k; ++pass) {
            const int64_t jend = (pass == 0) ? xe : xb;
            const int64_t jbeg = (pass == 0) ? xb : 0;
            for (int64_t j = jbeg; j < jend; ++j) {
                const float d2 = RadiusDist2Generic<FP16>(xbase, j, yrow, d);
                if (d2 <= r2) {
                    if (!(ignSame && (j - xb) == (i - yb))) {
                        o0[slot + cnt] = i;
                        o1[slot + cnt] = j;
                        ++cnt;
                        if (cnt == k) { break; }
                    }
                }
            }
        }
    }
    // C6: 未命中槽位必须是 (-1, -1)
    for (int64_t c = cnt; c < k; ++c) {
        o0[slot + c] = -1;
        o1[slot + c] = -1;
    }
}

// 一个核负责的查询区间 [q0, q1)：批号二分起头 + 单调前进，xb/xe/yb 的计算与 RadiusRunRange 逐条相同。
template <bool FP16>
__aicore__ inline void RadiusRunRangeGeneric(const RadiusCoreArgs &a, int64_t d) {
    int64_t b = 0;
    if (a.by > 0) {
        int64_t lo = 0;
        int64_t hi = a.by - 1;
        while (lo < hi) {
            const int64_t mid = (lo + hi + 1) >> 1;
            if (a.py[mid] <= a.q0) {
                lo = mid;
            } else {
                hi = mid - 1;
            }
        }
        b = lo;
    }
    const int64_t elem = FP16 ? 2 : 4;   // 每个坐标占的字节数（fp16 / fp32）
    for (int64_t i = a.q0; i < a.q1; ++i) {
        while ((b + 1) < a.by && a.py[b + 1] <= i) {
            ++b;
        }
        const int64_t yb = a.seg ? a.py[b] : 0;
        int64_t xb = 0;
        int64_t xe = a.n;
        if (a.seg) {
            if (b < a.bx) {
                xb = a.px[b];
                xe = a.n;
            } else {
                xb = 0;
                xe = 0;
            }
        }
        // 查询行 y[i, :] 的起始地址；直接用运行期 D 步进读 GM（不开数组）
        __gm__ uint8_t *yrow = a.y + i * d * elem;
        RadiusScanQueryGeneric<FP16>(i, xb, xe, yb, a.x, yrow, d, a.r2, a.k, a.ignSame, a.o0, a.o1);
    }
}
// ======== [v236] 通用 D 路径结束 ========

'''

A_OLD = '''// 一条查询的完整扫描：从 xb 起**环绕**扫一圈（先 [xb, xe)，再 [0, xb)），收满 k 就停，
// 剩下的槽位填 (-1,-1)。
'''
A_NEW = NEW_FUNC + A_OLD

B_OLD = '''    const bool fp16 = (td_.isFp16 != 0u);
    const bool d3 = (td_.d == 3u);
    if (fp16) {
        if (d3) { RadiusRunRange<3, true>(args_); } else { RadiusRunRange<2, true>(args_); }
    } else {
        if (d3) { RadiusRunRange<3, false>(args_); } else { RadiusRunRange<2, false>(args_); }
    }
'''

B_NEW = '''    const bool fp16 = (td_.isFp16 != 0u);
    const bool twoD = (td_.d == 2u);
    const bool threeD = (td_.d == 3u);
    // [v236] 三态分派（底座只有两态：`d3 ? <3> : <2>`）：
    //   D == 2 / D == 3 → 与 v218 **同一个**模板实例（<2> / <3>），逐字节不动；
    //   其余 D（D == 1 或 D >= 4）→ 通用标量路径（运行期 D），修掉"按 2 维算"的错误。
    if (fp16) {
        if (twoD) { RadiusRunRange<2, true>(args_); }
        else if (threeD) { RadiusRunRange<3, true>(args_); }
        else { RadiusRunRangeGeneric<true>(args_, static_cast<int64_t>(td_.d)); }
    } else {
        if (twoD) { RadiusRunRange<2, false>(args_); }
        else if (threeD) { RadiusRunRange<3, false>(args_); }
        else { RadiusRunRangeGeneric<false>(args_, static_cast<int64_t>(td_.d)); }
    }
'''


def main():
    os.makedirs(DST, exist_ok=True)
    say('=' * 96)
    say('[v236] 生成 ops/radius/v236-dgeneric（底座 v218-wrapscan）')
    say('=' * 96)

    tbl = []
    for rel in FILES:
        s = os.path.join(SRC, rel)
        d = os.path.join(DST, rel)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        with open(s, 'rb') as fh:
            b = fh.read()
        with open(d, 'wb') as fh:
            fh.write(b)
        tbl.append((rel, len(b), hashlib.md5(b).hexdigest().upper(), b.count(b'\r\n'), '同'))

    # ---- 改 kernel
    ksrc = os.path.join(SRC, 'op_kernel', 'radius.cpp')
    kdst = os.path.join(DST, 'op_kernel', 'radius.cpp')
    with open(ksrc, 'rb') as fh:
        raw = fh.read()
    text = raw.decode('utf-8')
    assert '\r' not in text, 'v218 kernel 里有 CR'
    assert text.count(A_OLD) == 1, 'A 锚点 %d' % text.count(A_OLD)
    assert text.count(B_OLD) == 1, 'B 锚点 %d' % text.count(B_OLD)
    text = text.replace(B_OLD, B_NEW)
    text = text.replace(A_OLD, A_NEW)
    out = text.encode('utf-8')
    with open(kdst, 'wb') as fh:
        fh.write(out)
    assert b'\r' not in out, 'CRLF!'
    assert b'\r\n' not in out, 'CRLF!'
    tbl.append((os.path.join('op_kernel', 'radius.cpp'), len(out),
                hashlib.md5(out).hexdigest().upper(), out.count(b'\r\n'), '改'))

    say('%-34s %9s  %-34s %6s %s' % ('文件', '字节', 'md5', 'CRLF', '对 v218'))
    for rel, size, md5, crlf, tag in tbl:
        say('%-34s %9d  %s %6d %s' % (rel.replace(os.sep, '/'), size, md5, crlf, tag))
    say('')
    total8 = sum(t[1] for t in tbl)
    src4 = sum(t[1] for t in tbl if t[0] in (
        os.path.join('op_host', 'radius.cpp'), os.path.join('op_kernel', 'radius.cpp'),
        os.path.join('op_kernel', 'radius_tiling.h'), os.path.join('op_kernel', 'tiling_key_radius.h')))
    say('8 个上传文件合计 %d B（不含 NOTES.md）；其中 4 个编译源码 = %d B' % (total8, src4))
    say('8 个文件的 CRLF 合计 = %d（op_host/CMakeLists.txt 的 24 处为 v218 原样保留）'
        % sum(t[3] for t in tbl))

    # ---- 统一 diff（相对 v218）
    for a, b in ((os.path.join(SRC, 'op_kernel', 'radius.cpp'), kdst),):
        p = subprocess.run(['git', 'diff', '--no-index', '--unified=3', '--', a, b],
                           cwd=ROOT, capture_output=True)
        dtxt = (p.stdout or b'').decode('utf-8', 'replace')
    with io.open(DIFF, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(dtxt)
    plus = sum(1 for ln in dtxt.splitlines() if ln.startswith('+') and not ln.startswith('+++'))
    minus = sum(1 for ln in dtxt.splitlines() if ln.startswith('-') and not ln.startswith('---'))
    say('')
    say('diff: +%d / -%d（原文 build/_v236_01_kernel.diff）' % (plus, minus))
    lines = out.decode('utf-8').split('\n')
    say('新 kernel：%d B，%d 行（内容行 %d）' % (len(out), len(lines) - 1, len(lines) - 1))
    say('')
    say('说明：除 op_kernel/radius.cpp 外，其余 7 个文件与 v218 逐字节相同。')
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(OUT) + '\n')
    assert b'\r' not in open(LOG, 'rb').read()
    print('\n[log] build/_v236_build.log')
    return 0


if __name__ == '__main__':
    sys.exit(main())
