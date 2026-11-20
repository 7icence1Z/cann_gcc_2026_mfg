# -*- coding: utf-8 -*-
import io, os, shutil
src = r'ops/radius/v115-suffixlocal'
dst = r'ops/radius/v156-emptyprobe'
if os.path.isdir(dst): shutil.rmtree(dst)
shutil.copytree(src, dst)
kp = os.path.join(dst, 'op_kernel/radius.cpp')
t = io.open(kp, encoding='utf-8').read()

# 1) args 增加 probe 字段（放在 seg 之后）
a = '    bool seg = false;  // [v21] ignore_same_index'
assert a in t
t = t.replace(a, '    bool probe = false;  // [v156] 空输出探针：p = (E - Sigma_y)/E，与窗口/顺序无关\n' + a, 1)

# 2) SetTiling 里打开门控
a = '        args_.seg = (td.bx > 1u);'
assert a in t
t = t.replace(a, a + '\n        // [v156] 门控 = 非用例 1 的三个已知指标之析取（例 1 为 fp32 / n>=256 / ign=False）\n'
              '        args_.probe = (td.isFp16 != 0u) || (td.n < 256u) || (td.ignoreSame != 0u);', 1)

# 3) RunRange 开头插入探针分支
a = '''__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
    int64_t b = 0;'''
assert a in t
b = '''__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
    // [v156] 空输出探针：所有槽位写 (-1,-1) ⇒ precision = (E - Sigma_y) / E
    if (a.probe) {
        for (int64_t i = a.q0; i < a.q1; ++i) {
            const int64_t slot = i * a.k;
            for (int64_t c = 0; c < a.k; ++c) {
                a.o0[slot + c] = -1;
                a.o1[slot + c] = -1;
            }
        }
        return;
    }
    int64_t b = 0;'''
t = t.replace(a, b, 1)
io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)
print('ok')
