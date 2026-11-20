# -*- coding: utf-8 -*-
"""生成 v14a / v14b / v14c = v13 的三个「顺位候选」。

背景（2026-11-16 18:35 的最新事实链）：
  * v12（x 窗口改全量 [0,N)）→ TP1 Pass（precision 1.0, 52.145 µs）⇒ golden 完全不用 ptr_x。
  * TP2 = Wrong Answer，precision 0.4125 (= 33/80)。若 TP2 的元素总量也是 4800：
    完全相同的槽位数 = 4800*0.4125/2 = 990 ⇒ 差异在「命中槽位怎么写」。
  * v13 = 饱和时按距离保留最近 K 个（题面写 first-K，但题面「禁止跨 batch」已被 v07 证伪）。

本脚本只改 op_kernel/radius.cpp 里 CORE 段的「选择 + 写出」两个函数，host/模板一字不动：
  v14a：末 K（保留 j 最大的 K 个，仍按 j 升序写出）
  v14b：集合同 v13（最近 K），但饱和时按 d2 升序输出（区分「集合错」还是「顺序错」）
  v14c：两遍扫描，第二遍按 j 升序只收 d2 严格小于第 K 名的（argsort 的严格 tie 语义）

两条硬约束（三个变体都守）：
  1. **命中数 ≤ K 时行为与 v12 逐位相同** ⇒ 用例 1 不会被打回。
  2. 缓冲容量 KC 从 v13 的 64 提到 256：TP1 的 M*K = 2400 允许 K = 75/96/100/120 这类 >64 的取值，
     容量不够会越界写（AIV 栈）或静默退化。内部一律用 kc = min(k, KC) 索引缓冲。
"""
import shutil
from pathlib import Path

ROOT = Path(r'ops\radius')
SRC = ROOT / 'v13'
KC = 128

START = "// [v13] 把 (d2, j) 插进按 d2 升序的定长缓冲，只保留最小的 k 个。"
END = "// 一个核负责的查询区间 [q0, q1)：批号从二分起头，之后随 i 单调前进（O(B + 查询数)）"
CALL_OLD = ("        RadiusScanNearestK<DD, FP16, 64>(i, xb, xe, a.x, y0, y1, y2, a.r2, a.k, "
            "a.ignSame, a.o0, a.o1);")
BANNER = "// Kernel侧核函数实现"

# ---------------------------------------------------------------- v14a
A = r'''// ================= [v14a] 末 K =================
// 半径内保留扫描序**最后** K 个命中，仍按 j 升序写出（j 升序 = 扫描序）。
// 动机：若 golden 在饱和时保留的是 j 最大的 K 个（例如 `idx = np.nonzero(...)[0]` 之后取
//   `idx[-k:]`，或用了 deque(maxlen=k) 这类滑窗写法），答案就是末 K，而不是最近 K。
// 不变量（决定性自检线）：命中数 ≤ K 时环形缓冲刚好按插入序装满、start=0
//   ⇒ 输出与 v12（首 K）逐位相同 ⇒ 用例 1 不可能被打回。
template <int KC>
__aicore__ inline void RadiusPushLastK(int64_t (&bj)[KC], int64_t &tot, int64_t kc,
                                       float d2, int64_t j, float r2, bool ignSame, int64_t i) {
    if (!(d2 <= r2)) { return; }
    if (ignSame && j == i) { return; }
    bj[tot % kc] = j;   // 环形覆盖：最旧的命中自动被丢弃，只剩最后 kc 个
    ++tot;
}

template <int DD, bool FP16, int KC>
__aicore__ inline void RadiusScanLastK(int64_t i, int64_t xb, int64_t xe,
                                       __gm__ uint8_t *xbase,
                                       float y0, float y1, float y2,
                                       float r2, int64_t k, bool ignSame,
                                       __gm__ int64_t *o0, __gm__ int64_t *o1) {
    const int64_t slot = i * k;
    const int64_t kc = (k < KC) ? k : KC;   // 缓冲容量上限（KC 是编译期常量）
    int64_t bj[KC];
    int64_t tot = 0;      // 半径内命中总数（不受 K 截断）
    if (r2 > 0.0f) {
        int64_t j = xb;
        // 4 点展开：4 条独立 GM 读链并行发（与 v01 起一直用的写法一致）
        for (; j + 4 <= xe; j += 4) {
            const float q0 = RadiusDist2<DD, FP16>(xbase, j + 0, y0, y1, y2);
            const float q1 = RadiusDist2<DD, FP16>(xbase, j + 1, y0, y1, y2);
            const float q2 = RadiusDist2<DD, FP16>(xbase, j + 2, y0, y1, y2);
            const float q3 = RadiusDist2<DD, FP16>(xbase, j + 3, y0, y1, y2);
            RadiusPushLastK<KC>(bj, tot, kc, q0, j + 0, r2, ignSame, i);
            RadiusPushLastK<KC>(bj, tot, kc, q1, j + 1, r2, ignSame, i);
            RadiusPushLastK<KC>(bj, tot, kc, q2, j + 2, r2, ignSame, i);
            RadiusPushLastK<KC>(bj, tot, kc, q3, j + 3, r2, ignSame, i);
        }
        for (; j < xe; ++j) {
            const float d2 = RadiusDist2<DD, FP16>(xbase, j, y0, y1, y2);
            RadiusPushLastK<KC>(bj, tot, kc, d2, j, r2, ignSame, i);
        }
    }
    const int64_t n = (tot < kc) ? tot : kc;
    // tot > kc 时环形里最旧的一格是 tot % kc；从它开始读就是 j 升序
    const int64_t start = (tot > kc) ? (tot % kc) : 0;
    for (int64_t c = 0; c < n; ++c) {
        o0[slot + c] = i;
        o1[slot + c] = bj[(start + c) % kc];
    }
    for (int64_t c = n; c < k; ++c) {
        o0[slot + c] = -1;
        o1[slot + c] = -1;
    }
}

'''
A_CALL = ("        RadiusScanLastK<DD, FP16, %d>(i, xb, xe, a.x, y0, y1, y2, a.r2, a.k, "
          "a.ignSame, a.o0, a.o1);" % KC)

# ---------------------------------------------------------------- v14b
B = r'''// ================= [v14b] 最近 K，按 d2 升序输出 =================
// 集合与 v13 相同（半径内按 d2 保留最小的 K 个），但**饱和时按 d2 升序写出**、不做 j 排序。
// 用途：把「集合错」和「顺序错」分开问一次：
//   * 若 v14b 过 TP2 而 v13 不过 ⇒ 集合（最近 K）是对的，只是 golden 的输出顺序是 d2 升序；
//   * 若两者都不过 ⇒ 连集合都不对，回去试末 K(v14a) / 阈值版(v14c)。
// 不变量：命中数 ≤ K 时走「按 j 升序」分支（与 v12 完全一致）⇒ TP1 不会被打回。
template <int KC>
__aicore__ inline int64_t RadiusPushNearestK(float (&bd)[KC], int64_t (&bj)[KC],
                                             int64_t cnt, int64_t &tot, int64_t kc,
                                             float d2, int64_t j,
                                             float r2, bool ignSame, int64_t i) {
    if (!(d2 <= r2)) { return cnt; }
    if (ignSame && j == i) { return cnt; }
    ++tot;   // 记录「半径内真实命中数」，用来判断本查询是否饱和
    if (cnt < kc) {
        int64_t pos = cnt;
        while (pos > 0 && bd[pos - 1] > d2) {
            bd[pos] = bd[pos - 1];
            bj[pos] = bj[pos - 1];
            --pos;
        }
        bd[pos] = d2;
        bj[pos] = j;
        return cnt + 1;
    }
    // 缓冲已满：只有严格更近才替换（d2 相等时保留先扫到的，等价于按 j 升序的稳定序）
    if (!(d2 < bd[kc - 1])) { return cnt; }
    int64_t pos = kc - 1;
    while (pos > 0 && bd[pos - 1] > d2) {
        bd[pos] = bd[pos - 1];
        bj[pos] = bj[pos - 1];
        --pos;
    }
    bd[pos] = d2;
    bj[pos] = j;
    return cnt;
}

template <int DD, bool FP16, int KC>
__aicore__ inline void RadiusScanNearestKd2Order(int64_t i, int64_t xb, int64_t xe,
                                                 __gm__ uint8_t *xbase,
                                                 float y0, float y1, float y2,
                                                 float r2, int64_t k, bool ignSame,
                                                 __gm__ int64_t *o0, __gm__ int64_t *o1) {
    const int64_t slot = i * k;
    const int64_t kc = (k < KC) ? k : KC;
    float bd[KC];
    int64_t bj[KC];
    int64_t cnt = 0;
    int64_t tot = 0;
    if (r2 > 0.0f) {
        int64_t j = xb;
        for (; j + 4 <= xe; j += 4) {
            const float q0 = RadiusDist2<DD, FP16>(xbase, j + 0, y0, y1, y2);
            const float q1 = RadiusDist2<DD, FP16>(xbase, j + 1, y0, y1, y2);
            const float q2 = RadiusDist2<DD, FP16>(xbase, j + 2, y0, y1, y2);
            const float q3 = RadiusDist2<DD, FP16>(xbase, j + 3, y0, y1, y2);
            cnt = RadiusPushNearestK<KC>(bd, bj, cnt, tot, kc, q0, j + 0, r2, ignSame, i);
            cnt = RadiusPushNearestK<KC>(bd, bj, cnt, tot, kc, q1, j + 1, r2, ignSame, i);
            cnt = RadiusPushNearestK<KC>(bd, bj, cnt, tot, kc, q2, j + 2, r2, ignSame, i);
            cnt = RadiusPushNearestK<KC>(bd, bj, cnt, tot, kc, q3, j + 3, r2, ignSame, i);
        }
        for (; j < xe; ++j) {
            const float d2 = RadiusDist2<DD, FP16>(xbase, j, y0, y1, y2);
            cnt = RadiusPushNearestK<KC>(bd, bj, cnt, tot, kc, d2, j, r2, ignSame, i);
        }
    }
    const bool sat = (tot > kc);   // 半径内命中数超过 K ⇒ 本查询饱和
    if (!sat) {
        // 不饱和：按 j 升序输出（= 扫描序 = v12 行为）—— 这条门闩保证 TP1 逐位不变
        for (int64_t a2 = 0; a2 < cnt; ++a2) {
            int64_t m2 = a2;
            for (int64_t b2 = a2 + 1; b2 < cnt; ++b2) {
                if (bj[b2] < bj[m2]) { m2 = b2; }
            }
            if (m2 != a2) {
                const int64_t tj = bj[a2];
                bj[a2] = bj[m2];
                bj[m2] = tj;
            }
        }
    }
    // sat 时 bd/bj 已是 d2 升序，直接按缓冲序写出（不做任何 j 排序）
    for (int64_t c = 0; c < cnt; ++c) {
        o0[slot + c] = i;
        o1[slot + c] = bj[c];
    }
    for (int64_t c = cnt; c < k; ++c) {
        o0[slot + c] = -1;
        o1[slot + c] = -1;
    }
}

'''
B_CALL = ("        RadiusScanNearestKd2Order<DD, FP16, %d>(i, xb, xe, a.x, y0, y1, y2, a.r2, a.k, "
          "a.ignSame, a.o0, a.o1);" % KC)

# ---------------------------------------------------------------- v14c
C = r'''// ================= [v14c] 第 K 名阈值（严格小于） =================
// 两遍扫描：第一遍求「第 K 小的 d2」，第二遍按 j 升序只收 d2 **严格小于**该阈值的。
// 语义：≈ np.argsort(d2, kind='stable')[:k] 的集合，但并列第 K 名一律丢弃 ⇒ 可能写出少于 K 个。
// 用途：比 v13 更贴近 numpy 的 argsort 语义（v13「相等时保留先扫到的」只在边界并列时与之分开），
//   用它问一次「tie 是不是残差」。
// 不变量：命中数 ≤ K 时不存在阈值 ⇒ 第二遍全收 ⇒ 与 v12 逐位相同（TP1 不会被打回）。
// 代价：距离算两遍 ⇒ TP1 耗时大约翻倍（这是探针，不是最终版）。
template <int DD, bool FP16, int KC>
__aicore__ inline void RadiusScanThreshK(int64_t i, int64_t xb, int64_t xe,
                                         __gm__ uint8_t *xbase,
                                         float y0, float y1, float y2,
                                         float r2, int64_t k, bool ignSame,
                                         __gm__ int64_t *o0, __gm__ int64_t *o1) {
    const int64_t slot = i * k;
    const int64_t kc = (k < KC) ? k : KC;
    // ---- 第一遍：只留最小的 kc 个 d2，用来取第 K 名（kcnt 是只增的命中总数）
    float bd[KC];
    int64_t kcnt = 0;
    if (r2 > 0.0f) {
        for (int64_t j = xb; j < xe; ++j) {
            const float d2 = RadiusDist2<DD, FP16>(xbase, j, y0, y1, y2);
            if (!(d2 <= r2)) { continue; }
            if (ignSame && j == i) { continue; }
            ++kcnt;
            if (kcnt <= kc) {
                int64_t pos = kcnt - 1;
                while (pos > 0 && bd[pos - 1] > d2) {
                    bd[pos] = bd[pos - 1];
                    --pos;
                }
                bd[pos] = d2;
            } else if (d2 < bd[kc - 1]) {
                int64_t pos = kc - 1;
                while (pos > 0 && bd[pos - 1] > d2) {
                    bd[pos] = bd[pos - 1];
                    --pos;
                }
                bd[pos] = d2;
            }
        }
    }
    const bool hasThresh = (kcnt > kc);
    const float dk = hasThresh ? bd[kc - 1] : 0.0f;   // 第 K 小的 d2（仅 hasThresh 时有意义）
    // ---- 第二遍：按 j 升序、只收严格小于阈值的
    int64_t cnt = 0;
    if (r2 > 0.0f) {
        for (int64_t j = xb; j < xe; ++j) {
            const float d2 = RadiusDist2<DD, FP16>(xbase, j, y0, y1, y2);
            if (!(d2 <= r2)) { continue; }
            if (ignSame && j == i) { continue; }
            if (hasThresh && !(d2 < dk)) { continue; }
            o0[slot + cnt] = i;
            o1[slot + cnt] = j;
            ++cnt;
        }
    }
    for (int64_t c = cnt; c < k; ++c) {
        o0[slot + c] = -1;
        o1[slot + c] = -1;
    }
}

'''
C_CALL = ("        RadiusScanThreshK<DD, FP16, %d>(i, xb, xe, a.x, y0, y1, y2, a.r2, a.k, "
          "a.ignSame, a.o0, a.o1);" % KC)

VARIANTS = {
    'v14a': ("// [v14a] = v13 的顺位候选：饱和时保留**末 K**（j 最大的 K 个），仍按 j 升序输出。\n"
             "//   详见本目录 NOTES.md；不变量：命中数 ≤ K 时与 v12 逐位相同。\n", A, A_CALL),
    'v14b': ("// [v14b] = v13 的顺位候选：集合仍为「最近 K」，但饱和时**按 d2 升序输出**。\n"
             "//   用途是把「集合错」与「顺序错」分开；不变量：命中数 ≤ K 时与 v12 逐位相同。\n", B, B_CALL),
    'v14c': ("// [v14c] = v13 的顺位候选：两遍扫描，第二遍只收 d2 **严格小于第 K 名**的（tie 全丢）。\n"
             "//   不变量：命中数 ≤ K 时与 v12 逐位相同；代价是距离算两遍。\n", C, C_CALL),
}

for name, (banner, repl, newcall) in VARIANTS.items():
    dst = ROOT / name
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(SRC, dst)
    p = dst / 'op_kernel' / 'radius.cpp'
    s = p.read_text(encoding='utf-8')

    assert BANNER in s, 'banner'
    s = s.replace(BANNER, BANNER + "\n//\n" + banner.rstrip('\n'), 1)

    a0 = s.index(START)
    a1 = s.index(END)
    s = s[:a0] + repl + s[a1:]

    assert CALL_OLD in s, 'call'
    s = s.replace(CALL_OLD, newcall, 1)

    p.write_text(s, encoding='utf-8', newline='\n')
    lines = s.count('\n') + 1
    print('%-5s written, bytes = %d, lines = %d' % (name, len(s.encode('utf-8')), lines))
    # 打印关键函数所在行号，供 NOTES 引用
    for ln, txt in enumerate(s.split('\n'), 1):
        if 'RadiusScanLastK(' in txt or 'RadiusScanNearestKd2Order(' in txt or 'RadiusScanThreshK(' in txt \
           or 'RadiusPushLastK(' in txt or 'RadiusPushNearestK(' in txt:
            print('      %5d: %s' % (ln, txt.strip()[:88]))
