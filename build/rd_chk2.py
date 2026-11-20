import io
t = io.open("ops/radius/LEDGER.md", encoding="utf-8").read()
bad = [c for c in "⚠️" if t.count(c) != t.count("**[10:20 对账]**")]
print("10:20 对账 标记数:", t.count("**[10:20 对账]**"))
print("代码块 ``` 计数:", t.count("```"), "(偶数=正常)")
print("表格行数:", sum(1 for l in t.splitlines() if l.startswith("|")))
