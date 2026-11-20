# -*- coding: utf-8 -*-
# =====================================================================
# [2dtile] 从 build/research/fp16gate/shim_fp16.h（另一个 agent 的整文件编译桩）
#   派生本目录私有的 shim2dt.h。**只加两件事**，不改任何已有语义：
#
#   ① 三个计数器（只读、只影响 stderr 统计，不影响任何输出值）：
#        g_n_dc    DataCopy 搬进来的元素数（⇒ 等价于 MTE2 字节流量 / 4）
#        g_n_get   标量单元对 UB 的 GetValue 次数（标量臂的单价来源）
#        g_n_vec   向量指令调用次数（Duplicate/Adds/Mul/Add/Muls/Maxs/Mins/Sub）
#      为什么要它们：本机没有 Ascend 硬件，µs 只能预登记不能测；能测的是**结构性工作量**
#      （流量 / 标量读 / 向量指令）⇒ NOTES §6 用这三张计数表证明"分块真的生效了"。
#
#   ② 两个编译期开关，用来证明门控的**双假设 OR**两个假设各自都够用：
#        GATE_A_OFF=1  让「计数形态 uint64_t(64)」那一路不落盘（模拟 A 假设为假）
#        GATE_B_OFF=1  让「位型数组 uint64_t[2]」那一路不落盘（模拟 B 假设为假）
#      正确性要求：三份（都开 / 只 A / 只 B）在 LAND=2 与 LAND=8 下都与基线逐字节相同。
#
# 用法：python -B build/research/2dtile/mk_shim.py   （生成 shim2dt.h，打印 md5）
# =====================================================================
import hashlib
import io
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
SRC = os.path.join(ROOT, 'build', 'research', 'fp16gate', 'shim_fp16.h')
DST = os.path.join(HERE, 'shim2dt.h')

HEADER = '''// =====================================================================
// [2dtile] AscendC 向量 API 桩 —— **本目录私有副本**（由 mk_shim.py 生成，勿手改）
//
// 来源：build/research/fp16gate/shim_fp16.h（md5 %s）
//       ← 来源 build/vec_shim.h（另一个 agent 的整文件编译桩）
// 相对来源的唯一改动（mk_shim.py 里逐条有断言）：
//   ① 三个只读计数器 g_n_dc / g_n_get / g_n_vec（证明分块生效，不影响输出）
//   ② 两个开关 GATE_A_OFF / GATE_B_OFF（证明门控双假设 OR 的任一腿都够）
//
// ⚠️ 桩只保证"算法逻辑对不对"，**不保证真机 API 名字/语义一定对**。
//    （fp16gate/SBOM 已核：Gather 的 srcOffset/srcBaseAddr 是字节域、DataCopy calCount 按 32 B 截断、
//      WholeReduceMax 两种 mask 形态与两种落点都在这份桩里有开关。）
// =====================================================================
'''

COUNTERS = '''
// [2dtile] ① 结构性工作计数器（只在本地桩里有，真机上不存在）
static long long g_n_dc  = 0;   // DataCopy 元素数（GM->UB）
static long long g_n_put = 0;   // DataCopy 元素数（UB->GM），本内核不用，留作对照
static long long g_n_get = 0;   // 标量 GetValue（读 UB）
static long long g_n_set = 0;   // 标量 SetValue（写 UB）
static long long g_n_vec = 0;   // 向量指令调用次数
'''


def once(text, old, new, tag):
    assert text.count(old) == 1, '模式 %s 出现 %d 次（应为 1）' % (tag, text.count(old))
    return text.replace(old, new)


def main():
    with io.open(SRC, 'r', encoding='utf-8', newline='') as f:
        s = f.read().replace('\r\n', '\n')
    md5 = hashlib.md5(s.encode('utf-8')).hexdigest().upper()
    out = HEADER % md5 + s

    # 计数器声明：必须早于 LocalTensor（GetValue 在里面用）
    out = once(out, 'static unsigned char g_vec_ub[192 * 1024] __attribute__((aligned(32)));',
               'static unsigned char g_vec_ub[192 * 1024] __attribute__((aligned(32)));\n' + COUNTERS,
               'ub-decl')
    # GetValue / SetValue 计数
    out = once(out, '    T GetValue(uint32_t i) const { return p[i]; }',
               '    T GetValue(uint32_t i) const { ++g_n_get; return p[i]; }', 'getvalue')
    out = once(out, '    void SetValue(uint32_t i, T v) { p[i] = v; }',
               '    void SetValue(uint32_t i, T v) { ++g_n_set; p[i] = v; }', 'setvalue')

    # DataCopy(GM->UB) 计数（只计这一条重载）
    out = once(out,
               'inline void DataCopy(LocalTensor<T> dst, const GlobalTensor<T> &src, uint32_t count) {\n'
               '    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i];',
               'inline void DataCopy(LocalTensor<T> dst, const GlobalTensor<T> &src, uint32_t count) {\n'
               '    g_n_dc += (long long)count;\n'
               '    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i];',
               'datacopy-gm')

    # 向量指令计数（逐元素算术 + Duplicate）
    for sig in ['inline void Duplicate(LocalTensor<T> dst, T v, uint32_t count) {',
                'inline void Adds(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) {',
                'inline void Muls(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) {',
                'inline void Maxs(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) {',
                'inline void Mins(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) {',
                'inline void Add(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b, uint32_t count) {',
                'inline void Sub(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b, uint32_t count) {',
                'inline void Mul(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b, uint32_t count) {']:
        out = once(out, sig, sig + ' ++g_n_vec;', 'vec:' + sig[11:30])

    # ② 两路 gate 各自的开关
    out = once(out,
               '        dst.p[(uint32_t)r * (uint32_t)FPGATE_LAND] = (T)m;\n'
               '        ++g_wrm_calls[1];',
               '        dst.p[(uint32_t)r * (uint32_t)FPGATE_LAND] = (T)m;\n'
               '        ++g_wrm_calls[1];',
               'noop-b')
    # A 组（计数形态）：
    out = once(out,
               '        dst.p[(uint32_t)r * (uint32_t)FPGATE_LAND] = (T)m;\n'
               '        ++g_wrm_calls[0];',
               '#ifndef GATE_A_OFF\n'
               '        dst.p[(uint32_t)r * (uint32_t)FPGATE_LAND] = (T)m;\n'
               '#endif\n'
               '        ++g_wrm_calls[0];',
               'gate-a-off')
    # B 组（位型数组）：
    out = once(out,
               '        dst.p[(uint32_t)r * (uint32_t)FPGATE_LAND] = (T)m;\n'
               '        ++g_wrm_calls[1];',
               '#ifndef GATE_B_OFF\n'
               '        dst.p[(uint32_t)r * (uint32_t)FPGATE_LAND] = (T)m;\n'
               '#endif\n'
               '        ++g_wrm_calls[1];',
               'gate-b-off')

    with io.open(DST, 'w', encoding='utf-8', newline='\n') as f:
        f.write(out)
    print('wrote %s' % DST)
    print('source shim_fp16.h md5 = %s' % md5)
    print('shim2dt.h md5          = %s' % hashlib.md5(out.encode('utf-8')).hexdigest().upper())
    print('bytes = %d  crlf = %d' % (len(out.encode('utf-8')), out.count('\r\n')))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
