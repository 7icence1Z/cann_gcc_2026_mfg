# -*- coding: utf-8 -*-
"""生成 `ops/radius/v2173-c6-bisect/`：从 `v2172-c6-csr-kw-fix` 复制 4 个上传文件，
**只改** `RadiusRow64Out` 的函数体（删掉 DMA 前缀，整行标量落盘）。
用法：python -X utf8 -B build/v2173_mkpkg.py

⚠️ **本脚本只是首轮生产记录，重跑会覆盖成品包**：`RadiusRow64Out` 的注释在首轮之后被人工修正过
两处（"两条 HARDEN 都被否" → 分行说明 HARDEN-1 只在 `kk8 ∈ {40,48,56}` 时才是活代码）。
重跑本脚本会把那两处改回旧文本 ⇒ 成品包 md5 退回 `40181d58f3b9`。
**现行成品 = md5 `4fdbbaff301f`（326982 B，4 文件合计 356382 B）**，即当前工作区里那一份；
除注释外两者逐字节相同。要重新生成，请先改正下面的 `NEW_BODY` 文本。
"""
import hashlib
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2172-c6-csr-kw-fix')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2173-c6-bisect')
FILES = [('op_kernel', 'radius.cpp'), ('op_kernel', 'radius_tiling.h'),
         ('op_kernel', 'tiling_key_radius.h'), ('op_host', 'radius.cpp')]


def rd(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read()


def wr(p, s):
    d = os.path.dirname(p)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


def md5(b):
    return hashlib.md5(b).hexdigest()[:12]


# --------------------------------------------------------------------------- 1. copy
_CUR = os.path.join(DST, 'op_kernel', 'radius.cpp')
if os.path.isfile(_CUR) and md5(open(_CUR, 'rb').read()) != 'a1eaa959f969':
    raise SystemExit('拒绝重跑：%s 已存在且 md5 != 父包（现行成品是 4fdbbaff301f）。'
                     '重跑会覆盖成品包（注释会被改回旧文本）。'
                     '确实要重跑就先手工挪走该文件。' % _CUR)
for sub, name in FILES:
    raw = open(os.path.join(SRC, sub, name), 'rb').read()
    assert raw.count(b'\r\n') == 0, '%s/%s has CRLF' % (sub, name)
    dst = os.path.join(DST, sub, name)
    d = os.path.dirname(dst)
    if not os.path.isdir(d):
        os.makedirs(d)
    open(dst, 'wb').write(raw)

# --------------------------------------------------------------------------- 2. patch
K = os.path.join(DST, 'op_kernel', 'radius.cpp')
txt = rd(K)

OLD = '''__aicore__ inline void RadiusRow64Out(GlobalTensor<int64_t> gt, __gm__ int64_t *gp, int64_t off,
                                      const LocalTensor<int64_t> &src,
                                      const LocalTensor<int32_t> &src32, int32_t n) {
    const int32_t ph = (int32_t)((((uint64_t)gp + (uint64_t)off * 8ull) & 31ull) >> 3);
    int32_t hd = 0;
    if (ph == 0) { hd = ((n * 8) & ~31) >> 3; }
    if (hd > 0) {
        RPAD(off * 8, (int64_t)hd * 8);
        DataCopyPad(gt[(uint32_t)off], src, {1u, (uint32_t)(hd * 8), 0u, 0u, 0u});
        //   [v2172] 同一行内既有 DMA 前缀又有标量尾时，两者**共用同一个 32 B 块**
        //   （`ph == 0` ⇒ 行首已 32 B 对齐，尾部 `[off+hd, off+n)` 落回同一 cacheline）⇒
        //   必须等 MTE3 把 `[off, off+hd)` 落完再让标量存写尾部，否则是同址/同线写冲突。
        //   成本：只在 `ph == 0`（1/4 行）且 `kk % 4 != 0` 时触发，全核合计 ≪ 1 µs。
        if (hd < n) { PipeBarrier<PIPE_ALL>(); }
    }
    for (int32_t e = hd; e < n; ++e) {
        gp[off + (int64_t)e] = (int64_t)src32.GetValue((uint32_t)e);
    }
}'''

NEW = '''__aicore__ inline void RadiusRow64Out(GlobalTensor<int64_t> gt, __gm__ int64_t *gp, int64_t off,
                                      const LocalTensor<int64_t> &src,
                                      const LocalTensor<int32_t> &src32, int32_t n) {
    //   [v2173 · 唯一变量] 整行**纯标量**落盘：DMA 前缀（`RPAD` + `DataCopyPad` + 其后的
    //   `PIPE_ALL` 等待）整段删除，`e` 从 0 起一律 `gp[off + e] = src32[e]`。
    //   为什么这是唯一的判别变量（详见 build/v2173_c6_bisect/DESIGN.md §a/§c）：
    //     · `kW` 表面（v2157 判题上从未执行过）里，只有本函数触碰「DMA 基址/长度 32 B 法则」
    //       这条**本地 hostsim 结构性看不见**的硬件规则（AGENTS §4 第 1 条、§0.5 第 5 条）；
    //     · 其余 `kW` 专有位置（`pCN[qi]`、`qsMin`、`Gather` 基址、`u.qif` 取 id）都是标量/向量
    //       算术，地址由 `qif ∈ [0, m)` 界住，本地 40 线程模型能判 —— 两条 v2172 加固（HARDEN-1/2）
    //       都已被判题读数否掉 ⇒ DMA 是"规则类"嫌疑里剩下的那一个。
    //     · 语义**不变**：行号 `off`、行宽 `n = kk`、数据源 `src32`（`Cast` 的源）逐字未动，
    //       只换落盘机制 ⇒ 若判题 Pass，则本包同时是「kW 档正确的 CSR 写回」。
    //   代价：每面 `m*kk` 次标量 int64 存（两面共 `2*m*kk`），真机 ≈24 cycle/次（FACTS §0.7-5）
    //   ⇒ c6 口径 `m*k >= 65536` 时全核合计 ≤ 2*163840*63 = 2.06e7 次（最坏 ≈0.3 s），
    //   本包**不指望速度**，只取它的 Pass/RE 信息。
    (void)gt; (void)src;      // 两个形参只为让 5 个调用点逐字不变
    for (int32_t e = 0; e < n; ++e) {
        gp[off + (int64_t)e] = (int64_t)src32.GetValue((uint32_t)e);
    }
}'''

n = txt.count(OLD)
assert n == 1, 'anchor count=%d' % n
txt = txt.replace(OLD, NEW)

ANCH = '//   从而彻底避开 `LocalTensor<int64_t>::GetValue` 的历史风险面。'
assert txt.count(ANCH) == 1
txt = txt.replace(ANCH, ANCH + '''
//   [v2173 · 唯一变量] 本函数**再降一级**：连相位 0 时的 DMA 前缀也不要了（见函数体内注）。
//   v2172 判题 c6 仍是 `ACL error 507015` ⇒ HARDEN-1（`rowB % 8`）与 HARDEN-2（去 flag id 复用）
//   两条假设都被读数否掉；剩下的「规则类」嫌疑里只有这里的 `DataCopyPad` 没被单独验过。''')

wr(K, txt)
raw = open(K, 'rb').read()
assert raw.count(b'\r\n') == 0
assert b'\x00' not in raw

# --------------------------------------------------------------------------- 3. report
print('%-42s %8s  %s' % ('file', 'bytes', 'md5[:12]'))
tot = 0
for sub, name in FILES:
    p = os.path.join(DST, sub, name)
    raw = open(p, 'rb').read()
    tot += len(raw)
    print('%-42s %8d  %s' % ('%s/%s' % (sub, name), len(raw), md5(raw)))
print('%-42s %8d' % ('TOTAL (red line < 390000)', tot))
print('')
print('%-42s %s' % ('v2172 kernel md5', md5(open(os.path.join(SRC, 'op_kernel', 'radius.cpp'), 'rb').read())))
print('%-42s %s' % ('v2173 kernel md5', md5(open(K, 'rb').read())))
print('%-42s %d' % ('RadiusRow64Out call sites (v2173)', open(K, 'rb').read().count(b'RadiusRow64Out(gO')))
print('%-42s %d' % ('RPAD/DataCopyPad inside helper keep', open(K, 'rb').read().count(b'RPAD(')))
