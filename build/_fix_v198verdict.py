# -*- coding: utf-8 -*-
"""更正 v198 的判决口径：0.2875 不构成对 H_local 的否证，本炮对 row1 坐标系零信息。"""
import io


def wr(p, s, quiet=False):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)
    b = open(p, 'rb').read()
    t = b.decode('utf-8')
    assert not [c for c in t if ord(c) < 0x20 and c not in '\n\t'], p
    assert b.count(b'\r\n') == 0, p
    if not quiet:
        print('%-44s %7dB' % (p, len(b)))


# ---------- 1) NOTES §5.1 ----------
p = 'ops/radius/v198-localj/NOTES.md'
t = open(p, encoding='utf-8', newline='').read()
assert t.count('\r\n') == 0
OLD = '''### 5.1 判决：`H_local` 出局（这一条是硬的）

`v198` **就是** `H_local` 的实现。若 `H_local` 成立，它必须读 `1.0`。实测 `0.2875` ⇒ **`H_local` 被否**。
标定读数（`precision = 1.0`）之外的一切中间值都不能归因（用例 2 每炮重随机），所以本炮**唯一**的合法结论就是这一条。'''
NEW = '''### 5.1 判决（**2026-11-18 01:5x 自我更正：先前写的"H_local 出局"是过度断言，已撤回**）

`v198` 是 `H_local` 的实现，但 `precision = 1.0` 要求**所有维度同时正确**。本炮 `u/E ≈ 0.5625`（见 §5.2）
⇒ **窗本身漏掉了 golden 43.75% 的槽** ⇒ 即使 `row1` 坐标系完全正确，`p` 也到不了 1.0。

⇒ **本炮对"`row1` 是全局号还是批内局部号"这一维零信息。**
⇒ 唯一合法的结论是：**"`H_local` 已经修好、只差它"这个判断被否** —— 也就是"窗（覆盖面 `u`）还是坏的"被钉死。
⇒ 与 `v195`（`0.325`）、`v202`（`0.16875`）合起来看：**今晚四炮没有一炮能归因到它自己那个变量**，
因为它们共有的前提"窗覆盖 `u ≈ 1`"不成立（唯一 `u ≈ 1` 的是 `v169` 全量窗，而它 `r ≈ 0.006`）。
⇒ 战术后果：**下一步必须先修覆盖面 `u`（池 = 全部点），再谈顺序/坐标系**。见 `FIRE_1118.md` §4.8 `H_wrap`。'''
assert t.count(OLD) == 1
wr(p, t.replace(OLD, NEW, 1))

# ---------- 2) FIRE §4.7 ----------
p = 'build/overnight/FIRE_1118.md'
t = open(p, encoding='utf-8', newline='').read()
assert t.count('\r\n') == 0
OLD2 = '''**判决：`H_local` 出局。** `v198` 就是 `H_local` 的实现，若成立必读 `1.0`；实测 `0.2875`。'''
NEW2 = '''**判决（01:5x 已更正，先前"`H_local` 出局"是过度断言）**：`v198` 是 `H_local` 的实现，但 `1.0` 要求全部维度同时正确；
下面算得 `u/E ≈ 0.5625` ⇒ 窗漏了 golden 43.75% 的槽 ⇒ **即使坐标系对也到不了 1.0** ⇒ **本炮对 `row1` 坐标系零信息**。
被否的只有"`H_local` 已修好、只差它"这个判断，以及"窗覆盖 `u ≈ 1`"这个**四炮共有的隐含前提**。'''
assert t.count(OLD2) == 1
wr(p, t.replace(OLD2, NEW2, 1))
print('OK')
