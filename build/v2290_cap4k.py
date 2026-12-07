# -*- coding: utf-8 -*-
"""v2290-c6xst-cap4k 生成器（幂等）。父包 = v2289-c6-xstrip（T94 提交件，md5 钉死）。

本包要解决的**真因**（T94 后逐条核源码查出来的，行号是对 v2289 的）：

  ① 根因：`if (a.probe) { return false; }`（臂 L4195）在判题机上**恒真**。
     `KernelRadius::SetTiling` L6085 判 `args_.probe = !gate322`，而
     `gate322 = ((bx>1 || by>1) && (isFp16 || k>=64 || d>=3) && n<131072)`
     ⇒ **所有 !seg 形状（含 c6）probe == true** ⇒ 臂每次都在这里 return false。
     `probe` 在 !seg 下是**死开关**（L6085 注释原文「对 !seg 是死开关」；L211
     `v313 = probe && (xbe > xb) && (n > 0)`，!seg ⇒ xbe == xb ⇒ 恒 false），
     而本臂要求 `!seg` ⇒ 这道门对本臂没有任何语义，纯属把 c6 挡在门外。
     **为什么 29 例门禁没抓到**：本地 driver 手工构造 `RadiusCoreArgs` 时 `probe` 取默认 0，
     而真机是 `SetTiling` 算出来的 1 ⇒ 门禁里臂跑、真机上臂不跑。T92/T93/T94 三连平发的
     「+2.0 / +4.9 / +2.0 µs」是三次**同一段死码**的字节噪声。

  ② 入口：`RadiusGlobalCSR` 里的调用点（L4484）拿到的是**未初始化**的 `a.q0/a.q1`。
     grep 实证：`args_.q0/q1` 全文件只在 **L6160 / L6221 / L6404** 被赋值，而 CSR 调用在
     **L6133**（早于那三处）⇒ 进 CSR 时 `q0/q1` 是栈/寄存器残留。
     所以调用点必须自己按 `m*bid/bn` 重算本核区间（与 host / `Process` 同一公式）。

  ③ 入口（第二处）：c6 的 `k % 8 != 0` ⇒ `Process` 走 L6148 的 **else 接缝支**
     （`s0/s1` + `RadiusRunSegs` → `RadiusRunRange(a, qs0, qs1, ...)`），
     host 端 `USE_CSR` 又只对 `k in [9,31] ∧ n in [4096,8192] ∧ m>=1024` 等形状置 1
     （`op_host/radius.cpp` L104-112）⇒ 只要 c6 的形状落在补集里，CSR 分支根本不进，
     `RadiusGlobalCSR` 里的调用就是死码。⇒ 必须**同时**挂到 `RadiusRunRange` 顶部，
     并显式传 `(qs0, qs1)`（不能用 `a.q0/a.q1`：接缝支的 s1 段与 `a.q0` 不同）。

  ④ 嫌疑 A：`if (nq <= 256)`（L4273）—— nq 大时整条分桶/建窗/扫描被关掉。
     改成**每 256 条一批**的外层循环，任意 nq 通吃（单批内仍用标量计数排序，桶数封 8）。

  ⑤ 嫌疑 B：候选窗容量 2048 lane（`ovf` L4367）—— c6 稠密档窗宽 > 2048 ⇒ 每桶第 0 块就
     `break` ⇒ 建窗白付。`hi2` 2176 → 4352 int32（挪到 UB 末 161536，峰值 161024 → 178944 B，
     仍 < 188928），`ovf` 阈值 2048 → 4096，y 平面 `cf[2048]` → `cf[4096]`
     （`cbf` 8192 int32 = 32 KB 恰好两半）。

⇒ ①+②+③ 是「让 c6 **真的进得来**」，④+⑤ 是「进来之后**跑得动**」。拆开任何一条，
   臂在判题机上要么不跑（①②③），要么跑了等于白跑（④⑤），所以必须同一包。

用法：python -B build\v2290_cap4k.py
"""
import hashlib
import io
import os
import shutil
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2289-c6-xstrip')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2290-c6xst-cap4k')
KREL = os.path.join('op_kernel', 'radius.cpp')
SRC_MD5 = '8a4e5eb4972873eb87a041536362dea1'   # T94 提交件（lead 改过的 v2289）
BUDGET = 386000                                # 4 文件合计上限（lead 定的安全线）

# ---- 行级拼接（0 基索引；先断言边界行原文，再改；从下往上做以保索引）----

# L4195 的 probe 死门 → 换成注释（root cause 记录，代码同效果 = 删门）
PROBE_NEW = [
    '    // [v2290 · 根因] 旧门 `if (a.probe) { return false; }` 在这里**恒真**：',
    '    //   SetTiling L6085 判 `probe = !gate322`，gate322 要求 `bx>1 || by>1`',
    '    //   ⇒ 所有 !seg 形状（c6 就在其中）probe == true ⇒ 臂每次都在这里 return false，',
    '    //   三连平发测到的都是同一段死码。probe 在 !seg 下是死开关（L6085 注释 + L211',
    '    //   `v313 = probe && (xbe > xb)`，!seg ⇒ xbe == xb ⇒ 恒 false）⇒ 本臂既然要求',
    '    //   `!seg`，这道门没有语义，直接删掉。',
]

BATCH_NEW = '''    // ---- [v2290] 查询分批：每批 <=256 条独立分桶/建窗/扫描，对任意 nq 通吃 ----
    //   旧版 `if (nq <= 256)` 在 nq 大时把整段关掉（并且 nq 一旦大，整臂退化成窗口全扫）；
    //   现在外层按 256 条切批，单批内仍是标量计数排序（M = ceil(sqrt(bnq))，桶数封 8：
    //   窗宽 = 1/M + 2r/L 由 2r/L 主导，桶再多只加建窗税）。
    const int32_t nq = (int32_t)(qb1 - qb0);
    float mn = 1e30f;                            // 点 x 范围只与点集有关 ⇒ 提到批外算一次
    float mx = -1e30f;
    {
        int32_t stp = n / 64;
        if (stp < 1) { stp = 1; }
        for (int32_t i = 0; i < n; i += stp) {
            const float v = px.GetValue((uint32_t)i);
            if (v < mn) { mn = v; }
            if (v > mx) { mx = v; }
        }
    }
    const float sp = mx - mn;
    for (int32_t qb = 0; qb < nq; qb += 256) {
    const int32_t bnq = (nq - qb) > 256 ? 256 : (nq - qb);
    int32_t nb = 1;
    float xlo = 0.0f;
    float xsc = 0.0f;
    bool useB = false;
    if (sp > 0.0f && bnq > 0) {
        int32_t m2 = 1;
        while (m2 * m2 < bnq) { ++m2; }
        nb = m2 < 2 ? 2 : (m2 > 8 ? 8 : m2);
        xlo = mn;
        xsc = (float)nb / sp;
        useB = true;
    }
    if (useB) {
        for (int32_t i = 0; i < bnq; ++i) {
            const int64_t qq3 = qb0 + qb + i;
            qxs.SetValue((uint32_t)i, qgp[qq3 * 2]);
            qys.SetValue((uint32_t)i, qgp[qq3 * 2 + 1]);
        }
        for (int32_t b = 0; b < nb; ++b) { cbt.SetValue((uint32_t)b, 0); }
        for (int32_t i = 0; i < bnq; ++i) {
            int32_t b = (int32_t)((qxs.GetValue((uint32_t)i) - xlo) * xsc);
            b = b < 0 ? 0 : (b >= nb ? nb - 1 : b);
            bkt.SetValue((uint32_t)i, b);
            cbt.SetValue((uint32_t)b, cbt.GetValue((uint32_t)b) + 1);
        }
        int32_t acc = 0;
        for (int32_t b = 0; b < nb; ++b) {
            const int32_t c = cbt.GetValue((uint32_t)b);
            cbt.SetValue((uint32_t)b, acc);
            acc += c;
        }
        for (int32_t i = 0; i < bnq; ++i) {
            const int32_t b = bkt.GetValue((uint32_t)i);
            const int32_t p2 = cbt.GetValue((uint32_t)b);
            qrd.SetValue((uint32_t)p2, i);
            cbt.SetValue((uint32_t)b, p2 + 1);
        }
        PipeBarrier<PIPE_ALL>();
    }'''.split('\n')

RUNRANGE_CALL = [
    '    // [v2290] 通吃入口：不论 host 把 c6 判进哪一档 tiling key（SMALL_US × USE_CSR 四种组合），',
    '    //   本臂都先试一次，并用**显式传进来的内核区间**（接缝支的 s0/s1 与 a.q0 不同）。',
    '    //   臂内门 `n<=8192 && !seg && k<=64 && D==2 && !fp16` 已排除 c1/c2/c3/c7/c8',
    '    //   （D=3 / seg / fp16）与 c4/c5（n>=16384）⇒ 对其它 7 格零影响。',
    '    if constexpr (DD == 2 && !FP16) {',
    '        if (RadiusC6XStrip(a, qs0, qs1)) { return; }',
    '    }',
]

DECL = [
    '// ===== [v2290] 臂的前置声明（定义在 L4189 之后；RunRange 在其上方调用它）=====',
    '__aicore__ inline bool RadiusC6XStrip(const RadiusCoreArgs &a, int64_t qb0, int64_t qb1);',
    '',
]

CSR_CALL = [
    '        // [v2290] 入口②：这里 `a.q0/a.q1` **还没被赋值**（全文件只在 L6160/L6221/L6404 赋值，',
    '        //   都在本次调用之后）⇒ 必须按 m*bid/bn 就地重算本核区间，不能读 a.q0/a.q1。',
    '        const int64_t cq0 = (a.bn > 0) ? (a.m * a.bid / a.bn) : 0;',
    '        const int64_t cq1 = (a.bn > 0) ? (a.m * (a.bid + 1) / a.bn) : 0;',
    '        if (RadiusC6XStrip(a, cq0, cq1)) { return true; }',
]


def md5(b):
    return hashlib.md5(b).hexdigest()


def main():
    src_k = os.path.join(SRC, KREL)
    raw = open(src_k, 'rb').read()
    got = md5(raw)
    assert got == SRC_MD5, 'v2289 提交件 md5 变了: %s' % got
    txt = raw.decode('utf-8')
    assert '\r' not in txt, 'v2289 源里有 CR'
    L = txt.split('\n')

    def at(n, expect, startswith=False):
        got = L[n - 1]
        ok = got.startswith(expect) if startswith else (got == expect)
        assert ok, 'L%d 边界不符:\n  期望 %r\n  实得 %r' % (n, expect, got)

    # ---- 边界断言（行号来自 md5 钉死的 v2289）----
    at(3468, 'template <int DD, bool FP16, bool SMALL_US = false, bool USE_CSR = false>')
    at(3471, '#ifdef RADIUS_HAVE_VEC')
    at(3472, '    if constexpr (SMALL_US) {')
    at(4189, '__aicore__ inline bool RadiusC6XStrip(const RadiusCoreArgs &a) {')
    at(4195, '    if (a.probe) { return false; }')
    at(4196, '    if (a.q1 <= a.q0) { return true; }')
    at(4267, '    // ---- 查询分桶（标量计数排序；M = ceil(sqrt(nq))，c6 的 nq≈102 ⇒ M=11）----')
    at(4268, '    const int32_t nq = (int32_t)(a.q1 - a.q0);')
    at(4293, '    if (useB) {')
    at(4318, '        PipeBarrier<PIPE_ALL>();')
    at(4319, '    }')
    at(4322, '    for (int32_t b = 0; b < nb; ++b) {')
    at(4323, '        int32_t gn = nq;')
    at(4328, '            gn = (b == nb - 1) ? (nq - qf) : cb;')
    at(4403, '            const int64_t qq = a.q0 + i2;')
    at(4475, '        }')
    at(4476, '    }')
    at(4477, '    PipeBarrier<PIPE_ALL>();')
    at(4478, '    return true;')
    at(4479, '}')
    at(4484, '        if (RadiusC6XStrip(a)) { return true; }')

    # ---- 从下往上改 ----
    # (1) L4484 CSR 调用点
    L[4483:4484] = CSR_CALL
    # (2) L4476 之后补批循环的右括号（在 L4477 前插一行）
    L[4476:4476] = ['    }                                       // for (qb) 批次循环']
    # (3) L4403 查询号加批偏移
    L[4402] = '            const int64_t qq = qb0 + qb + i2;'
    # (4) L4328 / L4323 用 bnq
    L[4327] = '            gn = (b == nb - 1) ? (bnq - qf) : cb;'
    L[4322] = '        int32_t gn = bnq;'
    # (5) L4267..L4319 整段换成"分批 + 分桶"新块
    L[4266:4319] = BATCH_NEW
    # (6) L4196 / L4195
    L[4195] = '    if (qb1 <= qb0) { return true; }'
    L[4194:4195] = PROBE_NEW
    # (7) L4189 签名
    L[4188] = '__aicore__ inline bool RadiusC6XStrip(const RadiusCoreArgs &a, int64_t qb0, int64_t qb1) {'
    # (8) L3471 之后插 RunRange 调用
    L[3471:3471] = RUNRANGE_CALL
    # (9) L3468 之前插前置声明
    L[3467:3467] = DECL

    txt = '\n'.join(L)

    # ---- 窗口容量 2048 → 4096（嫌疑 B）----
    CAP = [
        ('    LocalTensor<int32_t> hi2(TPosition::VECCALC, 117248, 2176);   // 候选偏移\n',
         '    LocalTensor<int32_t> hi2(TPosition::VECCALC, 161536, 4352);   // [v2290] 候选偏移 cap 4096\n'),
        ('    LocalTensor<int32_t> cbf(TPosition::VECCALC, 74240,  8192);   // 候选 x=cf[0] y=cf[2048]\n',
         '    LocalTensor<int32_t> cbf(TPosition::VECCALC, 74240,  8192);   // [v2290] 候选 x=cf[0] y=cf[4096]\n'),
        ('    // ---- UB（绝对偏移，全部 32 B 对齐；峰值 161 024 B）----\n',
         '    // ---- UB（全部 32 B 对齐；峰值 178 944 B）+ [v2290 hi2 扩到 4352] ----\n'),
        ('                if (ap + cn8 > 2048) { ovf = true; break; }   // 窗超 2048 ⇒ 整桶退回全扫\n',
         '                if (ap + cn8 > 4096) { ovf = true; break; }   // [v2290] 窗超 4096 ⇒ 整桶退回全扫\n'),
        ('                    Gather(cf[2048], py, hi2.template ReinterpretCast<uint32_t>(), 0u, (uint32_t)ap);\n',
         '                    Gather(cf[4096], py, hi2.template ReinterpretCast<uint32_t>(), 0u, (uint32_t)ap);\n'),
        ('                    cf.SetValue((uint32_t)(2048 + t), -1e30f);\n',
         '                    cf.SetValue((uint32_t)(4096 + t), -1e30f);\n'),
        ('            if (cand) { sx = cf[0]; sy = cf[2048]; gs = hi2; b4 = 0; }\n',
         '            if (cand) { sx = cf[0]; sy = cf[4096]; gs = hi2; b4 = 0; }\n'),
        # ★ 提前暴露的**真 bug**：候选路径的偏移表 `gs = hi2` 是**全局**表，而距离扫描体按 2048
        #   分块只切了坐标平面（`sx[st]`），掩码取到的位置 t 却仍去读 `hi2[t]` ⇒ 第 2 块起
        #   j 环环错位（cap 2048 时 ap<=2048 ⇒ 永远只有第 1 块 ⇒ 该 bug 一直休眠）。
        ('                uint64_t rsv = 0;\n'
         '                GatherMask(hb, gs, mk.template ReinterpretCast<uint32_t>(), true, (uint32_t)lenp,\n',
         '                LocalTensor<int32_t> gg = gs;                     // [v2290] 偏移表随块切片\n'
         '                if (cand && st > 0) { gg = hi2[(uint32_t)st]; }\n'
         '                uint64_t rsv = 0;\n'
         '                GatherMask(hb, gg, mk.template ReinterpretCast<uint32_t>(), true, (uint32_t)lenp,\n'),
    ]
    for old, new in CAP:
        n = txt.count(old)
        assert n == 1, 'CAP 锚点命中 %d: %r' % (n, old[:70])
        txt = txt.replace(old, new)
    assert 'cf[2048]' not in txt, 'y 平面还有 2048 残留'
    assert '> 2048) { ovf' not in txt, 'ovf 阈值还有 2048 残留'

    # ---- 字节瘦身：删列 0 的纯注释行（无代码变更），从最长开始，直到进预算 ----
    L = txt.split('\n')
    others = 0
    for rel in ('op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        others += os.path.getsize(os.path.join(SRC, rel.replace('/', os.sep)))
    others += len(txt.encode('utf-8')) * 0     # 占位，下面重算
    body = len(txt.encode('utf-8'))
    need = body + others - BUDGET
    cand = []
    for i, l in enumerate(L):
        if i < 40:
            continue
        if not l.startswith('//') or 'v2290' in l or len(l) < 40:
            continue
        if L[i - 1].rstrip().endswith('\\'):
            continue
        cand.append((len(l) + 1, i))
    cand.sort(reverse=True)
    drop = []
    saved = 0
    for sz, i in cand:
        if saved >= need:
            break
        drop.append(i)
        saved += sz
    assert saved >= need, '注释瘦身不够：仍需 %d B，只能删 %d B' % (need, saved)
    for i in sorted(drop, reverse=True):
        del L[i]
    txt = '\n'.join(L)
    if '\r' in txt:
        raise SystemExit('出现 CR')

    # ---- 落盘 ----
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    out = os.path.join(DST, KREL)
    data = txt.encode('utf-8')
    assert data.count(b'\r\n') == 0
    with io.open(out, 'wb') as f:
        f.write(data)

    for rel in ('op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        a = md5(open(os.path.join(SRC, rel.replace('/', os.sep)), 'rb').read())
        b = md5(open(os.path.join(DST, rel.replace('/', os.sep)), 'rb').read())
        assert a == b, rel
        print('  %-28s md5 %s (不变)' % (rel, a))
    print('kernel: %d B -> %d B, md5 %s' % (len(raw), len(data), md5(data)))
    print('瘦身：删列 0 纯注释 %d 行 / %d B' % (len(drop), saved))
    tot = 0
    for rel in ('op_kernel/radius.cpp', 'op_host/radius.cpp', 'op_kernel/radius_tiling.h',
                'op_kernel/tiling_key_radius.h'):
        sz = os.path.getsize(os.path.join(DST, rel.replace('/', os.sep)))
        tot += sz
        print('  %-28s %7d B' % (rel, sz))
    print('4 文件合计 %d B（上限 %d）%s' % (tot, BUDGET, 'OK' if tot <= BUDGET else '超了'))
    print('生成: %s' % DST)
    return 0


if __name__ == '__main__':
    sys.exit(main())
