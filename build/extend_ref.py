# -*- coding: utf-8 -*-
"""扩展 tools/radius_hostsim_w0.py 的参考模型：RADIUS_REF ∈ {index(默认), none, neark, coord}

  index : 服务契约卡写法「ignore_same_index ⇒ 剔除 j == i」（本轮之前的模型）
  none  : 完全不剔除（v15 的实测语义，线上让 TP2 精度 0.4125 -> 0.49375）
  neark : 最近 K
  coord : **v18 的假设** —— 剔除「x[j] 与 y[i] 坐标完全相同」的点对（不是序号相同）

  gate 用 `--ref` 选择，确保每个变体都对着**它自己声明的语义**做本地回归。
"""
from pathlib import Path

p = Path(r'tools\radius_hostsim_w0.py')
s = p.read_text(encoding='utf-8')

# 1) 把 check() 里单一开关改成三档
old = ('    static const bool kNearK = (getenv("RADIUS_REF") != nullptr && std::string(getenv("RADIUS_REF")) == "neark");\n'
       '    const std::vector<int64_t> want = kNearK ? ref_run_neark(c) : ref_run(c);')
assert old in s, 'switch site'
new = ('    const char* refEnv = getenv("RADIUS_REF");\n'
       '    const std::string refMode = (refEnv != nullptr) ? std::string(refEnv) : std::string("index");\n'
       '    std::vector<int64_t> want;\n'
       '    if (refMode == "neark")      { want = ref_run_neark(c); }\n'
       '    else if (refMode == "none")  { want = ref_run(c, 0); }\n'
       '    else if (refMode == "coord") { want = ref_run(c, 2); }\n'
       '    else                         { want = ref_run(c, 1); }\n')
s = s.replace(old, new, 1)

# 2) ref_run 增加 ignMode 参数：0=不剔除 1=序号相同 2=坐标相同
old2 = 'static std::vector<int64_t> ref_run(const CaseIn& c) {'
assert old2 in s, 'ref_run sig'
new2 = 'static std::vector<int64_t> ref_run(const CaseIn& c, int ignMode = 1) {'
s = s.replace(old2, new2, 1)

old3 = """                    if (d2 <= r2) {
                        if (c.ign && j == i) continue;"""
assert old3 in s, 'ign test'
new3 = """                    if (d2 <= r2) {
                        if (c.ign && ignMode != 0) {
                            if (ignMode == 1) { if (j == i) continue; }
                            else {
                                bool same = true;
                                for (int64_t d = 0; d < c.D; ++d) {
                                    if (rd(c, c.xbuf, j, d) != rd(c, c.ybuf, i, d)) { same = false; break; }
                                }
                                if (same) continue;
                            }
                        }"""
s = s.replace(old3, new3, 1)

p.write_text(s, encoding='utf-8', newline='\n')
print('hostsim_w0 patched,', len(s.encode('utf-8')), 'bytes')
