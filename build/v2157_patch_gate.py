import io

P = r'ops\radius\v2157-c6-csr-optc\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()

# ---------- ① 放开 o1 面的 64 B 门：只要求 32 B 相位（= `4 | m*k`），且 kW 档由逐行落盘兜底 ----------
OLD = '''    if (((uint64_t)a.o0 & 63u) != 0ull) { return false; }
    if (((uint64_t)a.o1 & 63u) != 0ull) { return false; }
'''
NEW = '''    if (((uint64_t)a.o0 & 63u) != 0ull) { return false; }
    //   [v2157 · KEYFIX2] `o1` 的门从 64 B 降到 **32 B 相位**，并且只对 `!kW` 档要求：
    //   继承来的 `(a.o1 & 63) == 0` 等价于 `8 | m*k`（`a.o1 = a.o0 + m*k` 个 int64）⇒ 把
    //   c6 里 `m*k % 8 != 0` 的形状整片挡在门外（`g3-n512 (m=21845,k=3)` 等 11 个）。
    //   真正需要的只有两件事：
    //     ① `!kW` 档按 id 逐行写 o1（`DataCopyPad(..., kk8*8)`，`kk8 % 4 == 0`）⇒ 只需
    //        `a.o1 % 32 == 0`；而 `!kW ⇒ k % 8 == 0 ⇒ 4 | k ⇒ 4 | m*k` ⇒ 该条**自动成立**
    //        （`o0 % 64 == 0` 时 `o1 % 32 == 0` 恒真）⇒ 实际上一条形状都不会因此回退；
    //     ② 查询平面/H 组可能搬进 o1 当 scratch（`qInO0 < nqA` 或 `hInO1`）⇒ 需要 32 B 对齐；
    //        `o1` 不齐时（只会是 `kW` 档）把布局钉成"全部 scratch 进 o0"即可，见下面的
    //        `o1A` / `qsMin` / `hN`。
    //   `kW` 档写 o1 走 `RadiusRow64Out`：逐行按实际字节相位决定 DMA 前缀还是标量存
    //   ⇒ 对 `o1` 的对齐**没有任何要求**（真机法则只约束 DMA 的基址/长度，标量存不受约束）。
    const bool o1A = (((uint64_t)a.o1 & 31ull) == 0ull);
'''
assert s.count(OLD) == 1
s = s.replace(OLD, NEW)

# ---------- ② 布局搜索：o1 不齐时禁止任何 scratch 进 o1 ----------
OLD2 = '''                const int32_t hN = f16s ? 1 : 2;              // fp16 档必须 H 搬 o1（父包不变）'''
NEW2 = '''                //   [v2157 · KEYFIX2] `o1` 相位不齐（只可能发生在 `kW` 档）时，H 组与查询平面
                //   一律留在 o0；`f16s ⇒ !kW ⇒ o1A` 恒成立，两条约束不冲突。
                const int32_t hN = (f16s || !o1A) ? 1 : 2;     // fp16 档必须 H 搬 o1（父包不变）'''
assert s.count(OLD2) == 1
s = s.replace(OLD2, NEW2)

OLD3 = '''                    const int32_t qsMin = kW ? 0 : (int32_t)nqA;'''
NEW3 = '''                    const int32_t qsMin = (kW && o1A) ? 0 : (int32_t)nqA;'''
assert s.count(OLD3) == 1
s = s.replace(OLD3, NEW3)

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('ok bytes', len(s.encode('utf-8')))
