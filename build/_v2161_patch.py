import io, re
p = r"build/v2161_verify.py"
s = io.open(p, encoding="utf-8").read()

# 1) fold3: rfG -> rfG3 = 4
s = s.replace("    const int32_t as = 256, rfG = 8, w = nb * as;",
              "    const int32_t as = 256, rfG3 = 4, w = nb * as;   // ③ 落盘分组 = 4（u.hits 前半 1024 int64）")
s = s.replace("        const int32_t hh = tq & (rfG - 1);", "        const int32_t hh = tq & (rfG3 - 1);")
s = s.replace("            const int32_t gn2 = ((nb - tq) < rfG) ? (nb - tq) : rfG;\n            Cast(row64, tmpI",
              "            const int32_t gn2 = ((nb - tq) < rfG3) ? (nb - tq) : rfG3;\n            Cast(row64, tmpI")

# 2) 对齐审计：xt1 换到 oHT+8192
s = s.replace("('xt1   = @oRW+8192', oRW + 8192, 2048 * 4),",
              "('xt1   = @oHT+8192', oHT + 8192, 2048 * 4),")
s = s.replace("    segs = [(oRW, oRW + 8192), (oRW + 8192, oRW + 16384), (oPJ, oPJ + 16384),",
              "    segs = [(oRW, oRW + 8192), (oHT + 8192, oHT + 16384), (oPJ, oPJ + 16384),")
s = s.replace("            (oHT, oHT + 16384), (111616, 111616 + 16384)]",
              "            (oHT, oHT + 8192), (111616, 111616 + 16384)]")
s = s.replace("    print('   xt1 吃 u.halves 余 + u.row32[172544,180736) ⇒ 复用（vf3 下 row32 不再被窄 Cast 用）')",
              "    print('   xt1 吃 u.hits 后半 [153088,161280) ⇒ 复用（落盘只用前 nb*kk8<=1024 个 int64 = 8192 B）')")
s = s.replace("    print('   xt0 吃 u.raw[163328,169472)+u.halves 前 2048 B ⇒ 复用')",
              "    print('   xt0 吃 u.raw[163328,169472)+u.halves 前 2048 B ⇒ 复用（DD==2 fp32 下两者无读者）')")

# 3) 闸门表：加 nb*kk8<=1024
s = s.replace("and (16 * 256 <= 4096) and True)",
              "and (16 * 256 <= 4096) and (16 * kk8 <= 1024) and True)")
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("patched")
