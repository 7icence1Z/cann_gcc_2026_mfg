# -*- coding: utf-8 -*-
"""修正参考模型选择点的位置（上一次打歪到 K<=0 早退分支，且 assert 因缩进子串误判）。
这次用带换行前缀的唯一锚点。"""
from pathlib import Path

p = Path(r'tools\radius_hostsim_w0.py')
s = p.read_text(encoding='utf-8')

mis = ('        const char* refEnv = getenv("RADIUS_REF");\n'
       '    const std::string refMode = (refEnv != nullptr) ? std::string(refEnv) : std::string("index");\n'
       '    std::vector<int64_t> want;\n'
       '    if (refMode == "neark")      { want = ref_run_neark(c); }\n'
       '    else if (refMode == "none")  { want = ref_run(c, 0); }\n'
       '    else if (refMode == "coord") { want = ref_run(c, 2); }\n'
       '    else                         { want = ref_run(c, 1); }\n'
       '\n')
assert mis in s, 'misplaced block'
s = s.replace(mis, '        const std::vector<int64_t> want = ref_run(c);\n', 1)

main = '\n    const std::vector<int64_t> want = ref_run(c);\n'
assert s.count(main) == 1, 'main site count=%d' % s.count(main)
switch = ('\n'
          '    const char* refEnv = getenv("RADIUS_REF");\n'
          '    const std::string refMode = (refEnv != nullptr) ? std::string(refEnv) : std::string("index");\n'
          '    std::vector<int64_t> want;\n'
          '    if (refMode == "neark")      { want = ref_run_neark(c); }\n'
          '    else if (refMode == "none")  { want = ref_run(c, 0); }\n'
          '    else if (refMode == "coord") { want = ref_run(c, 2); }\n'
          '    else                         { want = ref_run(c, 1); }\n')
s = s.replace(main, switch, 1)
p.write_text(s, encoding='utf-8', newline='\n')
print('fixed; ref switch is now at the real comparison site')
