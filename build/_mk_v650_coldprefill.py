# -*- coding: utf-8 -*-
"""v650-coldprefill：v648（纪录 32.61）+ v649 的整段铺底，但把铺底整套抽成 `noinline` 冷函数。

唯一变量（相对 v649）= **代码位置**：机制内容、窗口长度、事件 id、守卫逐字相同，
只是从热循环里搬到文件作用域的一个 `__attribute__((noinline))` 函数。

假设（被 v649 读数逼出来的）：v649 让 c1/c2/c7/c8 齐慢 0.62~0.75 µs，而那 2 498 B 新代码
**不在它们的执行路径上** ⇒ 税不是 I-cache 也不是分支，而是**整个函数的寄存器分配/调度被改坏**。
若假设成立，noinline 隔离后：ms 三格保住 v649 的收益（c4 −0.7% / c5 −0.2% / c6 −2.8%），
µs 四格回到 v648 的水平。若读数仍带 +0.6 µs 的税 ⇒ 假设错，铺底整族当夜关死。
"""
import io, hashlib, shutil, os

SRC = r"ops\radius\v648-finegate"
DST = r"ops\radius\v650-coldprefill"
OLD = "3C07DBB271F83C47E8C01EF950782F44"
if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
os.remove(os.path.join(DST, "NOTES.md"))
K = os.path.join(DST, r"op_kernel\radius.cpp")
kb = io.open(K, "rb").read()
assert hashlib.md5(kb).hexdigest().upper() == OLD
s = io.open(K, encoding="utf-8", newline="").read()
assert "\r" not in s

# ---------- ① 冷函数：插在 `RadiusGridScan` 定义之前 ----------
ANCHOR = "// [v361] `FP16` 是编译期常量"
assert s.count(ANCHOR) == 1
COLD = '''// ===== [v650 · 唯一变量] 整段铺底搬进 noinline 冷函数 =====
//   动机（v649 读数）：那 2 498 B 新代码不在 c1/c2/c7/c8 的执行路径上，却让它们各慢 0.62~0.75 µs
//   ⇒ 税的来源是**整个 `RadiusGridScan` 的寄存器分配/指令调度被改坏**，不是 I-cache、不是分支。
//   把整套搬到文件作用域并禁止内联：热路径只留一次 call（`bf` 为假时连 call 都没有）。
//   ⚠️ 若编译器无视 `noinline`，本包等价于 v649（读数会复现 +0.6 µs 的税）——这正是本包的反证条件。
__aicore__ __attribute__((noinline)) void RadiusBulkPrefill(
        LocalTensor<int64_t> w0, LocalTensor<int64_t> w1,
        __gm__ int64_t *o0, __gm__ int64_t *o1,
        uint32_t oW0, uint32_t oW1, int64_t sbase, int64_t nslot, uint32_t wslot) {
    GlobalTensor<int64_t> fw0;
    GlobalTensor<int64_t> fw1;
    fw0.SetGlobalBuffer(o0);
    fw1.SetGlobalBuffer(o1);
    LocalTensor<int32_t> w0v = w0.ReinterpretCast<int32_t>();
    LocalTensor<int32_t> w1v = w1.ReinterpretCast<int32_t>();
    for (int64_t f = 0; f < nslot; f += (int64_t)wslot) {
        const int64_t rem = nslot - f;
        const int64_t len = (rem < (int64_t)wslot) ? rem : (int64_t)wslot;
        Duplicate(w0v, (int32_t)-1, (uint32_t)(2 * len));
        Duplicate(w1v, (int32_t)-1, (uint32_t)(2 * len));
        SetFlag<HardEvent::V_S>(0);
        WaitFlag<HardEvent::V_S>(0);
        SetFlag<HardEvent::S_MTE3>(0);
        WaitFlag<HardEvent::S_MTE3>(0);
        DataCopyExtParams cp;
        cp.blockCount = (uint16_t)1u;
        cp.blockLen   = (uint32_t)(len * 8);
        cp.srcStride  = 0u;
        cp.dstStride  = 0u;
        cp.rsv        = 0u;
        LocalTensor<int64_t> v0(TPosition::VECCALC, oW0, (uint32_t)len);
        LocalTensor<int64_t> v1(TPosition::VECCALC, oW1, (uint32_t)len);
        DataCopyPad(fw0[sbase + f], v0, cp);
        DataCopyPad(fw1[sbase + f], v1, cp);
        SetFlag<HardEvent::MTE3_S>(0);
        WaitFlag<HardEvent::MTE3_S>(0);
    }
}

'''
s = s.replace(ANCHOR, COLD + ANCHOR, 1)

# ---------- ② 新闸 bf（与 v649 逐字相同）----------
BS_DECL = """        RadiusGridSink sk;
        sk.u0 = LocalTensor<int64_t>(TPosition::VECCALC, oW0, (uint32_t)WSLOT);
"""
assert s.count(BS_DECL) == 1
s = s.replace(BS_DECL, """        // [v650] 整段铺底闸（与 `bs` 解耦；条件与 v649 逐字相同）
        const bool bf = wOK && (a0 <= sbase) && (b0 >= sbase + nslot) &&
                        (a1 <= sbase) && (b1 >= sbase + nslot) && (((sbase * 8) & 31) == 0) &&
                        (((nslot * 8) & 31) == 0) &&
                        ((reinterpret_cast<uint64_t>(a.o0) & 31u) == 0);
""" + BS_DECL)

# ---------- ③ chunk 头：bs 之后接 bf（只留一次 call）----------
HEAD_END = """            SetFlag<HardEvent::V_S>(0);   // 铺底（向量写 UB）-> 下面逐槽标量写命中槽
            WaitFlag<HardEvent::V_S>(0);
        }
"""
assert s.count(HEAD_END) == 1
s = s.replace(HEAD_END, HEAD_END + """        else if (bf) {
            RadiusBulkPrefill(sk.u0, sk.u1, a.o0, a.o1, oW0, oW1, sbase, nslot, (uint32_t)WSLOT);
        }
""")

# ---------- ④ 收尾：bf 已整段铺过 ----------
TAIL = """        if (!bs) {
            for (int64_t q = 0; q < nq; ++q) {"""
assert s.count(TAIL) == 1
s = s.replace(TAIL, """        if (!bs && !bf) {
            for (int64_t q = 0; q < nq; ++q) {""")

assert s.count("RadiusBulkPrefill") == 2
assert s.count("const bool bf = wOK") == 1
assert s.count("if (!bs && !bf) {") == 1
assert not [c for c in s if ord(c) < 0x20 and c not in "\n\t"]
io.open(K, "w", encoding="utf-8", newline="").write(s)
nb = io.open(K, "rb").read()
assert b"\r" not in nb
print("new md5 =", hashlib.md5(nb).hexdigest().upper(), len(nb), "B (%+d B vs v648)" % (len(nb) - len(kb)))
