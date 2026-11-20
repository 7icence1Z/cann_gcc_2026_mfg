# -*- coding: utf-8 -*-
"""2026-11-18 00:2x 把第二发(v202-faithful)的预登记读数规则写进台账，并登记三处口径更正。"""
import io

# ============ 1. FIRE_1118.md：在 "## 5. 当前已排除清单" 前插入 §4.1
p = 'build/overnight/FIRE_1118.md'
t = open(p, encoding='utf-8', newline='').read()
assert t.count('\r\n') == 0
L = t.split('\n')
idx = [i for i, s in enumerate(L) if s.startswith('## 5. 当前已排除清单')]
assert len(idx) == 1, idx
at = idx[0]

BLK = '''### 4.1 第二发 `v202-faithful`（00:31:30）**预登记读数规则**（2026-11-18 00:2x）

**发射前快照**：`op_kernel/radius.cpp` **14809 B**、md5 `747c4f980c3046aff3a94e1daa0fb836`（前缀 `747C4F98`，
发射任务已内置 md5 守卫，不符即 `exit 2` 不发）；门禁重跑 `RESULT: PASS 可以提交`；语义格 `closed-attr-global-scan`。
关键三行：`:283 args_.seg = (td.bx > 1u)`、`:223-224` 在 `bx==1` 时把 `xb=0 / xe=a.n` 写死、`:230` 才吃 `px[b+1]`。

**这一发的用例 1 结果是"已知的"**：`v202` 与 `v169-fullscan` 在 `bx=by=1` 上逐位等价，
三层独立证据 = ① 语义格级 502/502 零差（`build/v173bug/b1_cellcmp.log`）
② **真实 kernel 级 465/465 零差**（`build/v173bug/kernel_cmp.py`，三个 exe 的 md5 两两不同，排除缓存串味）
③ 行号级（两支都取 `px[b+1]`，`bx=1` 时 `px[1]==n`）。而 `v169` 用例 1 **Pass**
⇒ 用例 1 的读数是"**确认**"，不是"探索"；**本发唯一有新信息的字段是用例 2**。

| 用例 1 | 用例 2 | 判读（**预登记，不许临场改**） |
|---|---|---|
| Pass | `1.0` | ✅ **收工**：8/8 打开，夜里立刻切 §3（用例 3–8） |
| Pass | `≥ 0.99` | 闭窗 + 全局号**基本对**，只剩剔除 / 落批的边角 ⇒ 下一发 `v198-localj`（`row1` 局部号） |
| Pass | `0.5 – 0.7` | 与 `v115` 同带 ⇒ **窗这一维可以结案**（闭窗在该 shape 上等价于后缀窗），错在 `row1` 坐标系或选 K ⇒ 顺序不变：`v198` → `v195` |
| Pass | `< 0.45` | 唯一干净的闭窗读数，但方向相反 ⇒ **先查"这个包在用例 2 上 `seg` 真的开了吗"**（`bx₂ ≥ 2` 已由 `v151` 钉死），再谈语义 |
| **WA** | — | ⚠️ **重大异常**：`v202 ≡ v169` 且 `v169` Pass ⇒ 只能是"两次提交的用例数据不同"或"本包在真机与本地不等价" ⇒ **先复核包 md5 与 host 取参，禁止改语义再发** |

**这一发同时是"两氧化物"**：若用例 1 读 **WA 且缺口 ≈199 元素**，那就正对上 `v173` 的缺口
⇒ `v173bug` 的两个越界假设（H1 `px[0]>0` / H2 尾部缺失）才值得再做仪器。
但题面 **L267** 写死「`ptr_x[Bx] = N`」「**单 batch 传 `[0, N]`**」（`ptr_y` 同构 L268），
`bx₁=by₁=1` 是实测 ⇒ H1/H2 **都要求判题输入违约** ⇒ 真出现这种情况，结论是"**输入违约**"，**不是**"改语义"。

'''
L[at:at] = BLK.split('\n')
out = '\n'.join(L)
with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
    f.write(out)

# ============ 2. AGENTS.md：在 "### 0.1 用例 2 的已知边界" 前插入 0.0c
p2 = 'AGENTS.md'
t2 = open(p2, encoding='utf-8', newline='').read()
assert t2.count('\r\n') == 0
L2 = t2.split('\n')
idx2 = [i for i, s in enumerate(L2) if s.startswith('### 0.1 用例 2 的已知边界')]
assert len(idx2) == 1, idx2
at2 = idx2[0]

BLK2 = '''### 0.0c 2026-11-18 00:2x 三处口径更正 + 一条题面闭合（都影响"能不能引用"）

1. **题面行号**：见 §0 顶部新写的「📍 题面行号口径」。一句话——`data/statements.md` 是 `\\r\\r\\n` 换行，
   于是 `grep`/`read` 口径下 `04 Radius = L242–L312`，`io.open` 默认口径下才是 `L470–L605`；
   上一版把"对的改成错的"了，现已整段重写，`build/_lead_stmtmap_check.py` 改成 `newline=''` 读、**30 条断言 PASS**。
2. **`d2 <= r*r` 的外部旁证范围要收窄**：`refsintel` 曾报"官方仓 4 支队伍的 radius 设计文档全写 `<=`"，
   `refsjsonl` 逐字复核后只有 **KuaaMU** 写 `<=`；**gcw L83 / ty1202 L308 / zhouzirui L200 写的是 `<`**
   ⇒ 这条**不能**再当"4 份文档一致"引用。（"4 份都没写全局号还是批内号"这一条复核后仍然成立。）
3. **`465 条 0 差` 的适用范围**：`build/v173bug/kernel_cmp.py` 的 465 条真实 kernel 对照**全部是 `B==1`**，
   17 条本地 `bx>=2` 用例**没有参与** ⇒ 这条证据只能支持"单批下闭窗 ≡ 全量扫"，**不许外推到多批**。
4. **题面把 H1/H2 关死了**：**L267/L268** 原文「`ptr_x (Rx)` … 单调不减且 `ptr_x[Bx] = N`；**单 batch 传 `[0, N]`**」。
   用例 1 实测 `bx₁ = by₁ = 1` ⇒ `ptr_x = [0, N]`、`ptr_y = [0, M]` **被题面钉死**
   ⇒ `v173bug` 提出的「`px[0] > 0`（H1）」与「尾部缺失（H2）」**两个假设都以"判题输入违约"为代价**。
   ⇒ 所以 `v173` 在用例 1 上掉的约 200 个元素，**在没有新证据前不许用来改语义**；
   第二发（`v202-faithful`，与 `v169` 逐位等价）的读数就是这条的判决书（预登记见 `FIRE_1118.md` §4.1）。

'''
L2[at2:at2] = BLK2.split('\n')
out2 = '\n'.join(L2)
with io.open(p2, 'w', encoding='utf-8', newline='\n') as f:
    f.write(out2)

for fn in (p, p2):
    b = open(fn, 'rb').read()
    s = b.decode('utf-8')
    ctrl = [c for c in s if ord(c) < 0x20 and c not in '\n\t']
    print('%-38s %7dB %4d lines crlf=%d ctrl=%d' % (fn, len(b), s.count('\n'), b.count(b'\r\n'), len(ctrl)))
    assert not ctrl and b.count(b'\r\n') == 0, fn
print('OK')
