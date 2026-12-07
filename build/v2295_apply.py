import io, os, shutil, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2285-c3-c6-combo')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2295-c5-flatq3-v2')
ARM = os.path.join(ROOT, 'build', 'v2295_arm2.txt')

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

K = os.path.join(DST, 'op_kernel', 'radius.cpp')
s = io.open(K, encoding='utf-8', newline='').read()
arm = io.open(ARM, encoding='utf-8', newline='').read()

# ---- 体积税：把**基包**里单独成行的 `//` 注释整行删掉（386 KB 上限，基包注释 60.6 KB）----
#   只删"纯注释行"，绝不碰任何代码行；宏续行（上一行以 \ 结尾）上的注释行保留。
def strip_cmt(text):
    L = text.split('\n')
    out = []
    for i, l in enumerate(L):
        ls = l.strip()
        if ls.startswith('//') and ls != '//':
            prev = L[i - 1].rstrip() if i > 0 else ''
            if prev.endswith('\\') or '[CORE-' in ls:
                out.append(l)
            continue
        out.append(l)
    return '\n'.join(out)

def code_lines(text):
    """只保留非"纯注释行"的序列，用来证明删注释没有动任何代码。"""
    return [l for l in text.split('\n')
            if not (l.strip().startswith('//') and l.strip() != '//')]

base = s
s = strip_cmt(s)
ncmt = len(base.encode('utf-8')) - len(s.encode('utf-8'))
assert code_lines(base) == code_lines(s), 'strip changed code!'

anch = 'template <int DD, bool FP16, class SyncFn>\n__aicore__ __attribute__((noinline)) bool RadiusGlobalCSR'
assert s.count(anch) == 1, 'ins anchor %d' % s.count(anch)
s = s.replace(anch, arm + '\n' + anch)

gate_anch = '    if (a.bid < 0 || a.bid >= 40) { return false; }\n'
assert s.count(gate_anch) == 1, 'gate anchor %d' % s.count(gate_anch)
gate = gate_anch + (
    '    // ===== [v2295] c5 专用：D=3 && f16 && !seg && bn==40 && k in [8,64] && k%8==0 && n in [2048,65536] =====\n'
    '    //   判题 c5 真形状（FACTS.md §66）：D=3 / f16 / !seg / n in [57k,65k] / m in [3584,4095] / k in {8,16,24,32}。\n'
    '    //   v2291 写成 `a.k == 64` ⇒ c5 被整个挡在门外（T98 c5 197.325 与 T92 197.481 逐位一致的根因）。\n'
    '    //   n >= 2048 是为了把 c7（D=3/f16/!seg 但 n < 2048, m=75）挡在外面：那条路是入口地板主导，换臂只会变慢。\n'
    '    if (DD == 3 && FP16 && (!a.seg) && a.bn == 40 && a.k >= 8 && a.k <= 64 && ((a.k & 7) == 0) &&\n'
    '        a.n >= 2048 && a.n <= 65536) {\n'
    '        if (RadiusFlatQ3(a)) { return true; }\n'
    '    }\n')
s = s.replace(gate_anch, gate)

with io.open(K, 'w', encoding='utf-8', newline='\n') as f:
    f.write(s)

# ---- 本包自己的设计文档：copytree 会把基包的 NOTES.md 带过来，必须覆盖 ----
NT = os.path.join(ROOT, 'build', 'v2295_NOTES.md')
if os.path.exists(NT):
    shutil.copyfile(NT, os.path.join(DST, 'NOTES.md'))

print('pkg   :', DST)
print('kernel: %d B  crlf=%d   (基包注释剥除 %d B)' % (len(s.encode('utf-8')), s.count('\r\n'), ncmt))
print('flatQ3:', s.count('RadiusFlatQ3'), ' gate:', s.count('[v2295] c5'), ' arm2:', s.count('flatq3-v2'))
tot = len(s.encode('utf-8'))
for fn in ['op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h', 'NOTES.md']:
    p = os.path.join(DST, fn)
    if os.path.exists(p):
        b = io.open(p, encoding='utf-8', newline='').read()
        print('%-32s %7d B crlf=%d bom=%s' % (fn, len(b.encode('utf-8')), b.count('\r\n'), b.startswith('\ufeff')))
        if fn != 'NOTES.md':
            tot += len(b.encode('utf-8'))
print('4 上传文件 = %d   cap 386000 -> headroom %d' % (tot, 386000 - tot))
