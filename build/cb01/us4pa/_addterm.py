import io
p = 'build/cb01/us4pa/cov.py'
s = io.open(p, encoding='utf-8').read()

# 1) 新增 6 个分项计数器
old = "static long long g_cBS = 0, g_cK4 = 0, g_cKB = 0, g_cNT = 0, g_cNQ = 0;"
assert s.count(old) == 1
s = s.replace(old, old + "\n"
              "static long long g_b1 = 0, g_b2 = 0, g_b3 = 0, g_b4 = 0, g_b5 = 0, g_b6 = 0,"
              " g_b7 = 0, g_b8 = 0, g_b9 = 0;")

# 2) 打印分项
old2 = ('        fprintf(stderr, "COND bs=%lld k4=%lld kltNB=%lld ntab8=%lld nq2=%lld bsfalse=%lld\\n",\n'
        '                g_cBS, g_cK4, g_cKB, g_cNT, g_cNQ, g_cBSf);')
assert s.count(old2) == 1, s.count(old2)
s = s.replace(old2, old2 + '\n'
              '        fprintf(stderr, "BTERM wOK=%lld slot=%lld a0=%lld b0=%lld a1=%lld b1=%lld "\n'
              '                        "s8=%lld n8=%lld o0=%lld\\n",\n'
              '                g_b1, g_b2, g_b3, g_b4, g_b5, g_b6, g_b7, g_b8, g_b9);')

# 3) 在 bs 定义之后逐项记数（分项顺序与父包 L1125-1128 逐条对应）
old3 = "        g_cBS += (bs ? 1 : 0); if (!bs) { ++g_cBSf; }"
assert s.count(old3) == 1
s = s.replace(old3, old3 + "\n"
              "        { const bool t1 = wOK; const bool t2 = (nslot <= (int64_t)WSLOT);\n"
              "          const bool t3 = (a0 <= sbase); const bool t4 = (b0 >= sbase + nslot);\n"
              "          const bool t5 = (a1 <= sbase); const bool t6 = (b1 >= sbase + nslot);\n"
              "          const bool t7 = (((sbase * 8) & 31) == 0);\n"
              "          const bool t8 = (((nslot * 8) & 31) == 0);\n"
              "          const bool t9 = ((reinterpret_cast<uint64_t>(a.o0) & 31u) == 0);\n"
              "          g_b1 += (t1 ? 1 : 0); g_b2 += (t2 ? 1 : 0); g_b3 += (t3 ? 1 : 0);\n"
              "          g_b4 += (t4 ? 1 : 0); g_b5 += (t5 ? 1 : 0); g_b6 += (t6 ? 1 : 0);\n"
              "          g_b7 += (t7 ? 1 : 0); g_b8 += (t8 ? 1 : 0); g_b9 += (t9 ? 1 : 0); }")

# 4) 解析 + 打印 BTERM
old4 = "        elif ln.startswith('COND '):"
assert s.count(old4) == 1
s = s.replace(old4,
              "        elif ln.startswith('BTERM '):\n"
              "            for it in ln[6:].split():\n"
              "                k, v = it.split('=')\n"
              "                e_[k] = int(v)\n" + old4)

old5 = "    return ('%d/%d/%d/%d/%d/%d/%d/%d/%d/%d | ret=%d ub=%d wv=%d/%d bs=%d nq2=%d' % ("
assert s.count(old5) == 1
s = s.replace(old5, "    b = ' BTERM[%d/%d/%d/%d/%d/%d %d/%d/%d]' % (\n"
                    "        e_.get('wOK', -1), e_.get('slot', -1), e_.get('a0', -1),\n"
                    "        e_.get('b0', -1), e_.get('a1', -1), e_.get('b1', -1),\n"
                    "        e_.get('s8', -1), e_.get('n8', -1), e_.get('o0', -1))\n"
                    "    return b + ('%d/%d/%d/%d/%d/%d/%d/%d/%d/%d | ret=%d ub=%d wv=%d/%d bs=%d nq2=%d' % (")

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('patched ok')
