# -*- coding: utf-8 -*-
"""修正 extend_ref.py 打歪的位置：参考模型选择必须落在 check() 的主比较点（缩进 4 空格那处），
而不是 `K <= 0` 早退分支（缩进 8 空格）里的同名行。"""
from pathlib import Path

p = Path(r'tools\radius_hostsim_w0.py')
s = p.read_text(encoding='utf-8')

misplaced = """        const char* refEnv = getenv("RADIUS_REF");
    const std::string refMode = (refEnv != nullptr) ? std::string(refEnv) : std::string("index");
    std::vector<int64_t> want;
    if (refMode == "neark")      { want = ref_run_neark(c); }
    else if (refMode == "none")  { want = ref_run(c, 0); }
    else if (refMode == "coord") { want = ref_run(c, 2); }
    else                         { want = ref_run(c, 1); }

"""
assert misplaced in s, 'misplaced block not found'
s = s.replace(misplaced, '        const std::vector<int64_t> want = ref_run(c);\n', 1)

main_site = '    const std::vector<int64_t> want = ref_run(c);\n'
assert s.count(main_site) == 1, 'main site count = %d' % s.count(main_site)
switch = """    const char* refEnv = getenv("RADIUS_REF");
    const std::string refMode = (refEnv != nullptr) ? std::string(refEnv) : std::string("index");
    std::vector<int64_t> want;
    if (refMode == "neark")      { want = ref_run_neark(c); }
    else if (refMode == "none")  { want = ref_run(c, 0); }
    else if (refMode == "coord") { want = ref_run(c, 2); }
    else                         { want = ref_run(c, 1); }
"""
s = s.replace(main_site, switch, 1)
p.write_text(s, encoding='utf-8', newline='\n')
print('fixed,', len(s.encode('utf-8')), 'bytes')
