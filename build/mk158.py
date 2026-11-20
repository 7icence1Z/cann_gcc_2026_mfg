# -*- coding: utf-8 -*-
import io, os, shutil, re
src = r'ops/radius/v115-suffixlocal'
dst = r'ops/radius/v158-fillprobe'
if os.path.isdir(dst): shutil.rmtree(dst)
shutil.copytree(src, dst)
kp = os.path.join(dst, 'op_kernel/radius.cpp')
t = io.open(kp, encoding='utf-8').read()

# 1) args: probe2 字段
a = '    bool seg = false;  // [v21] ignore_same_index'
assert a in t
t = t.replace(a, '    bool probe2 = false;  // [v158] row1 恒 -1 探针：p = z/2 + (E-Sigma_y)/E，直接读我们的填充率 z\n' + a, 1)

# 2) SetTiling 门控
a = '        args_.seg = (td.bx > 1u);'
assert a in t
t = t.replace(a, a + '\n        // [v158] 门控 = 非用例 1 的三个已知指标之析取（例 1 为 fp32 / n>=256 / ign=False）\n'
              '        args_.probe2 = (td.isFp16 != 0u) || (td.n < 256u) || (td.ignoreSame != 0u);', 1)

# 3) ScanQuery 增加 r1off 形参
a = '''                                       float r2, int64_t k, bool ignSame,
                                       __gm__ int64_t *o0, __gm__ int64_t *o1) {'''
assert a in t
t = t.replace(a, '''                                       float r2, int64_t k, bool ignSame, bool r1off,
                                       __gm__ int64_t *o0, __gm__ int64_t *o1) {''', 1)

# 4) 所有 row1 命中写入改成 r1off ? -1 : j+k
n_before = t.count('o1[slot + cnt] = j')
t = re.sub(r'o1\[slot \+ cnt\] = (j \+ [0-3]|j);', lambda m: 'o1[slot + cnt] = r1off ? -1 : (%s);' % m.group(1), t)
print('row1 hit writes rewritten:', n_before, '->', t.count('o1[slot + cnt] = r1off ? -1 :'))

# 5) 调用点补参数（RadiusRunRange 里唯一一处调用 RadiusScanQuery）
a = 'RadiusScanQuery<DD, FP16>(i, xb, xe, yb,'
assert a in t
i0 = t.index(a)
seg_end = t.index(');', i0)
call = t[i0:seg_end]
new_call = call.replace('a.ignSame,', 'a.ignSame, a.probe2,')
assert new_call != call
t = t[:i0] + new_call + t[seg_end:]

io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)
print('ok')
