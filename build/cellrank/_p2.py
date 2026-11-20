import io
p = r"D:\cann_gcc_2026_mfg\build\cellrank\gen_report.py"
s = io.open(p, encoding="utf-8").read()

# 1) 139 个拓扑上也统计「落进核心带」，避免 42 分母混进 139 分母的表
s = s.replace('        r["w_below"] = sum(1 for x in a if x < 0.50)',
              '        r["w_below"] = sum(1 for x in a if x < 0.50)\n'
              '        r["w_core"] = sum(1 for x in a if CORE[0] <= x <= CORE[1])')
s = s.replace('% (nm, r["w_amin"], r["w_amax"], r["w_amean"], r["w_band"], r["w_n"],\n             r["t_core"], r["t_ntopo"], r["w_below"], r["w_n"]))',
              '% (nm, r["w_amin"], r["w_amax"], r["w_amean"], r["w_band"], r["w_n"],\n             r["w_core"], r["w_n"], r["w_below"], r["w_n"]))')

# 2) WATCH 标记放到代码块之前，避免 `` **`x`**`*` `` 这种畸形
s = s.replace('disp = ("**`%s`**" % r["name"]) if r["name"] == PICK else ("`%s`" % r["name"])',
              'disp = ("`%s`" % r["name"])')
s = s.replace('A("| %d | %s%s | %.5f', 'A("| %d | %s %s | %.5f')

# 3) 原始输出去掉 BOM
s = s.replace('def tail(path, n):\n    with open(path, encoding="utf-8", errors="replace") as f:',
              'def tail(path, n):\n    with open(path, encoding="utf-8-sig", errors="replace") as f:')

# 4) 空格
s = s.replace('对3 个单批 dump 用例', '对 3 个单批 dump 用例')
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("patched")
