import io,re
p=r"build/cb01/root/_whynot15.py"
t=io.open(p,encoding="utf-8",newline="").read()
subs=[
 ("而区间的**最坏端** `{GMFLOOR-PREP-(M_C1/BLK)*290/F+PREP:.2f}` 也低于它",
  "而区间的「最坏端」`{GMFLOOR-PREP-(M_C1/BLK)*290/F+PREP:.2f}` 也低于它"),
 ("只能说**模型判不了**", "只能说「模型判不了」"),
 ("**只有一次实测能定**", "「只有一次实测能定」"),
 ("四格**极其均匀**（误差", "四格极其均匀（误差"),
 ("⇒ **四格共因，不是四个独立问题。**", "⇒ 四格共因，不是四个独立问题。"),
 ("是 **`{_nlo:.2f}× ~ {_nhi:.2f}×` 的机身加速** —— 这才是真门槛。",
  "是 `{_nlo:.2f}× ~ {_nhi:.2f}×` 的机身加速 —— 这才是真门槛。"),
 ("均分 `{_base_mean:.3f}` → **`{sum(_all)/8:.2f}`**（`+{sum(_all)/8 - _base_mean:.1f}`）",
  "均分 `{_base_mean:.3f}` → `{sum(_all)/8:.2f}`（`+{sum(_all)/8 - _base_mean:.1f}`）"),
]
n=0
for a,b in subs:
    if a in t:
        t=t.replace(a,b); n+=1
    else:
        print("MISS:", a[:60])
io.open(p,"w",encoding="utf-8",newline="\n").write(t)
print("applied",n,"of",len(subs))
