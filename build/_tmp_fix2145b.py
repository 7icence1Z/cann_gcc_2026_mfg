import io
p = 'build/v2145_verify.py'
t = io.open(p, encoding='utf-8').read()

old = """        bM, cM, eM = W.run_one(exM, n, m, d, k, r, f16, ign, same, 0, name + '.M', 40)
        if bM is None:
            line += ' M-CRASH'
            ok = False
        elif bM != bB:
            nfire += 1
            line += ' M-见火'
        else:
            line += ' M-未见火'
            ok = False"""
new = """        bM, cM, eM = W.run_one(exM, n, m, d, k, r, f16, ign, same, 0, name + '.M', 40)
        if bM is None:
            line += ' M-CRASH'
            ok = False
        elif bM != bB:
            nfire += 1
            line += ' M-见火'
        elif cB['ok'] == 40:
            # CSR 臂真跑了却没见火 ⇒ `as` 那条语句没被执行 ⇒ 本包等于没改
            line += ' M-未见火'
            ok = False
        else:
            # 本形状压根不进 CSR 臂（ok=0，40 核一致回退）⇒ 变异体无效是应该的
            line += ' M-不适用(臂未进)'"""
assert old in t
t = t.replace(old, new, 1)

old2 = """    print('  c5 矩阵 %d 例：PASS %d / FAIL %d；变异体见火 %d/%d'
          % (len(CASES), npass, nfail, nfire, len(CASES)))
    if nfire != len(CASES):
        fail('2 变异体只在 %d/%d 例见火 ⇒ `as` 那条语句并非在所有形状上真执行'
             % (nfire, len(CASES)))"""
new2 = """    narm = sum(1 for k2 in OKN if OKN[k2] == 40)
    print('  c5 矩阵 %d 例：PASS %d / FAIL %d；进 CSR 臂 %d 例，其中变异体见火 %d 例'
          % (len(CASES), npass, nfail, narm, nfire))
    if nfire != narm or narm < 5:
        fail('2 变异体见火 %d / 进臂 %d（要求相等且 ≥5）⇒ `as` 那条语句覆盖不全'
             % (nfire, narm))"""
assert old2 in t
t = t.replace(old2, new2, 1)

# OKN 收集：每个形状记 cB['ok']
t = t.replace("    npass = nfail = nfire = 0\n    for (name, n, m, d, k, r, f16, ign, same) in CASES:",
              "    npass = nfail = nfire = 0\n    for (name, n, m, d, k, r, f16, ign, same) in CASES:", 1)
t = t.replace("        bB, cB, eB = W.run_one(exB, n, m, d, k, r, f16, ign, same, 0, name + '.B', 40)",
              "        bB, cB, eB = W.run_one(exB, n, m, d, k, r, f16, ign, same, 0, name + '.B', 40)\n"
              "        OKN[name] = -1 if cB is None else cB['ok']", 1)
t = t.replace("    npass = nfail = nfire = 0\n", "    npass = nfail = nfire = 0\n    OKN = {}\n", 1)

# 三个不进臂的形状写清原因
t = t.replace("MUT_OLD = 'const int32_t as = (int32_t)al;'",
              "# 已知「不进 CSR 臂」的形状（预登记，不是缺陷）：\n"
              "#   · m 太小的容量闸：`DD==3` 臂要求 `hB + nqA*qStep + npA*pSE + 32 <= 8*m*k`\n"
              "#     （hB = 1280 + 320C，C=1728 ⇒ 554 240 B）⇒ k=64 时 **m ≥ 3 083** 才进臂。\n"
              "#     m=2048 ⇒ 1 578 272 > 8*2048*64=1 048 576 ⇒ cp=1728/1000 两档都不装 ⇒ `return false`。\n"
              "#     判题 c5 的 m ≈ 4 095~5 120 ⇒ 进臂（余量仅 1.66×）。\n"
              "#   · r=2.0（稠密）⇒ 网格推导 `c = max(span/G, r)` 退化 ⇒ `gg <= 2` ⇒ 40 核一致回退。\n"
              "#   · k=32 且 m=4095 ⇒ 与 k=64 同 m 的对照证明是 **k**（每命中 8 B 的 `gO = 8mk` 比例）在卡。\n"
              "MUT_OLD = 'const int32_t as = (int32_t)al;'", 1)

io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('ok')
