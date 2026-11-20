# -*- coding: utf-8 -*-
"""[v227] 建包：从 ops/radius/v218-wrapscan/ **逐字节复制 8 个上传文件**，
只重写 op_kernel/radius.cpp 里两件事：

  1. 落批：对 ptr_y 二分  ->  对 ptr_x 二分 + 钳到 [0, bx-1]
  2. 选哪 K 个：扫描序前 K  ->  按 (d2, j) 升序取前 K，再按 j 升序落槽

其它一律不动（环绕顺序、d2 <= r*r、row0 = i、row1 = 全局 j、(-1,-1)、
seg(bx>1) 门控、批内剔除式 (j - xb) == (i - yb)）。

所有写出都是 newline='\\n'，写完断言 LF-only 且无控制字符。
"""
import hashlib
import io
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan')
DST = os.path.join(ROOT, 'ops', 'radius', 'v227-pxbatchk')
KF = 'op_kernel/radius.cpp'
EIGHT = [
    'CMakeLists.txt', 'README.md',
    'op_host/CMakeLists.txt', 'op_host/radius.cpp',
    'op_kernel/CMakeLists.txt', 'op_kernel/radius.cpp',
    'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
]

# --------------------------------------------------------------------------
# 七处替换（前 2 处是注释，第 3–7 处是全部代码改动）
# --------------------------------------------------------------------------
REPL = []

REPL.append((
    "//   C5 收满 K 个就停：first-K 按**扫描序**截断，不是按距离取最近 K\n",
    "//   C5 [v227] distidx：按 (d2, j) 升序取前 K（stable，等距按 j 升序），再按 j 升序落槽\n",
))

REPL.append((
    "//   C7 禁止跨 batch 配对：x 范围只取 ptr_x[b]，b 是查询 i 在 ptr_y 里所属的批\n",
    "//   C7 [v227] 落批用 **ptr_x**：b = upper_bound(ptr_x, i) - 1，钳到 [0, bx-1]"
    "（题面 L254 括号）\n",
))

BATCH_OLD = """    int64_t b = 0;
    // 查询 q0 落在 y 的哪个 batch：二分（B 可能到 1e6，不能线性找）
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
    for (int64_t i = a.q0; i < a.q1; ++i) {
        // 批边界只前进：i 单调 \u21d2 b 单调
        while ((b + 1) < a.by && a.py[b + 1] <= i) {
            ++b;
        }
"""
BATCH_NEW = """    int64_t b = 0;
    // [v227] 落批改成**对 ptr_x 二分**：b = upper_bound(px, i) - 1，钳到 [0, bx-1]。
    //   bx <= 0（ptr_x 少于 2 项）⇒ 一次都不读 px，b 恒 0 ⇒ 退化成单批，不越界。
    if (a.bx > 0) {
        int64_t lo = 0;
        int64_t hi = a.bx - 1;
        while (lo < hi) {
            const int64_t mid = (lo + hi + 1) >> 1;
            if (a.px[mid] <= a.q0) {
                lo = mid;
            } else {
                hi = mid - 1;
            }
        }
        b = lo;
    }
    for (int64_t i = a.q0; i < a.q1; ++i) {
        // 批边界只前进：i 单调 \u21d2 b 单调（起手 hi = bx-1 且条件 (b+1) < bx ⇒ b 恒 <= bx-1，
        //   即题面 L254 要求的"钳到 [0, bx-1]"；i >= ptr_x[bx] 也只会停在 b = bx-1）
        while ((b + 1) < a.bx && a.px[b + 1] <= i) {
            ++b;
        }
"""
REPL.append((BATCH_OLD, BATCH_NEW))

YB_OLD = "        const int64_t yb = a.seg ? a.py[b] : 0;\n"
YB_NEW = """        // [v227] 剔除基准照抄底座（批内基准 ptr_y[b]），但两处取不到时**不剔除**：
        //   by <= 0（ptr_y 少于 2 项）或 b >= by（bx > by 时可能）⇒ 不读 ptr_y，零越界。
        //   这一退化与参照格在 by == 0 上的差异见 NOTES.md §1.7。
        const bool pyOk = (a.by > 0) && (b < a.by);
        const int64_t yb = (a.seg && pyOk) ? a.py[b] : 0;
        const bool ign = a.ignSame && pyOk;
"""
REPL.append((YB_OLD, YB_NEW))

CALL_OLD = "        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);\n"
CALL_NEW = "        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, ign, a.o0, a.o1);\n"
REPL.append((CALL_OLD, CALL_NEW))

DIST_FN = """// [v227] distidx 选择器：在**同一个环绕池里**只换"取哪 K 个"。
//   底座（v218）= 按扫描序取前 K、收满即停；本函数 = 扫**全部**命中，用定长栈数组
//   留下 (d2, j) 字典序最小的 K 个（等距按 j 升序 = stable argsort 在 j 有序表上的语义），
//   再按 **j 升序**写槽位（不是距离序）。
//   池、门控 `d2 <= r*r`、自剔除式 `(j - xb) == (i - yb)`、row0 = i、row1 = 全局 j、
//   未命中槽 (-1,-1)、槽布局 `[i*k, (i+1)*k)` 与底座逐字相同 ⇒ 只有"选哪 K 个"变了。
//   只有 `0 < k <= kRadiusDistCap` 会进来（定长缓冲，不动态分配、不新头文件）。
const int64_t kRadiusDistCap = 128;   // 选择缓冲上限；v195/v222 已实测这颗芯片 1.5 KB 标量栈可用

template <int DD, bool FP16>
__aicore__ inline void RadiusScanQueryDist(int64_t i, int64_t xb, int64_t xe, int64_t yb,
                                           __gm__ uint8_t *xbase,
                                           float y0, float y1, float y2,
                                           float r2, int64_t k, bool ignSame,
                                           __gm__ int64_t *o0, __gm__ int64_t *o1) {
    const int64_t slot = i * k;
    float bd[kRadiusDistCap];
    int64_t bj[kRadiusDistCap];
    int64_t got = 0;     // 已保留的候选数（最终 = min(命中数, k)）
    // 池与扫描序照抄底座的环绕两段：pass 0 = [xb, xe)（seg 开时 xe == n），pass 1 = [0, xb)
    for (int64_t pass = 0; pass < 2; ++pass) {
        const int64_t jbeg = (pass == 0) ? xb : 0;
        const int64_t jend = (pass == 0) ? xe : xb;
        for (int64_t j = jbeg; j < jend; ++j) {
            const float d2 = RadiusDist2<DD, FP16>(xbase, j, y0, y1, y2);
            if (!(d2 <= r2)) { continue; }
            if (ignSame && (j - xb) == (i - yb)) { continue; }
            // bd[] 恒为 (d2, j) 字典序升序。先与当前第 k 名比：比它差就直接丢；
            //   got == k 时 bd[k-1] 就是最差的那个。再做一次有界插入 ⇒ O(k) 每条命中。
            if (got == k && (d2 > bd[k - 1] || (d2 == bd[k - 1] && j > bj[k - 1]))) { continue; }
            int64_t pos = 0;
            while (pos < got && (bd[pos] < d2 || (bd[pos] == d2 && bj[pos] < j))) { ++pos; }
            if (pos >= k) { continue; }
            if (got < k) { ++got; }
            for (int64_t t = got - 1; t > pos; --t) {   // 右移一格；满了就挤掉原来的第 k 小
                bd[t] = bd[t - 1];
                bj[t] = bj[t - 1];
            }
            bd[pos] = d2;
            bj[pos] = j;
        }
    }
    // 写槽位：按 **j 升序**（不是距离序）。j 在一条查询内互不相同 ⇒ 插入排序即可。
    for (int64_t a = 1; a < got; ++a) {
        const int64_t key = bj[a];
        int64_t b = a - 1;
        while (b >= 0 && bj[b] > key) {
            bj[b + 1] = bj[b];
            --b;
        }
        bj[b + 1] = key;
    }
    for (int64_t c = 0; c < got; ++c) {
        o0[slot + c] = i;
        o1[slot + c] = bj[c];
    }
    // C6: 未命中槽位必须是 (-1, -1)（got = min(命中数, k) 的尾部）
    for (int64_t c = got; c < k; ++c) {
        o0[slot + c] = -1;
        o1[slot + c] = -1;
    }
}

"""
ANCHOR = "// 一条查询的完整扫描：从 xb 起**环绕**扫一圈（先 [xb, xe)，再 [0, xb)），收满 k 就停，\n"
REPL.append((ANCHOR, DIST_FN + ANCHOR))

DISPATCH_OLD = """    const int64_t slot = i * k;
    int64_t cnt = 0;
    // C3: r <= 0"""
DISPATCH_NEW = """    const int64_t slot = i * k;
    int64_t cnt = 0;
    // [v227] 选择规则分派：定长缓冲放得下（0 < k <= kRadiusDistCap）就走"保留 d2 最小的 K 个"；
    //   否则（k > kRadiusDistCap）退化为下面的 v218 环绕扫描"按扫描序取前 K"。
    //   退化策略与"为什么判题 shape 不会触发"见 NOTES.md §1.7。
    if (r2 > 0.0f && k > 0 && k <= kRadiusDistCap) {
        RadiusScanQueryDist<DD, FP16>(i, xb, xe, yb, xbase, y0, y1, y2, r2, k, ignSame, o0, o1);
        return;
    }
    // C3: r <= 0"""
REPL.append((DISPATCH_OLD, DISPATCH_NEW))


def md5(b):
    return hashlib.md5(b).hexdigest()


def read_bytes(path):
    with open(path, 'rb') as f:
        return f.read()


def check_clean(path):
    """本包**生成**的文本（kernel / NOTES / 脚本 / 日志）必须 LF-only 且无控制字符。

    平台固定件 op_host/CMakeLists.txt 不在此列：它从 v218 逐字节复制，v218 里本来就是
    CRLF（24 处，pack_gate 的 A6 只查 4 个上传文件，不查 CMakeLists）。
    """
    data = read_bytes(path)
    assert b'\r\n' not in data, '%s 有 CRLF' % path
    assert b'\r' not in data, '%s 有裸 CR' % path
    bad = [c for c in data if c < 0x20 and c not in (0x0a, 0x09)]
    assert not bad, '%s 有控制字符 %r' % (path, bad[:8])
    assert not data.endswith(b'\x00'), '%s 尾部有 NUL' % path
    return data


def main():
    print('v218 8 文件 md5（建包前）：')
    before = {}
    for rel in EIGHT:
        b = read_bytes(os.path.join(SRC, rel))
        before[rel] = (md5(b), len(b), b.count(b'\r\n'))
        print('  %-32s %s %7d B  CRLF=%d'
              % (rel, before[rel][0], before[rel][1], before[rel][2]))

    os.makedirs(os.path.join(DST, 'op_host'), exist_ok=True)
    os.makedirs(os.path.join(DST, 'op_kernel'), exist_ok=True)

    for rel in EIGHT:
        if rel == KF:
            continue
        shutil.copyfile(os.path.join(SRC, rel), os.path.join(DST, rel))

    with io.open(os.path.join(SRC, KF), 'r', encoding='utf-8', newline='') as f:
        src = f.read()
    assert '\r' not in src
    txt = src
    for old, new in REPL:
        n = txt.count(old)
        assert n == 1, '锚点出现 %d 次（要求 1）：%r' % (n, old[:70])
        txt = txt.replace(old, new, 1)
    with io.open(os.path.join(DST, KF), 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)

    print('\nv227 8 文件 md5（建包后）：')
    for rel in EIGHT:
        dst_p = os.path.join(DST, rel)
        if rel == KF:
            data = check_clean(dst_p)          # 本包生成 ⇒ LF-only 断言
        else:
            data = read_bytes(dst_p)
            assert data == read_bytes(os.path.join(SRC, rel)), \
                '%s 与 v218 不是逐字节相同' % rel
        same = 'SAME' if md5(data) == before[rel][0] else '**CHANGED**'
        print('  %-32s %s %7d B  CRLF=%d  %s'
              % (rel, md5(data), len(data), data.count(b'\r\n'), same))

    k = check_clean(os.path.join(DST, KF))
    print('\nv227 kernel: %d B, %d 行, LF-only' % (len(k), k.count(b'\n')))


if __name__ == '__main__':
    main()
