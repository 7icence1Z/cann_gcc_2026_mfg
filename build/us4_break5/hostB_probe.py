# -*- coding: utf-8 -*-
"""[us4_break5] host 核数策略探针：**逐字抽取包里的那段代码**，喂形状表，看落点。

不重写公式（重写就会漂）。做法：从 `ops/radius/<PKG>/op_host/radius.cpp` 里按标记
`===== [v2033 · 破地板 E3]` 到 `context->SetBlockDim(block_dim);` 整段剪出来，
配上 `m / dtype_x / wide_axis / block_dim` 的声明，编成一个独立程序跑。

判据（与 `build/us4_break5/ledger.py` 的账一致）：
  * c1/c7（m=75, 单批）⇒ block_dim = **20**（不换 ⇒ 本发不动这两格）
  * c2/c8（m∈[25,30], 多批）⇒ block_dim = **10**（⌈m/10⌉=3 < ⌈m/20⌉=2+... 见 ledger）
  * wide_axis（ms 四格）⇒ 原样返回，**一个字节都不动**
用法: python -X utf8 -B build/us4_break5/hostB_probe.py [包名]
"""
import io
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKG = argv[0] if argv else 'v2033-us4-break5'
SRC = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_host', 'radius.cpp')
OUTD = os.path.join(HERE, '_hostB')
os.makedirs(OUTD, exist_ok=True)

txt = io.open(SRC, encoding='utf-8').read()
m0 = re.search(r'^ *// ===== \[v2033 · 破地板 E3\].*$', txt, re.M)
m1 = re.search(r'^ *context->SetBlockDim\(block_dim\);$', txt, re.M)
if not m0 or not m1 or m1.start() < m0.start():
    raise SystemExit('抽不到 v2033 那段（标记缺失或被改名）')
body = txt[m0.start():m1.end()]

TU = r'''
#include <cstdio>
#include <cstdint>
namespace ge { typedef int DataType; static const DataType DT_FLOAT16 = 0; }
typedef ge::DataType ge_dt;
using ge::DT_FLOAT16;
struct Ctx { int32_t v = 0; void SetBlockDim(int32_t b) { v = b; } };
static int32_t run(int64_t m, ge_dt dtype_x, bool wide_axis, int32_t block_dim_in) {
    Ctx *context = new Ctx();
    int32_t block_dim = block_dim_in;
%(body)s
    int32_t r = context->v;
    delete context;
    return r;
}
int main() {
    struct Row { const char *tag; int64_t m; ge_dt dt; bool wide; };
    Row rows[] = {
        {"c1  (m=75, fp32, single)",  75,   1, false},
        {"c7  (m=75, fp16, single)",  75,   DT_FLOAT16, false},
        {"c2  (m=25, fp32, multi)",   25,   1, false},
        {"c2  (m=28, fp32, multi)",   28,   1, false},
        {"c2  (m=30, fp32, multi)",   30,   1, false},
        {"c8  (m=25, fp16, multi)",   25,   DT_FLOAT16, false},
        {"c8  (m=28, fp16, multi)",   28,   DT_FLOAT16, false},
        {"c8  (m=30, fp16, multi)",   30,   DT_FLOAT16, false},
        {"--  (m=20, fp32)",          20,   1, false},
        {"--  (m=24, fp32)",          24,   1, false},
        {"--  (m=40, fp32)",          40,   1, false},
        {"--  (m=64, fp32)",          64,   1, false},
        {"--  (m=100, fp32)",         100,  1, false},
        {"--  (m=512, fp32)",         512,  1, false},
        {"ms  (m=1500, fp32, wide)",  1500, 1, true},
        {"ms  (m=5100, fp32, wide)",  5100, 1, true},
        {"ms  (m=5100, fp16, wide)",  5100, DT_FLOAT16, true},
        {"edge(m=0, fp32)",           0,    1, false},
    };
    printf("%%-28s %%6s %%8s %%10s %%s\n", "形状", "m", "B(可用核)", "B(本包)", "B(父包台阶)");
    for (auto &r : rows) {
        int64_t m = r.m;
        if (m < 0) m = 0;
        int32_t allowed = (int32_t)((m > 0 && m < 40) ? m : (m > 0 ? 40 : 1));  // host L164-167
        int32_t got = run(r.m, r.dt, r.wide, allowed);
        // 对照：父包 v2031 的台阶 `us_cap = (m>0 && m<=24) ? 8 : 20`
        int32_t old_cap = (r.m > 0 && r.m <= 24) ? 8 : 20;
        int32_t old = r.wide ? allowed : old_cap;
        if (old > allowed) old = allowed;
        if (old < 1) old = 1;
        printf("%%-28s %%6lld %%8d %%10d %%d\n", r.tag, (long long)r.m, allowed, got, old);
    }
    return 0;
}
''' % {'body': body}

cxx = os.path.join(OUTD, '_hostB_%s.cpp' % PKG)
exe = os.path.join(OUTD, '_hostB_%s.exe' % PKG)
with io.open(cxx, 'w', encoding='utf-8', newline='\n') as f:
    f.write(TU)
GXX = r'C:\mingw64\bin\g++.exe'
p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, cxx],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
if p.returncode != 0:
    sys.stderr.write((p.stdout or '') + (p.stderr or ''))
    raise SystemExit('编译失败')
print('== host 核数策略落点：%s（代码逐字抽自 L%d–L%d）=='
      % (PKG, txt[:m0.start()].count('\n') + 1, txt[:m1.start()].count('\n') + 1))
r = subprocess.run([exe], capture_output=True, text=True, encoding='utf-8', errors='replace')
print(r.stdout)
print('读数解释：B(final) 是本包的落点，B(20 对照) 是父包 v2031 的 `m<=24?8:20` 台阶。')
print('⇒ 只有 c2/c8 那一档被改写；c1/c7 与 wide_axis 全部原样。**这是 host 决策，不是性能读数。**')
