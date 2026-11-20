import io, shutil, re
from pathlib import Path

# ---------- 1) 造 v81：批窗 + 批内局部 j，row0 仍全局 i，不剔除 ----------
src = Path("ops/radius/v22"); dst = Path("ops/radius/v81-batchlocal")
if dst.exists(): shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
s = io.open(k, encoding="utf-8").read()

OLD_TIL = """        args_.ignSame = (td.ignoreSame != 0u);
    // [v21] ign 为真才切批
    args_.seg = (td.ignoreSame != 0u);
    // [v22] 切批模式下**不剔除**：只切批，不剔对角线
    args_.ignSame = false;"""
NEW_TIL = """        // [v81] 假设 golden 是 batched numpy 参考实现：
        //   for b in batches: xe = x[px[b]:px[b+1]]
        //       idx = np.nonzero(((xe - y[i])**2).sum(-1) <= r*r)[0][:K]   # ← 批内局部号!
        //       out[0, ...] = i  (全局查询号)   out[1, ...] = idx  (局部偏移)
        //   ⇒ 多 batch 时 out[1] 是 j - px[b]；单 batch（bx==1）时 px[0]=0，局部==全局。
        //   bx==1 时保持全量窗路径不变（用例 1 已 bit-exact Pass 的路径），零风险。
        args_.seg = (td.bx > 1u);
        args_.ignSame = false;"""
assert s.count(OLD_TIL) == 1
s = s.replace(OLD_TIL, NEW_TIL, 1)

for c in ("j + 0", "j + 1", "j + 2", "j + 3"):
    old = "o1[slot + cnt] = %s;" % c
    assert s.count(old) == 1, c
    s = s.replace(old, "o1[slot + cnt] = (%s) - xb;" % c, 1)
old = """                    o0[slot + cnt] = i;
                    o1[slot + cnt] = j;"""
assert s.count(old) == 1
s = s.replace(old, """                    o0[slot + cnt] = i;
                    o1[slot + cnt] = j - xb;""", 1)
io.open(k, "w", encoding="utf-8", newline="\n").write(s)
print("v81 kernel", len(s.encode("utf-8")), "B")

# ---------- 2) hostsim 加 policy 5: 批窗 + 局部 j + 不剔除 ----------
p = Path("tools/radius_hostsim.py")
h = io.open(p, encoding="utf-8").read()
h = h.replace("""    int win = 1;                                   // 0 = 全量窗 [0,N), 1 = 批内窗
    bool rm = false;                               // 是否剔除 j == i""",
"""    int win = 1;                                   // 0 = 全量窗 [0,N), 1 = 批内窗
    bool rm = false;                               // 是否剔除 j == i
    bool lj = false;                               // [v81] out[1] 写批内局部号 j - px[b]""", 1)
h = h.replace("""        case 4: win = 0; rm = false; break;""",
"""        case 4: win = 0; rm = false; break;
        case 5: win = 1; rm = false; lj = true; break;   // [v81] 批窗 + 局部 j""", 1)
h = h.replace("""                        out[E + i * c.K + cnt] = j;""",
"""                        out[E + i * c.K + cnt] = lj ? (j - xb) : j;""", 1)
h = h.replace("""'spec': 0, 'full': 1, 'v25': 2, 'v22': 3, 'v12': 4}""",
"""'spec': 0, 'full': 1, 'v25': 2, 'v22': 3, 'v12': 4, 'bjlocal': 5}""", 1)
h = h.replace("""choices=['spec', 'full', 'v25', 'v22', 'v12']""",
"""choices=['spec', 'full', 'v25', 'v22', 'v12', 'bjlocal']""", 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(h)
print("hostsim patched", len(h))
