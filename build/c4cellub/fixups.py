import io, os, shutil

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def rd(p):
    return io.open(p, encoding='utf-8', newline='').read()


def wr(p, s):
    io.open(p, 'w', encoding='utf-8', newline='\n').write(s)


# 1) 熔断开关（默认关：语义未定案前不许接管生产路径）
snip = os.path.join(ROOT, 'build', 'c4cellub', 'snippet_ub2d.hpp')
t = rd(snip)
if 'RadiusCub2DOn' not in t:
    a = 'template <int DD, bool FP16>'
    i = t.find(a)
    assert i > 0, 'template anchor'
    t = t[:i] + '// 熔断开关：语义未定案前恒关（打开后本臂才会接管 c4 形态）\nstatic constexpr bool RadiusCub2DOn = false;\n\n' + t[i:]
    wr(snip, t)
    print('snippet: flag added')

# 2) 分发行加开关
re_ = os.path.join(ROOT, 'build', 'c4cellub', 'reinsert.py')
s = rd(re_)
old = "disp = indent + 'if (RadiusCellUB2D<2, false>(args_)) { return; }'"
new = "disp = indent + 'if (RadiusCub2DOn && RadiusCellUB2D<2, false>(args_)) { return; }'"
if old in s:
    assert s.count(old) == 1
    wr(re_, s.replace(old, new))
    print('reinsert: switch added')

# 3) 清掉 __pycache__（本轮 python 手动运行产生，不在允许新增区）
for base in ('build', 'ops', 'handoff'):
    d = os.path.join(ROOT, base)
    for cur, dirs, _files in os.walk(d):
        for name in list(dirs):
            if name == '__pycache__':
                p = os.path.join(cur, name)
                assert os.path.basename(p) == '__pycache__'
                shutil.rmtree(p, ignore_errors=True)
                dirs.remove(name)
print('pycache cleaned')
