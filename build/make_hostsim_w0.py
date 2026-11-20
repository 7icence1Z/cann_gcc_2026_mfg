# -*- coding: utf-8 -*-
"""生成 tools/radius_hostsim_w0.py：把 hostsim 的参考实现从「按批窗 [px[b],px[b+1])」
改成 **v12 已证实的 golden 语义「全量窗 [0,N)」**，并额外提供一个可选的
「最近-K」参考（环境变量 RADIUS_REF=neark 打开），用来验证 v14 的密集分支。

用途：恢复本地可用的可信判据。原工具对多批用例已经不准（v12 实测线上 Pass、本地 64 FAIL）。
生成物只读改字符串，不改原文件。
"""
from pathlib import Path

src = Path(r'tools\radius_hostsim.py')
dst = Path(r'tools\radius_hostsim_w0.py')
s = src.read_text(encoding='utf-8')

# ---- 1) 窗口改全量 ----
old_win = "        const int64_t yb = c.py[b], ye = c.py[b + 1];\n        const int64_t xb = c.px[b], xe = c.px[b + 1];"
assert old_win in s, 'window block'
new_win = ("        const int64_t yb = c.py[b], ye = c.py[b + 1];\n"
           "        // [w0] golden 实测语义：x 扫描窗是全量 [0, N)，与批指针无关（v12 线上 Pass 证明）\n"
           "        const int64_t xb = 0, xe = c.N;")
s = s.replace(old_win, new_win, 1)

# ---- 2) 追加「最近-K」参考，用 RADIUS_REF=neark 切换 ----
anchor = "static int g_fail = 0;      // 放在 run_kernel 之前: 它要报越界"
assert anchor in s
neark = r'''// [w0] 「最近-K」参考：命中数 > K 时保留 d2 最小的 K 个，输出仍按 j 升序。
//   RADIUS_REF=neark 时 check() 用它替代 ref_run。
static std::vector<int64_t> ref_run_neark(const CaseIn& c) {
    const int64_t E = c.M * c.K;
    std::vector<int64_t> out(2 * E, -1);
    if (c.K <= 0 || c.M <= 0) return out;
    const float r2 = c.r * c.r;
    for (int64_t i = 0; i < c.M; ++i) {
        std::vector<std::pair<float, int64_t> > hit;
        if (c.r > 0.0f) {
            for (int64_t j = 0; j < c.N; ++j) {
                float d2 = 0.0f;
                for (int64_t d = 0; d < c.D; ++d) {
                    const float a = rd(c, c.xbuf, j, d) - rd(c, c.ybuf, i, d);
                    d2 = (d == 0) ? (a * a) : (d2 + a * a);
                }
                if (!(d2 <= r2)) continue;
                if (c.ign && j == i) continue;
                hit.push_back(std::make_pair(d2, j));
            }
        }
        // 稳定选择：d2 相同保留先扫到的（等价 j 升序）
        std::stable_sort(hit.begin(), hit.end(),
                         [](const std::pair<float, int64_t>& x, const std::pair<float, int64_t>& y) {
                             return x.first < y.first;
                         });
        if ((int64_t)hit.size() > c.K) hit.resize((size_t)c.K);
        std::sort(hit.begin(), hit.end(),
                  [](const std::pair<float, int64_t>& x, const std::pair<float, int64_t>& y) {
                      return x.second < y.second;
                  });
        for (size_t t = 0; t < hit.size(); ++t) {
            out[i * c.K + (int64_t)t] = i;
            out[E + i * c.K + (int64_t)t] = hit[t].second;
        }
    }
    return out;
}

'''
s = s.replace(anchor, neark + anchor, 1)

# ---- 3) check() 里按环境变量选参考 ----
old_ref = "    const std::vector<int64_t> want = ref_run(c);"
if old_ref not in s:
    # 打印实际调用点，便于人工核对
    import re
    for m in re.finditer(r'.*ref_run\(c\).*', s):
        print('CALL SITE:', m.group(0).strip())
    raise SystemExit('ref_run call site not found as expected')
new_ref = ("    static const bool kNearK = (getenv(\"RADIUS_REF\") != nullptr && std::string(getenv(\"RADIUS_REF\")) == \"neark\");\n"
           "    const std::vector<int64_t> want = kNearK ? ref_run_neark(c) : ref_run(c);")
s = s.replace(old_ref, new_ref, 1)

if '#include <algorithm>' not in s:
    s = s.replace('#include <cstdint>', '#include <cstdint>\n#include <algorithm>', 1)

dst.write_text(s, encoding='utf-8', newline='\n')
print('written', dst, len(s.encode('utf-8')), 'bytes')
