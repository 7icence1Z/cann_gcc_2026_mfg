import io

s = io.open('devlab_tmp/v2641_suitevec.py', encoding='utf-8').read()
s = s.replace("HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'build')",
              "HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'build')")
s = s.replace("OUTD = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_suite')",
              "OUTD = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '_suite')")
s = s.replace("assert os.path.isfile(KERNEL), KERNEL",
              "assert os.path.isfile(KERNEL), KERNEL\nTAGN = os.path.basename(PKG).replace('.cpp', '')")
s = s.replace("PKG, tag))", "TAGN, tag))")
s = s.replace("(PKG, tag))", "(TAGN, tag))")
s = s.replace("(PKG, name))", "(TAGN, name))")
s = s.replace("'%s_%s.exe' % (PKG, tag)", "'%s_%s.exe' % (TAGN, tag)")
s = s.replace("'%s.%s.A.txt' % (PKG, name)", "'%s.%s.A.txt' % (TAGN, name)")
s = s.replace("'%s.%s.B.txt' % (PKG, name)", "'%s.%s.B.txt' % (TAGN, name)")
s = s.replace("print('== \u5957\u4ef6\uff1a%s   (%d \u4e2a\u7528\u4f8b \u00d7 2 \u5217) ==' % (PKG, len(CASES)))",
              "print('== \u5957\u4ef6\uff1a%s   (%d \u4e2a\u7528\u4f8b \u00d7 2 \u5217) ==' % (TAGN, len(CASES)))")
# shim2dt.h 缺 Sort32/MrgSort/MrgSortSrcList（父包 v2571-yub 逐字同缺）：
# 用 build/v2608/sort_stub.h 的空桩补上，只为让 RADIUS_HAVE_VEC 列编过。
s = s.replace("    core = ab.SIM.extract_core(KERNEL)",
              "    stub = io.open(os.path.join(ROOT, 'build', 'v2608', 'sort_stub.h'), encoding='utf-8').read()\n"
              "    core = ab.SIM.extract_core(KERNEL)")
s = s.replace("        shim,\n", "        shim,\n        stub,\n")
io.open('devlab_tmp/v2657q2x/suite_run.py', 'w', encoding='utf-8', newline='\n').write(s)
print('written', len(s))
for ln in s.split('\n'):
    if 'PKG' in ln and 'TAGN' not in ln and 'argv' not in ln:
        print('LEFTOVER:', ln)
