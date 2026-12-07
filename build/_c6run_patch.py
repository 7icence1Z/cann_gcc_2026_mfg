import io
p = 'build/c6run_probe.py'
s = io.open(p, encoding='utf-8').read()
s = s.replace(".replace('_X_l8', '_p_l8').replace('_X_l32', '_p_l32').replace('_X_el', '_p_el')",
              ".replace('_X_l8', '_p_l8').replace('_X_l32', '_p_l32').replace('_X_el', '_p_el')"
              ".replace('_X_seen', '_p_seen').replace('_X_dist', '_p_dist').replace('_X_cid', 'cid')")
s = s.replace(".replace('_X_l8', '_q_l8').replace('_X_l32', '_q_l32').replace('_X_el', '_q_el')",
              ".replace('_X_l8', '_q_l8').replace('_X_l32', '_q_l32').replace('_X_el', '_q_el')"
              ".replace('_X_seen', '_q_seen').replace('_X_dist', '_q_dist').replace('_X_cid', 'cid')")
s = s.replace("     '    int32_t _q_el = 0, _q_prev = -2, _q_rl = 0;\\n'",
              "     '    int32_t _q_el = 0, _q_prev = -2, _q_rl = 0, _q_dist = 0;\\n'\n"
              "     '    static thread_local unsigned char _q_seen[8192];\\n'\n"
              "     '    for (int32_t _z2 = 0; _z2 < 8192; ++_z2) { _q_seen[_z2] = 0; }\\n'")
s = s.replace("'      __atomic_fetch_add(&g_p_l32, l32, __ATOMIC_RELAXED); }\\n'",
              "'      __atomic_fetch_add(&g_p_l32, l32, __ATOMIC_RELAXED);\\n'\n"
              "     '      __atomic_fetch_add(&g_p_dist, _p_dist, __ATOMIC_RELAXED); }\\n'")
s = s.replace("'      __atomic_fetch_add(&g_q_l32, l32, __ATOMIC_RELAXED); }\\n'",
              "'      __atomic_fetch_add(&g_q_l32, l32, __ATOMIC_RELAXED);\\n'\n"
              "     '      __atomic_fetch_add(&g_q_dist, _q_dist, __ATOMIC_RELAXED); }\\n'")
s = s.replace("""            print('   %-22s 元素/核=%.1f  run/核=%.2f  平均段长=%.2f'
                  % (lab, st.get(pfx + '_el', 0) / float(BN), run / float(BN), el / float(run)))""",
              """            print('   %-22s 元素/核=%.1f  run/核=%.2f  平均段长=%.2f  每核不同格=%.1f  每(核,格)元素=%.2f'
                  % (lab, st.get(pfx + '_el', 0) / float(BN), run / float(BN), el / float(run),
                     st.get(pfx + '_dist', 0) / float(BN),
                     st.get(pfx + '_el', 0) / float(st.get(pfx + '_dist', 1) or 1)))""")
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('patched ok')
