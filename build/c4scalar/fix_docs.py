import io

# ---- REPORT_SCALAR.md ----
p = r'build\c4scalar\REPORT_SCALAR.md'
s = io.open(p, encoding='utf-8', newline='').read()
reps = [
    ("| 突变（作废形态）：`qidBase += 1` 写读同步 | `ok=PASS` —— 这不是漏检：**对称偏移语义等价**。教训：突变必须**非对称**（写与读不在同一条表达式上） |",
     "| 突变（作废形态）：`qidBase += 1` 写读同步 | `ok=PASS`（`MUT_v2557_sym.txt`）—— 这不是漏检：**对称偏移语义等价**。教训：突变必须**非对称**（写与读不在同一条表达式/同一个常量上） |"),
    ("python -X utf8 -B build\\c4scalar\\site_probe.py v2523-c4dbl        # 归因：带桩 / 中和桩两套都由脚本内部切换",
     "python -X utf8 -B build\\c4scalar\\site_probe.py v2523-c4dbl        # 归因（脚本默认已中和 FPGATE_LAND 桩）"),
    ("`SITE_v2557_final.txt`（本包）、`GATE_suite_v2557.txt`、`GATE_uslean_v2557.txt`、`MUT_v2557.txt`（突变红）。",
     "`SITE_v2557_final.txt`（本包）、`GATE_suite_v2557.txt`、`GATE_uslean_v2557.txt`、\n"
     "`MUT_v2557.txt`（非对称突变 ⇒ 红）、`MUT_v2557_sym.txt`（对称突变 ⇒ 绿，语义等价）。\n"
     "带桩那一版 `SITE_v2523.txt` 的复现方式：把 `site_probe.py` 里的 `NOISE` 列表清空（脚本默认把它换成直通 `.p[k]` 访问）。"),
]
for o, n in reps:
    assert s.count(o) == 1, ('R', o[:50])
    s = s.replace(o, n)
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)

# ---- NOTES.md ----
p2 = r'ops\radius\v2557-c4scalar\NOTES.md'
s2 = io.open(p2, encoding='utf-8', newline='').read()
old = "| ~~`qidBase += 1`（写读两边同步偏移）~~ | **`ok=PASS`** —— 这不是门禁漏检，而是**对称偏移语义等价**（写读都用同一 `qidBase`）⇒ **只有非对称破坏才算突变**，本包已按非对称形态复测 |"
new = "| ~~`qidBase += 1`（写读两边同步偏移）~~ | **`ok=PASS`**（`build/c4scalar/MUT_v2557_sym.txt`）—— 不是门禁漏检，而是**对称偏移语义等价**（写读都用同一 `qidBase`）⇒ **只有非对称破坏才算突变**，本包已按非对称形态复测 |"
assert s2.count(old) == 1
s2 = s2.replace(old, new)
s2 = s2.replace("## 8. sid", "## 8. 完整报告\n\n`build/c4scalar/REPORT_SCALAR.md`（归因账、候选 A–E 判决、Δµs/Δ均分、字节税、给主线的建议）。\n\n## 9. sid")
io.open(p2, 'w', encoding='utf-8', newline='\n').write(s2)

for f in (p, p2):
    b = io.open(f, 'rb').read()
    t = b.decode('utf-8')
    print('%s B=%d CRLF=%d ctrl=%d FFFD=%d' % (f, len(b), b.count(b'\r\n'),
          len([c for c in t if ord(c) < 0x20 and c not in '\n\t']), t.count('\ufffd')))
