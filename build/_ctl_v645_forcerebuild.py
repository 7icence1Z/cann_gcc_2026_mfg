# -*- coding: utf-8 -*-
"""v645 的负控/正控：把 bigNB 强制为真 ⇒ 让 29 个用例真的跑到 NB=4096/3072 那条路，
证明「抬 NB 只改布局不改语义」。跑完由 _mk_v645_nbdispatch.py 重建复位。
"""
import io

P = r"ops\radius\v645-nbdispatch\op_kernel\radius.cpp"
s = io.open(P, encoding="utf-8", newline="").read()
OLD = "    const bool    bigNB    = (!willStage) && (a.k >= 64) &&\n"
assert s.count(OLD) == 1
s = s.replace(OLD, "    const bool    bigNB    = (a.k >= 64) &&\n")
io.open(P, "w", encoding="utf-8", newline="").write(s)
print("[ctl] bigNB 已强制为真（忽略 willStage）")
