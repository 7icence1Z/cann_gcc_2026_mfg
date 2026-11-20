"""生成 v281-midsecond：v280 的单变量再切一刀（[m/2, 3m/4) 才写 i）。"""
import io, os, shutil, hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v280-secondhalf')
DST = os.path.join(ROOT, 'ops', 'radius', 'v281-midsecond')

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
print('copied ->', DST)

kpath = os.path.join(DST, 'op_kernel', 'radius.cpp')
raw = open(kpath, 'rb').read()
assert raw.count(b'\r\n') == 0, 'CRLF!'
text = raw.decode('utf-8')
lines = text.split('\n')
orig_nlines = len(lines)

# 定位注释块起点与 if (probe) {
i0 = None
for n, ln in enumerate(lines):
    if '原有写法全部作废' in ln:
        i0 = n
        break
assert i0 is not None, '找不到 v280 注释块锚点'
assert i0 > 150, ('锚点太靠前，疑撞上顶部注释', i0)

i1 = None
for n in range(i0, len(lines)):
    if lines[n].strip() == 'if (probe) {':
        i1 = n
        break
assert i1 is not None, '找不到 if (probe) 锚点'

new_comment = [
    '    // [v281] 中段探针：命中/空槽的**原有写法全部作废**，每个槽写成 (中段 ? i : -2, -2)。',
    '    // ★ [v281] 后半区二分（第 96 炮）—— 只把 v280 的剖分点再切一刀：`i*2 >= m` 之上再加 `i*4 < 3m`。',
    '    //   已知两发（读数都精确落在 1/40 格点，都是单变量）：',
    '    //     v279 前一半 [0,10)   ⇒ 9 个查询的 row0 对（读数 0.225）；',
    '    //     v280 后一半 [10,20)  ⇒ 4 个查询的 row0 对（读数 0.100）。',
    '    //   ⚠️ 两次是**不同抽签** ⇒ 不许相加成 13；只许各自引用、各自成块。',
    '    //   本发问：[10,20) 里那 4 个，集中在 [10,15) 还是 [15,20)？',
    '    //   `-2` 既不在 [-1,n) 也不在 [-1,m) ⇒ 写 -2 的槽永不命中 ⇒ matched = c3*k、E = m*k',
    '    //   ⇒ p = c3/(2m) = c3/40，与 K / E / n / D / bx / by 全部无关。',
    '    //   预登记（m = 20 ⇒ 读数必须是 0.025 的整数倍，0.000 … 0.100）：',
    '    //     c3 = 4（0.100）⇒ 4 个全在 [10,15) ⇒ 后半区"前段对、后段全错"，边界在 i = 15 附近；',
    '    //     c3 = 0（0.000）⇒ 4 个全在 [15,20) ⇒ 形状反过来；',
    '    //     c3 = 1..3（0.025 / 0.050 / 0.075）⇒ 交错 ⇒ 继续二分。',
    '    //   用例 1 安全：门控 `!(bx<=1 && by<=1 && m*k==2400)` 把它关掉，走 v218 原路径（已 Pass 90+ 次）。',
]
lines[i0:i1] = new_comment

# 替换探针体里的两行
body_start = None
for n in range(i0, len(lines)):
    if lines[n].strip() == 'if (probe) {':
        body_start = n
        break
assert body_start is not None

repl = {
    'const bool secondHalf = (i * 2 >= m);':
        'const bool midBand = (i * 2 >= m) && (i * 4 < m * 3);   // [m/2, 3m/4)，m=20 ⇒ i ∈ [10,15)',
    'o0[slot + c] = secondHalf ? i : -2;':
        'o0[slot + c] = midBand ? i : -2;',
}
done = set()
for n in range(body_start, min(body_start + 40, len(lines))):
    stripped = lines[n].strip()
    for old, new in repl.items():
        if stripped.startswith(old):
            indent = lines[n][:len(lines[n]) - len(lines[n].lstrip())]
            comment = ''
            if '//' in lines[n] and old.endswith(';'):
                # 保留行尾注释（第二行才带语义注释）
                tail = lines[n].split('//', 1)
                if len(tail) == 2 and old in ('o0[slot + c] = secondHalf ? i : -2;',):
                    comment = '  // 中段之外：-2 永不命中'
            lines[n] = indent + new + comment
            done.add(old)
assert done == set(repl.keys()), ('未替换:', set(repl.keys()) - done)

new_text = '\n'.join(lines)
assert abs(len(lines) - orig_nlines) <= 2, ('行数不守恒，疑误删', len(lines), orig_nlines)
assert 'secondHalf' not in new_text, '还有 secondHalf 残留'
assert new_text.count('midBand') == 2, ('midBand 出现次数异常', new_text.count('midBand'))
assert 'firstHalf' not in new_text
assert '\r' not in new_text

open(kpath, 'wb').write(new_text.encode('utf-8'))
print('kernel bytes =', len(new_text.encode('utf-8')))
print('kernel md5   =', hashlib.md5(new_text.encode('utf-8')).hexdigest())

for n in range(body_start, body_start + 12):
    print('%4d %s' % (n + 1, lines[n]))
