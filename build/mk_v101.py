import io, shutil
from pathlib import Path

# v101-regfill = v97（全量窗 + 按 attr 剔除全局 j==i）+ v89 在平台上验过的"先整段刷 -1，只写命中槽"。
# 语义与 v97 逐位相同；v89 实测：逐槽标量 GM 写是瓶颈（用例 1 从 ~47 us 降到 42.510 us）。
src, dst = Path("ops/radius/v97-ignsame"), Path("ops/radius/v101-regfill")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
t = io.open(k, encoding="utf-8").read()

OLD_TAIL = """radius_done:
    // C6: 未命中槽位必须是 (-1, -1)
    for (int64_t c = cnt; c < k; ++c) {
        o0[slot + c] = -1;
        o1[slot + c] = -1;
    }
}"""
NEW_TAIL = """radius_done:
    // [v101] 未命中槽位不在这里补：整段输出已在 RadiusRunRange 开头一次性刷成 -1（见 RadiusFillRange）。
    //   实测依据（v89 平台读数）：逐槽标量 GM 写是瓶颈，用例 1 ~47 us -> 42.510 us。
    (void)cnt;
    (void)slot;
}

// [v101] 把 [begin, end) 这段连续槽位刷成 -1。
//   纯步长 1 的常量紧循环，是最容易被 ccec 自动向量化的形态；
//   不用 __gm__ 结构体写（v88 因此 Compile Error），也不用 AscendC 向量内建（本地 hostsim 无桩）。
__aicore__ inline void RadiusFillRange(__gm__ int64_t *o, int64_t begin, int64_t end) {
    for (int64_t s = begin; s < end; ++s) {
        o[s] = -1;
    }
}"""
assert t.count(OLD_TAIL) == 1
t = t.replace(OLD_TAIL, NEW_TAIL, 1)

OLD_HEAD = """__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
    int64_t b = 0;"""
NEW_HEAD = """__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
    // [v101] 先把本核负责的整段输出刷成 -1（两行各一段连续区间），随后只写命中槽。
    RadiusFillRange(a.o0, a.q0 * a.k, a.q1 * a.k);
    RadiusFillRange(a.o1, a.q0 * a.k, a.q1 * a.k);
    int64_t b = 0;"""
assert t.count(OLD_HEAD) == 1
t = t.replace(OLD_HEAD, NEW_HEAD, 1)

io.open(k, "w", encoding="utf-8", newline="\n").write(t)
print("v101 kernel", len(t.encode("utf-8")), "B")
