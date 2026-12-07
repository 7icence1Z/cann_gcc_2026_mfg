# -*- coding: utf-8 -*-
"""v649-outprefill：把 `!bs` 臂的「逐槽标量写 (-1,-1)」改成「chunk 头分窗向量铺底 + DataCopyPad」。

为什么不是已闭的写端线：
- `v604-msbulk` 的机制（攒命中进 UB + 一次 `DataCopyPad`）其闸里有 `nslot <= WSLOT(4096)`，
  ms 三格 `nq*kk` 上万 ⇒ **闸恒假 ⇒ 判题机上那 0.03% 是"分支没跑"的读数**（AGENTS §8.5 那条陷阱）。
- 本包不攒命中（命中仍走标量 store，量小），只把「**空槽铺 -1**」这 `m×kk×2` 次标量 store
  换成 `Duplicate` + 分窗 `DataCopyPad`。铺底源只是 WSLOT 个常量槽 ⇒ **不需要 nq*kk 放得进 UB**。
"""
import io, hashlib, shutil, os

SRC = r"ops\radius\v647-seggate"
DST = r"ops\radius\v649-outprefill"
OLD = "96B585F59FB90F2F641065A61DB0A683"
if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
os.remove(os.path.join(DST, "NOTES.md"))
K = os.path.join(DST, r"op_kernel\radius.cpp")
kb = io.open(K, "rb").read()
assert hashlib.md5(kb).hexdigest().upper() == OLD
s = io.open(K, encoding="utf-8", newline="").read()
assert "\r" not in s

# ---------- ① 新闸 bf（与 bs 解耦）----------
BS_DECL = """        RadiusGridSink sk;
        sk.u0 = LocalTensor<int64_t>(TPosition::VECCALC, oW0, (uint32_t)WSLOT);
"""
assert s.count(BS_DECL) == 1
s = s.replace(BS_DECL, """        // ===== [v649 · 本发唯一变量] 整段铺底闸 `bf`（与 `bs` 解耦）=====
        //   `bs` 要求「本 chunk 的槽都塞进 UB（WSLOT=4096）」才攒批 ⇒ c4/c5 这种 nq*kk 上万的格子**恒假**。
        //   但「空槽铺 -1」不需要攒命中：铺底源只是 WSLOT 个常量槽，分窗 `DataCopyPad` 就能覆盖任意长区间。
        //   命中仍逐条标量 store（量小），这里只免掉 `(kk-cntq)` 次/查询的逐槽 -1 写。
        const bool bf = wOK && (a0 <= sbase) && (b0 >= sbase + nslot) &&
                        (a1 <= sbase) && (b1 >= sbase + nslot) && (((sbase * 8) & 31) == 0) &&
                        (((nslot * 8) & 31) == 0) &&
                        ((reinterpret_cast<uint64_t>(a.o0) & 31u) == 0);
""" + BS_DECL)

# ---------- ② chunk 头：bs 之外加 bf 分支 ----------
HEAD_END = """            SetFlag<HardEvent::V_S>(0);   // 铺底（向量写 UB）-> 下面逐槽标量写命中槽
            WaitFlag<HardEvent::V_S>(0);
        }
"""
assert s.count(HEAD_END) == 1
s = s.replace(HEAD_END, HEAD_END + """        else if (bf) {
            // [v649] 整段铺底：分窗 `Duplicate` + `DataCopyPad`（源缓冲复用 oW0/oW1，**不新增 UB**）
            //   事件用法逐条照抄本文件已上真机的 burst 臂（V_S -> S_MTE3 -> MTE3_S，id 都是 0）。
            GlobalTensor<int64_t> fw0;
            GlobalTensor<int64_t> fw1;
            fw0.SetGlobalBuffer(a.o0);
            fw1.SetGlobalBuffer(a.o1);
            LocalTensor<int32_t> w0v = sk.u0.ReinterpretCast<int32_t>();
            LocalTensor<int32_t> w1v = sk.u1.ReinterpretCast<int32_t>();
            for (int64_t f = 0; f < nslot; f += (int64_t)WSLOT) {
                const int64_t rem = nslot - f;
                const int64_t len = (rem < (int64_t)WSLOT) ? rem : (int64_t)WSLOT;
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
""")

# ---------- ③ 收尾：bf 已经整段铺过 ⇒ 不再逐槽填 ----------
TAIL = """        if (!bs) {
            for (int64_t q = 0; q < nq; ++q) {"""
assert s.count(TAIL) == 1
s = s.replace(TAIL, """        if (!bs && !bf) {
            for (int64_t q = 0; q < nq; ++q) {""")

assert s.count("[v649] 整段铺底") == 1
assert s.count("if (!bs && !bf) {") == 1
assert s.count("const bool bf = wOK") == 1
assert not [c for c in s if ord(c) < 0x20 and c not in "\n\t"]
io.open(K, "w", encoding="utf-8", newline="").write(s)
nb = io.open(K, "rb").read()
assert b"\r" not in nb
print("new md5 =", hashlib.md5(nb).hexdigest().upper(), len(nb), "B (%+d B)" % (len(nb) - len(kb)))
