import io, os, shutil
from pathlib import Path
src, dst = Path("ops/radius/v117b-vec-suffix"), Path("ops/radius/v131-vecexact")
if dst.exists(): shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
L = io.open(k, encoding="utf-8").read().splitlines()
o = list(L)

# 1) r2s \u5e38\u91cf\uff1a\u63d2\u5728 const int64_t kk = a.k; \u4e4b\u540e
i_kk = next(n for n, l in enumerate(o) if l.strip() == "const int64_t kk = a.k;")
o.insert(i_kk + 1, "    const float r2s = a.r2 * 1.00001f + 1e-30f;   // [v131] \u9884\u7b5b\u5bbd\u5bb9\u9608\uff08\u53ea\u80fd\u662f\u771f\u547d\u4e2d\u7684\u8d85\u96c6\uff09")

# 2) \u9884\u7b5b\u9608\u503c\uff1aAdds(tt, tt, a.r2, cntAll)
idx = [n for n, l in enumerate(o) if "Adds(tt, tt, a.r2, cntAll)" in l]
assert len(idx) == 1, idx
j = idx[0]
o[j] = o[j].replace("a.r2", "r2s") + "   // [v131]"

# 3) \u7cbe\u786e\u590d\u6838\uff1a\u63d2\u5728 ignSame \u5b88\u536b\u4e4b\u540e
ig = [n for n, l in enumerate(o) if "a.ignSame && j == i" in l]
assert len(ig) == 1, ig
a = ig[0]
ind = o[a][:len(o[a]) - len(o[a].lstrip())]
assert o[a + 1].strip().startswith("a.o0[slot + cnt] = i;"), o[a + 1]
o.insert(a + 1, ind + "if (!(RadiusDist2<DD, false>(a.x, j, y0, y1, y2) <= a.r2)) { continue; }   // [v131] \u6807\u91cf\u540c\u51fd\u6570\u7cbe\u786e\u590d\u6838")

io.open(k, "w", encoding="utf-8", newline="\n").write("\n".join(o) + "\n")
s = "\n".join(o)
print("v131 kernel", os.path.getsize(k), "| r2s \u51fa\u73b0:", s.count("r2s"), "| \u590d\u6838:", s.count("RadiusDist2<DD, false>(a.x, j"))

n = dst / "NOTES.md"
t = io.open(n, encoding="utf-8").read()
t = t.replace("# v117b-vec-suffix", "# v131-vecexact")
t += """

## [v131] 真机 case1 = 0.955625 的修复（3 处改动）

v117b 真机 case1 掉 213/4800 个元素（本地 645 例全绿抓不到），但耗时 27.86 µs（比标量快 1.53 倍）。
最可能根因：**向量算术与标量算术在 `d2 <= r2` 判定上差 1 ulp** —— 标量式 `a0*a0 + a1*a1` 可能被合成 FMA，
向量式是 Mul/Mul/Add 分开舍入；网格化数据里有大量恰好落在 r 边界上的点，1 ulp 即翻判。

修法（不依赖对根因的判断也能保证正确）：
1. 预筛阈值放宽成 `r2s = r2 * 1.00001f + 1e-30f` ⇒ 预筛输出必然是**真命中集的超集**；
2. 每个候选车道再用**标量路径同一个函数** `RadiusDist2<DD,false>` 从 GM 重读坐标做精确复核；
3. ⇒ 最终输出与 v84 标量路径逐位一致，同时保留"整列一次算完距离 + 64 点块级零成本跳过"的绝大部分速度。

## 预期与读法

- case1 应恢复 **Pass**；耗时预期 28~40 µs（v84 基线 42.6 µs）。若 >40 µs，说明复核把收益吃掉了，
  下一步改成"只在块内候选数达到 K-cnt 时才复核"。
- case1 Pass 之后 case2 才会第一次在向量路径下真正执行，读数应与 v84 同族（≈0.6~0.7），用于看窗族稳定性。
- 若 case1 仍 WA（哪怕只差几个元素）⇒ 根因不是舍入而是"预筛漏真命中"，把 `1.00001f` 放大到 `1.01f` 再打一枪即可区分。
"""
io.open(n, "w", encoding="utf-8", newline="\n").write(t)
print("notes ok")
