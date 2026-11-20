import io, sys, re

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

p = "build/overnight/PRE_REG_1118.md"
s = open(p, encoding="utf-8", newline="").read()

s = s.replace("## 1. 主表 A：3 假设 × 4 组合 = **12 列**", "## 1. 主表 A：3 假设 × 4 组合 = **12 格**", 1)
s = s.replace("只在 §5 里以 `160 / 320` 两个取值分列", "只在 §6.3 里以 `160 / 320` 两个取值分列", 1)
open(p, "w", encoding="utf-8", newline="\n").write(s)

# ---- audit ----
print("=== 数值自检 ===")
checks = [
    ("65/4800", round(65 / 4800, 5), 0.01354),
    ("66/4800", round(66 / 4800, 5), 0.01375),
    ("129/4800", round(129 / 4800, 5), 0.02687),
    ("2400/4800", round(2400 / 4800, 5), 0.5),
    ("F5 floor", round((1 - 1 / 160) / 2, 4), 0.4969),
    ("P2 bound", round(1 - 1 / 320, 5), 0.99688),
    ("P2 gap", round(0.99688 - 0.70, 3), 0.297),
    ("P3 gap", round(1 - 0.50625, 3), 0.494),
    ("P4 gap", round(0.70 - 0.5875, 4), 0.1125),
    ("f0 from 0.70 (F6)", round(1 - (1 - 0.70) / ((159 / 160) / 2), 2), 0.40),
    ("(1+f0)/2", round((1 + 0.39623) / 2, 4), 0.6981),
    ("emeter 20/160", round(20 / 160, 4), 0.125),
    ("emeter 20/320", round(20 / 320, 4), 0.0625),
    ("emeter 20/80", round(20 / 80, 4), 0.25),
    ("v215b 16*9+15", 16 * 9 + 15, 159),
    ("v215b 32*9+31", 32 * 9 + 31, 319),
    ("v215b by>=10 (160)", (16 * 10) >= 160, True),
    ("v215b by>=10 (320)", (32 * 10) >= 320, True),
]
ok = True
for name, got, want in checks:
    good = abs(float(got) - float(want)) < 1.5e-3 or got == want
    ok &= good
    print(f"  {'OK ' if good else 'BAD'} {name}: got={got} want={want}")
print("all numeric:", "PASS" if ok else "FAIL")

print("=== 约束自检 ===")
sec = re.findall(r"^## \d\. .*$", s, re.M)
print("  节数:", len(sec))
rows = [l for l in s.split("\n") if l.startswith("| ")]
print("  表格总行:", len(rows))
mainB = [l for l in rows if re.match(r"^\| \d+ \| H_", l)]
print("  主表 B 行数:", len(mainB), "期望 12")
print("  零信息标记 I1..I7:", all(f"**I{i}**" in s for i in range(1, 8)))
print("  三假设齐:", all(k in s for k in ("H_local", "H_pystart", "H_equalbatch")))
print("  E2 符号化（除 6.3 外无 =160/:320 断言）:", "E₂ = 160" not in s)
print("  末节是 §7:", sec[-1].startswith("## 7."))
print("  含'可证伪预测':", "可证伪预测" in s)
b = s.encode()
print("  bytes", len(b), "CRLF", b.count(b"\r\n"), "lines", s.count("\n"))
