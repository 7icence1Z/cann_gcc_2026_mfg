import io, re
p = 'build/v1988_c6_lanes.py'
s = io.open(p, encoding='utf-8').read()
s = s.replace('''DUMP = ('\\nstruct VDump { ~VDump(){ fprintf(stderr,"[C] L=%lld S=%lld T0=%lld T1=%lld T2=%lld SL=%lld Q=%lld\\\\n",'
        'gL,gS,gT0,gT1,gT2,gSL,gQ);} };\\n'
        'static long long gL=0,gS=0,gT0=0,gT1=0,gT2=0,gSL=0,gQ=0;\\nstatic VDump g_vdump;\\n')''',
'''DUMP = ('static long long gL=0,gS=0,gT0=0,gT1=0,gT2=0,gSL=0,gQ=0;\\n'
        'struct VDump { ~VDump(){ fprintf(stderr,"[C] L=%lld S=%lld T0=%lld T1=%lld T2=%lld SL=%lld Q=%lld\\\\n",'
        'gL,gS,gT0,gT1,gT2,gSL,gQ);} };\\n'
        'static VDump g_vdump;\\n')''')
s = s.replace("""        out = out.replace('__aicore__ inline void RadiusUbScan(',
                          DUMP + '__aicore__ inline void RadiusUbScan(', 1)""", "")
s = s.replace("""    out = src.replace('__aicore__ inline void RadiusUbScan(',
                      DUMP + '__aicore__ inline void RadiusUbScan(', 1)""",
              "    out = src")
s = s.replace("""    out = src.replace('__aicore__ inline bool RadiusUbDirect(',
                      DUMP + '__aicore__ inline bool RadiusUbDirect(', 1)""",
              "    out = src")
s = s.replace("""         '#define RADIUS_HAVE_VEC 1\\n',
         '#include "%s"\\n' % kpath.replace(chr(92), '/'),""",
              """         '#define RADIUS_HAVE_VEC 1\\n', DUMP,
         '#include "%s"\\n' % kpath.replace(chr(92), '/'),""")
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('DUMP' in s, s.count('static VDump g_vdump'))
