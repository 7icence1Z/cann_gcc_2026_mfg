# -*- coding: utf-8 -*-
"""生成 `build/_suite_prefill.py`：`_suite_vec.py` 的逐字副本 + 追加 6 个「nq*kk 远超 WSLOT」用例。

动机：29 个原用例里只有 1 个（`fullk64-d3-n1025`，m=1025 ⇒ nq=512、kk=64 ⇒ nslot=32768）能让
v649 的 `bf` 分支为真。**1 个用例不足以当语义证据**，尤其缺：稀疏命中（铺底后只有少量被覆盖）、
fp16、D=2、`r=0`（一个命中都没有 ⇒ 输出全靠铺底）、以及**非整窗尾巴**（nslot 不是 WSLOT 的整数倍）。
"""
import io, os

SRC = r"build\_suite_vec.py"
DST = r"build\_suite_prefill.py"
s = io.open(SRC, encoding="utf-8", newline="").read()
assert s.count("\r\n") > 100, s.count("\r\n")   # 原套件本身是 CRLF，逐字沿用

EXTRA = """    # ===== [v649 · 本地补测] 只在这里加：nq*kk 远超 WSLOT(4096) ⇒ 逼 `bf` 分支真跑 =====
    #   注意 nvu/QM 语义：nq = min(QM=512, m)，nslot = nq*kk。
    ('pf-m1025-k64-dense',  1025, 1025,  2, 64,  100.0, 'f32', False, False, 4),    # 全命中（铺底被全覆盖）
    ('pf-m4097-k100-sparse',2049, 4097,  2, 100, 6.0,   'f32', False, False, 400),  # 稀疏 + 尾巴窗（51200 = 12.5 窗）
    ('pf-m4097-k100-f16-d3',1025, 4097,  3, 100, 6.0,   'f16', False, False, 400),  # fp16 / D=3 / 尾巴窗
    ('pf-m4097-k64-r0',     1025, 4097,  2, 64,  0.0,   'f32', False, False, 400),  # r=0 ⇒ 零命中，输出全靠铺底
    ('pf-m1025-k128-ign',   1025, 1025,  2, 128, 6.0,   'f32', True,  True,  400),  # ignore_same_index 剔除
    ('pf-m75-k128',         1025, 75,    2, 128, 6.0,   'f32', False, False, 400),  # 小 m：nslot=9600 > WSLOT 仍真
"""
mi = s.index("def main()")
ci = s.rindex("]", 0, mi)                 # CASES 的收尾方括号（CRLF 文件里不能用固定串锚）
s = s[:ci] + EXTRA + s[ci:]
assert s.count("pf-m4097-k100-sparse") == 1
assert not [c for c in EXTRA if ord(c) < 0x20 and c not in "\n\t"]
io.open(DST, "w", encoding="utf-8", newline="").write(s)
print("wrote", DST, os.path.getsize(DST), "B")
