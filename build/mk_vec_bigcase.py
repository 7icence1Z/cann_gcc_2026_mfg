import io
from pathlib import Path

p = Path("tools/radius_hostsim_vec.py")
t = io.open(p, encoding="utf-8").read()

anchor = '    // ---- 3. 退化: M=0 / K=0 / N=0 / 单查询 ----'
assert t.count(anchor) == 1, t.count(anchor)

BIG = '''    // ---- 2b. [vec] 大 shape：专门逼 Tier A 向量路径（n >= 256 且 fp32）----
    //   519 个原用例的批大小只有 rng()%30，n 永远小于 256 ⇒ 向量路径一次都走不到。
    for (int64_t D : {2, 3}) {
        for (int64_t NB : {256, 257, 300, 1023, 1024, 1025, 4096, 8000, 8191, 8192}) {
            for (int64_t MB : {1, 2, 75}) {
                case_single(rng, NB, MB, D, 32, 1.0f, false, false, "big");
                case_single(rng, NB, MB, D, 32, 1.0f, false, true, "big-ign");
            }
        }
    }
    // 大 n 的退化分支
    case_single(rng, 8000, 5, 3, 32, 0.0f, false, false, "big-r0");
    case_single(rng, 8193, 5, 3, 32, 1.0f, false, false, "big-over-nmax");
    case_single(rng, 8192, 1, 3, 1, 1.0f, false, false, "big-k1");
    case_single(rng, 8192, 3, 3, 2400, 1.0f, false, false, "big-kbig");
    // 大 n 的多批（含空批）
    {
        std::vector<int64_t> nx{8000, 0, 300}, ny{5, 0, 2};
        case_multi(rng, nx, ny, 3, 32, 1.0f, false, false, "big-multi");
        std::vector<int64_t> nx2{0, 4000, 4000}, ny2{0, 3, 3};
        case_multi(rng, nx2, ny2, 3, 32, 1.0f, false, true, "big-multi-ign");
    }

'''
t = t.replace(anchor, BIG + anchor, 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(t)
print("vec hostsim 加大 shape 用例:", len(t.encode("utf-8")), "B")
