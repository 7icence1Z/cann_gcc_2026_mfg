import io

P = r'ops\radius\v2157-c6-csr-optc\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()

HELP = '''// ===== [v2157 · KEYFIX2] 单行 int64 落盘（任意字节相位、任意长度）=====
//   为什么需要它：`kW` 档（`k % 8 != 0`）行宽 `kk*8` 不是 32 B 整倍数，而**行号是全局查询 id**
//   （`u.qif` 是「排序位置 -> id」置换，散列），所以既不能"按位置连续批量写"，也不能
//   "逐行 DMA"（基址 `a.o1 + qi*kk*8` 的相位随 `qi` 变）。真机法则（FACTS §12.26 规则 1）：
//   `DataCopyPad` 的**基址与长度都必须是 32 B 整倍数**；标量 GM 存不受此约束（AGENTS §4 第 1 条）。
//   ⇒ 相位为 0 时走 DMA 前缀 `_hd = (n*8) & ~31` 字节，其余 `n - _hd`（<= 7）个 int64 走标量存；
//     相位非 0 时整行标量（`kk <= 63` ⇒ 至多 63 次标量存，仍远快于整包回退）。
//   探针一致性：DMA 分支必过 `RPAD`（`off%32==0 && len%32==0`），标量分支不过 DMA ⇒ 不产生 24 号读数。
__aicore__ inline void RadiusRow64Out(GlobalTensor<int64_t> gt, __gm__ int64_t *gp, int64_t off,
                                      const LocalTensor<int64_t> &src, int32_t n) {
    const int32_t ph = (int32_t)((((uint64_t)gp + (uint64_t)off * 8ull) & 31ull) >> 3);
    int32_t hd = 0;
    if (ph == 0) { hd = ((n * 8) & ~31) >> 3; }
    if (hd > 0) {
        RPAD(off * 8, (int64_t)hd * 8);
        DataCopyPad(gt[(uint32_t)off], src, {1u, (uint32_t)(hd * 8), 0u, 0u, 0u});
        SetFlag<HardEvent::MTE3_V>(0);
        WaitFlag<HardEvent::MTE3_V>(0);
    }
    if (hd < n) {
        SetFlag<HardEvent::V_S>(0);
        WaitFlag<HardEvent::V_S>(0);
        for (int32_t e = hd; e < n; ++e) {
            gp[off + (int64_t)e] = (int64_t)(int32_t)src.GetValue((uint32_t)e);
        }
        SetFlag<HardEvent::S_V>(0);
        WaitFlag<HardEvent::S_V>(0);
    }
}

'''

mark = 'template <int DD, bool FP16, class SyncFn>\n__aicore__ __attribute__((noinline)) bool RadiusGlobalCSR'
i = s.find(mark)
assert i > 0, 'RadiusGlobalCSR def not found'
s = s[:i] + HELP + s[i:]

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('ok bytes', len(s.encode('utf-8')))
