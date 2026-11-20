import io, shutil
from pathlib import Path

src, dst = Path("ops/radius/v84-suffixwin"), Path("ops/radius/v88-pad32b")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
t = io.open(k, encoding="utf-8").read()

OLD = """radius_done:
    // C6: 未命中槽位必须是 (-1, -1)
    for (int64_t c = cnt; c < k; ++c) {
        o0[slot + c] = -1;
        o1[slot + c] = -1;
    }
}"""
NEW = """radius_done:
    // C6: 未命中槽位必须是 (-1, -1)
    // [v88] 性能：用例 1 只有 291 个填槽、2109 个填充槽，逐槽 2 次 int64 标量 GM 存储
    //   = 4218 次存储 ≈ 46 us，与实测 42~48 us 精确吻合 ⇒ 填充循环就是瓶颈（不是扫描）。
    //   改成 32 B（4 个 int64）整块写：既把存储次数降到 1/4，又正好满足本板
    //   「向量写 32 B 粒度、基址必须 32 B 对齐」的硬约束（slot = i*k，按 4 对齐后再整块写）。
    {
        int64_t c = cnt;
        while (c < k && (((slot + c) & 3) != 0)) {   // 头部未对齐部分逐槽写（最多 3 槽）
            o0[slot + c] = -1;
            o1[slot + c] = -1;
            ++c;
        }
        const RadiusPad4 pad = RadiusPad4Make();
        for (; c + 4 <= k; c += 4) {
            *reinterpret_cast<__gm__ RadiusPad4 *>(o0 + slot + c) = pad;
            *reinterpret_cast<__gm__ RadiusPad4 *>(o1 + slot + c) = pad;
        }
        for (; c < k; ++c) {                          // 尾部余数
            o0[slot + c] = -1;
            o1[slot + c] = -1;
        }
    }
}"""
assert t.count(OLD) == 1
t = t.replace(OLD, NEW, 1)

# 结构体与构造函数放在 CORE-BEGIN 之后（探针插桩点附近，保证在 CORE 段内被 hostsim 编译）
anchor = "// ======== [CORE-BEGIN] ========"
assert t.count(anchor) == 1
t = t.replace(anchor, anchor + """

// [v88] 32 B 整块写的载体（4 个 int64 = 32 B，与向量写粒度一致）
struct RadiusPad4 {
    int64_t v[4];
};
__aicore__ inline RadiusPad4 RadiusPad4Make() {
    RadiusPad4 p;
    p.v[0] = -1;
    p.v[1] = -1;
    p.v[2] = -1;
    p.v[3] = -1;
    return p;
}""", 1)

io.open(k, "w", encoding="utf-8", newline="\n").write(t)
print("v88 kernel", len(t.encode("utf-8")), "B")
