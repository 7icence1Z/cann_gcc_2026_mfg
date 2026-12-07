import io, os, sys

P = 'AGENTS.md'
CAP = 65536
t = io.open(P, encoding='utf-8', newline='').read()
b0 = os.path.getsize(P)
print('before: %d B, lines %d' % (b0, t.count('\n')))
edits = []

def rep(old, new, tag):
    global t
    n = t.count(old)
    if n != 1:
        print('FAIL %s count=%d' % (tag, n)); sys.exit(1)
    edits.append((tag, len(new.encode('utf-8')) - len(old.encode('utf-8'))))
    t = t.replace(old, new, 1)

# ---- ① item 9：§0.2 表的"绝对值"告诫 ----
old = "| 单格要 **+0.5 均分** 需 | −7.8% | −6.7% | −7.9% | −6.4% | −11.5% | **−35.3%** | −23.4% | **−43.3%** |\n"
new = (old +
       "\n**⚠️ 这张表只能用来看\"量级\"，不许把\"每 1% ⇒ 均分\"当常数外推**：`score` 是 `ln` 压缩的，同一个\"1%\"在\n"
       "不同比值上的**绝对价值完全不同** —— c2 从 1.60× 修到 1.24× 值 **+2.4 均分**（46.3 → 65.4），而 1.24× 修到 1.10× 只值 **+1.0**。\n"
       "⇒ **报账一律用\"两端都算一遍分\"的差**，不要用中间某一档的斜率乘跨度。\n")
rep(old, new, 'B1-item9')

# ---- ② A7 收尾指回 §0.5，去掉与 A3 重复的表述 ----
old = ("   加核不免费：四扫只扫了 16/20/24/48，**8–12 从未扫过**；`t0(B) = 3.466 + 0.0812·B`（B=20 块税 1.543 µs），\n"
       "   >40 块串行跑第二块，**不许外推过 40**（账在 §0.5 第 2 条）。\n")
new = ("   加核不免费：`t0(B) = 3.466 + 0.0812·B`（B=20 块税 1.543 µs）；>40 块串行跑第二块，**不许外推过 40**。\n"
       "   ⚠️ 四扫只扫过 16/20/24/48，**8–12 从未扫过** ⇒「20 最优」不是连续最优（账在 §0.5 第 2 条）。\n")
rep(old, new, 'B2-a7')

# ---- ③ A1 措辞 ----
old = "   ⚠️ 税**与字节数不成正比**；且 ±5~14% 这一量级与窗口漂移（下条第 6 项：c2 同码可漂 18%）不可区分\n"
new = "   ⚠️ 税**与字节数不成正比**；且 ±5~14% 这一量级与窗口漂移（见第 6 条：c2 同码可漂 18%）不可区分\n"
rep(old, new, 'B3-a1')

# ---- ④ 压缩 Arange 段（被 §22.5/§22.9 的"换形态收益 ≈0"取代的旧背书） ----
old = """   **🔴 2026-11-25 补第 5 条：`Arange` 不是第五条逃路，别为它花额度。**
   官方 `Arange`（高阶API／索引计算，`07_0856`）确实存在、原型只有一条、**支持类型逐字含 `int32_t`**
   （A2/A3：`int16_t、half、int32_t、float`）、`dst` 只需 `count*sizeof(T)`、**没有任何 32 B 对齐或长度上限约束**。
   但同页「实现原理」自己写明：**「使用 SetValue 实现等差数列扩充，扩充长度最大为 8」「再用 `Adds` 进行扩充，
   最大循环 7 次扩充至 64」** ⇒ **它的内部就是"8 个 `SetValue` 种子 + 倍长 `Adds`"，而 `Adds` 用的是
   int32 向量算术，正是 `v365`/`v640` 的 RE 现场。** ⇒ 结论：`Arange` = 官方替我们封好的同一条路，
   **风险更高（int32）、无收益证据（官方不给任何性能数字）**。
"""
new = """   **🔴 补第 5 条：`Arange` 不是第五条逃路。** 官方 `Arange`（`07_0856`，高阶API／索引计算）确实支持 `int32_t`、
   `dst` 只要 `count*sizeof(T)`、无 32 B 对齐或长度上限约束；但同页「实现原理」自述**「使用 SetValue 实现等差数列扩充，
   扩充长度最大为 8」「再用 `Adds` 进行扩充，最大循环 7 次扩充至 64」** ⇒ 它内部就是"8 个 `SetValue` 种子 + 倍长 `Adds`"，
   即 `v365`/`v640` 的 int32 RE 现场 ⇒ **同一条路、风险更高、无收益证据**（实测价值见 `FACTS.md` §22.5/§22.9）。
"""
rep(old, new, 'B4-arange')

with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t)

b1 = os.path.getsize(P)
print('after : %d B, lines %d, headroom %d' % (b1, t.count('\n'), CAP - b1))
for tag, d in edits:
    print('  %-10s %+6d B' % (tag, d))
print('NET vs 63820: %+d B   under cap: %s' % (b1 - 63820, b1 < CAP))
