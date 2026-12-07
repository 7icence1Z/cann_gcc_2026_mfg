# -*- coding: utf-8 -*-
"""给 vsprobe.py 加 MTE2 事件计数 + 「SetFlag<MTE2_V> 时已发射的 MTE2 次数」。
机制判别量：父包 = 2（x + y 都已发），本包 = 1（只有 x）。计数相同 ⇒ 机制没跑。"""
import io

p = 'build/uslean8/vsprobe.py'
s = io.open(p, encoding='utf-8', newline='').read()
n0 = len(s)

# A. DECL 计数器
old = "    'static long long g_mte2v_set=0; '"
if old not in s:
    anc = "    'static long long g_vs_sf_vs=0, g_vs_wf_vs=0, g_vs_sf_sv=0, g_vs_wf_sv=0; '"
    assert s.count(anc) == 1, 'DECL 锚点不唯一'
    s = s.replace(anc, anc + "\n"
                  "    'static long long g_mte2v_set=0, g_mte2v_wf=0, g_mte2s_set=0, g_mte2s_wf=0; '\n"
                  "    'static long long g_vs_mte2_issue=0; static long long g_at1=-1; '")

# B. SetFlag / WaitFlag 分支
old_sf = ("'else if (E == HardEvent::S_V) { ++g_vs_sv; ++g_vs_sf_sv; } }'),")
new_sf = ("'else if (E == HardEvent::S_V) { ++g_vs_sv; ++g_vs_sf_sv; } '\n"
          " 'else if (E == HardEvent::MTE2_V) { ++g_mte2v_set; if (g_at1 < 0) { g_at1 = g_vs_mte2_issue; } } '\n"
          " 'else if (E == HardEvent::MTE2_S) { ++g_mte2s_set; } }'),")
assert s.count(old_sf) == 1, 'SetFlag 锚点不唯一'
s = s.replace(old_sf, new_sf)

old_wf = ("'else if (E == HardEvent::S_V) { ++g_vs_wf_sv; } }'),")
new_wf = ("'else if (E == HardEvent::S_V) { ++g_vs_wf_sv; } '\n"
          " 'else if (E == HardEvent::MTE2_V) { ++g_mte2v_wf; } '\n"
          " 'else if (E == HardEvent::MTE2_S) { ++g_mte2s_wf; } }'),")
assert s.count(old_wf) == 1, 'WaitFlag 锚点不唯一'
s = s.replace(old_wf, new_wf)

# C. MTE2 发射计数（只数 GM->UB 的两条：DataCopy / DataCopyPad）
seed = "SHIM_PAIRS = [\n"
assert s.count(seed) == 1
mte2_pairs = (
    "    ('    ++g_n_dcc; ++g_n_dc;',\n"
    "     '    ++g_n_dcc; ++g_n_dc; ++g_vs_mte2_issue;'),\n"
    "    ('    (void)pp;\\n    ++g_n_dc;',\n"
    "     '    (void)pp;\\n    ++g_n_dc; ++g_vs_mte2_issue;'),\n")
s = s.replace(seed, seed + mte2_pairs)

# D. 总打印
old_pr = ("'    for (int pt = 0; pt < g_pt_n; ++pt)\\n'")
new_pr = ("'    fprintf(stderr, \"M2 setv=%lld wfv=%lld sets=%lld wfs=%lld at1=%lld mte2=%lld\\\\n\",\\n'\n"
          "    '            g_mte2v_set, g_mte2v_wf, g_mte2s_set, g_mte2s_wf, g_at1, g_vs_mte2_issue);\\n'\n"
          "    '    for (int pt = 0; pt < g_pt_n; ++pt)\\n'")
assert s.count(old_pr) == 1, 'PT 打印锚点不唯一'
s = s.replace(old_pr, new_pr)

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('ok bytes %d -> %d, CR %d' % (n0, len(s), s.count('\r')))
