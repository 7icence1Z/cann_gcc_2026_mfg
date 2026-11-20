# -*- coding: utf-8 -*-
"""[v233] 生成 ops/radius/v233-lastk/（底座 = ops/radius/v218-wrapscan，单变量 = 保留哪 K 个）。

输出：8 个文件（7 个与 v218 逐字节相同，只有 op_kernel/radius.cpp 改）+ 统一 diff + 日志。
纪律：LF-only（newline='\n' 写二进制）、不设沙箱、不碰其它包。
"""
import hashlib
import io
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan')
DST = os.path.join(ROOT, 'ops', 'radius', 'v233-lastk')
LOG = os.path.join(ROOT, 'build', '_v233_01_make.log')
DIFF = os.path.join(ROOT, 'build', '_v233_01_kernel.diff')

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
NEW_FUNC = '''// [v233] lastk 选择器：在**同一个环绕池**里只换"命中数超过 K 时留哪 K 个"。
//   底座（v218）= 收满 K 就停、留扫描序**前** K 个；本函数 = 扫**全部**命中（永不早退），
//   用定长环形缓冲留下扫描序**后** K 个（等价 numpy `hits[-k:]`），仍按扫描序写槽位。
//   池（[xb,xe) 接 [0,xb) 环绕一圈）、门控 `d2 <= r*r`、自剔除式 `(j - xb) == (i - yb)`、
//   row0 = i、row1 = 全局 j、未命中槽 (-1,-1)、槽布局 `[i*k, (i+1)*k)` 与底座逐字相同 ⇒ 单变量。
//   命中数 cnt <= k 时"后 K"与"前 K"是**同一个集合同一个顺序** ⇒ 与底座逐位相同。
//   ⚠ 用例 1 的安全**不是构造性的**：底座与本题唯一的分岔条件是"某条查询命中数 > K"，
//     用例 1 的填充率只有 291/2400 = 0.12 个命中/查询，远低于 K ⇒ 分岔概率极低但不是 0。
//     （对比 v232：那里的单变量只在 `bx > 1` 分支里，`bx == 1` 时改动的行根本不执行；
//      本题的改动在扫描循环本体里，`seg` 关着也照跑 ⇒ 拿不到那种构造性保证。）
//   只有 `0 < k <= kRadiusLastKCap` 会进来（定长缓冲，不动态分配、不新头文件）。
const int64_t kRadiusLastKCap = 128;   // [v233] 环形缓冲上限；v195/v222 已实测这颗芯片 1.5 KB 标量栈可用

template <int DD, bool FP16>
__aicore__ inline void RadiusScanQueryLastK(int64_t i, int64_t xb, int64_t xe, int64_t yb,
                                            __gm__ uint8_t *xbase,
                                            float y0, float y1, float y2,
                                            float r2, int64_t k, bool ignSame,
                                            __gm__ int64_t *o0, __gm__ int64_t *o1) {
    const int64_t slot = i * k;
    int64_t hj[kRadiusLastKCap];   // 环形缓冲：只留扫描序**最近**的 K 个命中 j
    int64_t cnt = 0;               // 命中总数（可以远大于 k）
    int64_t wr = 0;                // 写指针 = cnt % k（用比较回绕，不做整数除法）
    // 池与扫描序完全照抄底座的环绕两段：pass 0 = [xb, xe)（seg 开时 xe == n），pass 1 = [0, xb)
    for (int64_t pass = 0; pass < 2; ++pass) {
        const int64_t jbeg = (pass == 0) ? xb : 0;
        const int64_t jend = (pass == 0) ? xe : xb;
        for (int64_t j = jbeg; j < jend; ++j) {
            const float d2 = RadiusDist2<DD, FP16>(xbase, j, y0, y1, y2);
            if (!(d2 <= r2)) { continue; }
            if (ignSame && (j - xb) == (i - yb)) { continue; }
            hj[wr] = j;                // 覆盖写：缓冲里永远只有"最近 k 个"
            ++wr;
            if (wr == k) { wr = 0; }
            ++cnt;
        }
    }
    // 留"后 K"：cnt <= k ⇒ 全留（顺序 = 扫描序，与底座逐位相同）；
    //   cnt >  k ⇒ 取最后 k 个，回绕后最老的那个正好在 wr。
    const int64_t m = (cnt < k) ? cnt : k;
    int64_t pos = (cnt < k) ? 0 : wr;
    for (int64_t c = 0; c < m; ++c) {
        o0[slot + c] = i;
        o1[slot + c] = hj[pos];
        ++pos;
        if (pos == k) { pos = 0; }
    }
    // C6: 未命中槽位必须是 (-1, -1)（保留 m 个的尾部）
    for (int64_t c = m; c < k; ++c) {
        o0[slot + c] = -1;
        o1[slot + c] = -1;
    }
}

'''

A_OLD = '''// 一条查询的完整扫描：从 xb 起**环绕**扫一圈（先 [xb, xe)，再 [0, xb)），收满 k 就停，'''

A_NEW = NEW_FUNC + A_OLD

B_OLD = '''    const int64_t slot = i * k;
    int64_t cnt = 0;
    // C3: r <= 0 ⇒ 无命中'''

B_NEW = '''    const int64_t slot = i * k;
    int64_t cnt = 0;
    // [v233] 截断方向分派：0 < k <= kRadiusLastKCap 时走"留扫描序后 K 个"的路径；
    //   否则（k > 128，定长缓冲区放不下）退化为下面的 v218 环绕扫描"按扫描序取前 K"。
    //   退化策略与"为什么 k <= 128 时不会走到下面"见 NOTES.md §1.3。
    if (r2 > 0.0f && k > 0 && k <= kRadiusLastKCap) {
        RadiusScanQueryLastK<DD, FP16>(i, xb, xe, yb, xbase, y0, y1, y2, r2, k, ignSame, o0, o1);
        return;
    }
    // C3: r <= 0 ⇒ 无命中'''


def main():
    os.makedirs(DST, exist_ok=True)
    say('=' * 92)
    say('[v233] 生成 ops/radius/v233-lastk（底座 v218-wrapscan）')
    say('=' * 92)

    tbl = []
    for rel in FILES:
        s = os.path.join(SRC, rel)
        d = os.path.join(DST, rel)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        with open(s, 'rb') as fh:
            b = fh.read()
        with open(d, 'wb') as fh:
            fh.write(b)
        tbl.append((rel, len(b), hashlib.md5(b).hexdigest().upper(), '同'))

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
    tbl.append((os.path.join('op_kernel', 'radius.cpp'), len(out),
                hashlib.md5(out).hexdigest().upper(), '改'))

    say('%-34s %8s  %-34s %s' % ('文件', '字节', 'md5', '对 v218'))
    for rel, size, md5, tag in tbl:
        say('%-34s %8d  %s  %s' % (rel.replace(os.sep, '/'), size, md5, tag))
    say('')
    total = sum(t[1] for t in tbl)
    say('8 个文件合计 %d B（不含 NOTES.md）' % total)
    crlf = sum(open(os.path.join(DST, r), 'rb').read().count(b'\r\n') for r, _, _, _ in tbl)
    say('全部 8 个文件的 CRLF 合计 = %d' % crlf)

    # ---- 统一 diff（相对 v218）
    p = subprocess.run(['git', 'diff', '--no-index', '--unified=3', '--',
                        os.path.join('ops', 'radius', 'v218-wrapscan', 'op_kernel', 'radius.cpp'),
                        os.path.join('ops', 'radius', 'v233-lastk', 'op_kernel', 'radius.cpp')],
                       cwd=ROOT, capture_output=True)
    dtxt = (p.stdout or b'').decode('utf-8', 'replace')
    with io.open(DIFF, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(dtxt)
    plus = sum(1 for ln in dtxt.splitlines() if ln.startswith('+') and not ln.startswith('+++'))
    minus = sum(1 for ln in dtxt.splitlines() if ln.startswith('-') and not ln.startswith('---'))
    say('')
    say('diff: +%d / -%d（build/_v233_01_kernel.diff）' % (plus, minus))
    lines = out.decode('utf-8').split('\n')
    say('新 kernel 行数（内容行）= %d，字节 = %d' % (len(lines) - 1, len(out)))
    say('')
    say('说明：除 op_kernel/radius.cpp 外，其余 7 个文件与 v218 逐字节相同。')
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(OUT) + '\n')
    assert b'\r' not in open(LOG, 'rb').read()
    print('\n[log] build/_v233_01_make.log')
    return 0


if __name__ == '__main__':
    sys.exit(main())
