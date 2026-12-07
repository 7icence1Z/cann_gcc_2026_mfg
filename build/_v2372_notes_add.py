import io
P = r"ops\radius\v2372-nkprobe\NOTES.md"
t = io.open(P, encoding="utf-8", newline="").read()
ADD = """
### 4.1 【lead 发炮前追加 · 先写后读】三通道共用单价 ⇒ **一发只能解出 `n+k`，解不出 `k` 本身**

本包三段循环（标定 65536 / `n` / `k`）**共用同一个串行整数递推体**，所以每迭代单价 `P`
对三段完全相同 ⇒ 一发只能读到一个总时间：

```
Δ_total(c) = P * (65536 + n_c + k_c)
```

**未知量是 `P` 与八组 `(n_c + k_c)`，共 9 个；一发只有 8 个方程 ⇒ 必须外挂一个锚。**

- **锚 = c1**：`n(c1) = 2048`、`k(c1) = 32`（出处 `build/fma5_probe.py` L98 / `build/nqbug_probe.py` L89）
  ⇒ `P = Δ_total(c1) / 67616`，**这一条就是发内真实 ns/点，直接判 `1.70 vs 4.761` 那个矛盾**。
- 再用同一个 `P` 反解其余七格的 `(n_c + k_c)`。

**预登记的诚实边界（不许事后放宽）：**

1. **`n` 对 ms 四格可判**：`k` 的上界远小于 `n`（c3 `n≈1.76e4` 而 `k∈[64,113]` ⇒ `k/n ≤ 0.65%`；
   c5 `n∈[57344,65536)`、c6 `n<8192 ∧ k≤32`）⇒ 反解出的 `(n+k)` 当 `n` 用，**误差 ≤1%，够用**。
2. **`k` 单独解不出来**，本条**明令禁止**把 `(n_c+k_c)` 写成「`k(c)` 已测」。
   要单独定 `k` 只有两条路：① 把 `k` 通道改成**不同单价**（每迭代 8 次递推 ⇒ `8P`）再发一发；
   ② 用 `k%8` 那条崩溃边界（`k%8≠0 ∧ k≤32 ∧ nq·kpad0>1024` ⇒ `rc=507035`）做二分探针。
   **两条都不是今晚的事。**
3. 若 `P` 落在 `[1.55, 1.90] ns` ⇒ `v2342` 的「1.70 ns/点」成立、`v2337` 的 4.761 作废；
   若 `P` 落在 `[4.5, 5.0] ns` ⇒ 反过来。**两端各算一遍，不许取中间值糊过去。**
4. 若 `Δ_total(c1) < 50 µs` ⇒ 那格读数作废（预登记窗 `[100,600]` 的下沿守卫），
   **不许**把"读不出来"解释成"`n` 很小"。
5. 本发**不产出任何分数**，属仪器炮，按 `VERDICTS §2` **不计入停炮计数**。
"""
MARK = "## 5. "
assert MARK in t, "no section 5"
assert "4.1 【lead 发炮前追加" not in t, "already patched"
i = t.index(MARK)
t2 = t[:i] + ADD.lstrip("\n") + "\n" + t[i:]
assert "\r" not in t2
b = t2.encode("utf-8")
io.open(P, "wb").write(b)
tt = b.decode("utf-8")
print("bytes=%d lines=%d CRLF=%d BOM=%s FFFD=%d CTRL=%d"
      % (len(b), tt.count("\n"), tt.count("\r\n"), tt.startswith("\ufeff"),
         tt.count("\ufffd"), len([c for c in tt if ord(c) < 32 and c not in "\n\t"])))
print("sections:", [l for l in tt.split("\n") if l.startswith("## ") or l.startswith("### 4.1")])
