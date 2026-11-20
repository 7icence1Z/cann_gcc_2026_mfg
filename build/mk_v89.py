import io, shutil
from pathlib import Path

src, dst = Path("ops/radius/v84-suffixwin"), Path("ops/radius/v89-memsetfirst")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
t = io.open(k, encoding="utf-8").read()

# 1) 去掉「一条查询结束后逐槽补 (-1,-1)」的填充循环
OLD_PAD = """radius_done:
    // C6: 未命中槽位必须是 (-1, -1)
    for (int64_t c = cnt; c < k; ++c) {
        o0[slot + c] = -1;
        o1[slot + c] = -1;
    }
}"""
NEW_PAD = """radius_done:
    // C6: 未命中槽位必须是 (-1, -1)
    // [v89] 不在这里补：整段区间已在 RadiusRunRange 开头被一次性刷成 -1（见 RadiusFillRange）。
    //   实测依据：用例 1 用时 46 us / 填充 2109 槽，用例 2 用时 10.3 us / 填充 510 槽，
    //   两者比值 4.1 vs 4.5 ⇒ 耗时与填充槽数成正比 ⇒ 逐槽标量 GM 写就是瓶颈。
    (void)cnt;
    (void)slot;
}"""
assert t.count(OLD_PAD) == 1
t = t.replace(OLD_PAD, NEW_PAD, 1)

# 2) 在 CORE 段内加「整段刷 -1」
anchor2 = """// 一个核负责的查询区间 [q0, q1)：批号从二分起头，之后随 i 单调前进（O(B + 查询数））"""
if t.count(anchor2) != 1:
    anchor2 = "// 一个核负责的查询区间 [q0, q1)：批号从二分起头，之后随 i 单调前进（O(B + 查询数)）"
assert t.count(anchor2) == 1, t.count(anchor2)
HELPER = """// [v89] 把 [begin, end) 这段连续槽位刷成 -1。
//   写成纯步长 1 的常量紧循环，是最容易被 ccec 自动向量化的形态；
//   不用 __gm__ 结构体写（v88 因此 Compile Error），也不用 AscendC 向量内建（本地 hostsim 无桩）。
__aicore__ inline void RadiusFillRange(__gm__ int64_t *o, int64_t begin, int64_t end) {
    for (int64_t s = begin; s < end; ++s) {
        o[s] = -1;
    }
}

"""
t = t.replace(anchor2, HELPER + anchor2, 1)

# 3) 在 RadiusRunRange 开头调用（本核负责的 [q0,q1) 是一段连续槽位）
OLD_HEAD = """__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
    int64_t b = 0;"""
NEW_HEAD = """__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
    // [v89] 先把本核负责的整段输出刷成 -1（两行各一段连续区间），随后只写命中槽位。
    RadiusFillRange(a.o0, a.q0 * a.k, a.q1 * a.k);
    RadiusFillRange(a.o1, a.q0 * a.k, a.q1 * a.k);
    int64_t b = 0;"""
assert t.count(OLD_HEAD) == 1
t = t.replace(OLD_HEAD, NEW_HEAD, 1)

io.open(k, "w", encoding="utf-8", newline="\n").write(t)
print("v89 kernel", len(t.encode("utf-8")), "B")
for n, l in enumerate(t.splitlines(), 1):
    if "RadiusFillRange" in l or "(void)cnt" in l:
        print(n, l)
