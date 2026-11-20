"""生成 v282-lastquarter：v281 的单变量（band 换成最后四分之一）。"""
import os, shutil, hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v281-midsecond')
DST = os.path.join(ROOT, 'ops', 'radius', 'v282-lastquarter')

os.makedirs(DST, exist_ok=True)
for dirpath, dirnames, filenames in os.walk(SRC):
    rel = os.path.relpath(dirpath, SRC)
    tgt = os.path.join(DST, rel) if rel != '.' else DST
    os.makedirs(tgt, exist_ok=True)
    for fn in filenames:
        if rel == '.' and fn == 'NOTES.md':
            continue          # v282 的 NOTES 已单独写好（预登记）
        shutil.copy2(os.path.join(dirpath, fn), os.path.join(tgt, fn))
print('copied ->', DST)

kpath = os.path.join(DST, 'op_kernel', 'radius.cpp')
raw = open(kpath, 'rb').read()
assert raw.count(b'\r\n') == 0, 'CRLF!'
text = raw.decode('utf-8')
lines = text.split('\n')
orig_n = len(lines)

i0 = None
for n, ln in enumerate(lines):
    if '// [v281] 中段探针' in ln:
        i0 = n
        break
assert i0 is not None and i0 > 150, ('锚点异常', i0)

i1 = None
for n in range(i0, len(lines)):
    if lines[n].strip() == 'if (probe) {':
        i1 = n
        break
assert i1 is not None

new_comment = [
    '    // [v282] 末区探针：命中/空槽的**原有写法全部作废**，每个槽写成 (末区 ? i : -2, -2)。',
    '    // ★ [v282] 最后四分之一（第 97 炮）—— 把 v281 的 band 从 [m/2, 3m/4) 移到 [3m/4, m)。',
    '    //   三发已测（每发独立抽签，**不许相加**）：换成"区内命中率" h = 2p / band占比 后',
    '    //     v279 [0,10)  ⇒ p=0.225   ⇒ h = 0.90；',
    '    //     v281 [10,15) ⇒ p=0.11875 ⇒ h = 0.95；',
    '    //     v280 [10,20) ⇒ p=0.100   ⇒ h = 0.40  ← 唯一低的一发。',
    '    //   前两发都很高、第三发很低 ⇒ 坏区被夹到**最后四分之一 [15,20)**，本发就是去测它。',
    '    //   注意 v281 的 19/160 不在 1/40 格点上 ⇒ "整查询全对/全错"的块模型**已被否**，',
    '    //   本发不再假设整数查询数，只按 h 分档判读。',
    '    //   `-2` 既不在 [-1,n) 也不在 [-1,m) ⇒ 写 -2 的槽永不命中 ⇒ matched = Σ[golden row0 == i]、',
    '    //   band 占 E 的 1/4 ⇒ **p = h/8**。',
    '    //   预登记：0.000(h=0) ⇒ 末区整段全错，"坏区 = 最后四分之一"成立，主线转"末区为何错"；',
    '    //           ≈0.081(13/160, h≈0.65) ⇒ 与 v274 同值 ⇒ 坏区不是区段，是逐查询的数据现象；',
    '    //           0.125(h=1) ⇒ 末区也几乎全对 ⇒ 0.40 是离群抽签，块结构不存在。',
    '    //   用例 1 安全：门控 `!(bx<=1 && by<=1 && m*k==2400)` 把它关掉，走 v218 原路径（已 Pass 90+ 次）。',
]
lines[i0:i1] = new_comment

body = None
for n in range(i0, len(lines)):
    if lines[n].strip() == 'if (probe) {':
        body = n
        break
assert body is not None

repl = {
    'const bool midBand = (i * 2 >= m) && (i * 4 < m * 3);':
        'const bool lastQuarter = (i * 4 >= m * 3);   // [3m/4, m)，m=20 ⇒ i ∈ [15,20)',
    'o0[slot + c] = midBand ? i : -2;':
        'o0[slot + c] = lastQuarter ? i : -2;',
}
done = set()
for n in range(body, min(body + 40, len(lines))):
    stripped = lines[n].strip()
    for old, new in repl.items():
        if stripped.startswith(old):
            indent = lines[n][:len(lines[n]) - len(lines[n].lstrip())]
            lines[n] = indent + new
            done.add(old)
assert done == set(repl.keys()), ('未替换:', set(repl.keys()) - done)

new_text = '\n'.join(lines)
assert abs(len(lines) - orig_n) <= 2, ('行数不守恒', len(lines), orig_n)
assert 'midBand' not in new_text, '还有 midBand 残留'
assert new_text.count('lastQuarter') == 2, new_text.count('lastQuarter')
assert '\r' not in new_text

open(kpath, 'wb').write(new_text.encode('utf-8'))
print('kernel bytes =', len(new_text.encode('utf-8')))
print('kernel md5   =', hashlib.md5(new_text.encode('utf-8')).hexdigest())
for n in range(body, body + 8):
    print('%4d %s' % (n + 1, lines[n]))
