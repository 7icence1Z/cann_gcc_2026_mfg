import io
p='build/_v2032_build.py'
t=io.open(p,encoding='utf-8',newline='').read()

fn = '''
TRIM_TARGET = 8600   # 4 个上传文件总计 <= 383 KB（391.5 KB -> 382.9 KB）


def trim_comments(txt, target):
    """只删「独占一行的 `//` 注释」，且**保留每个连续注释块的首行**（标题/函数头不丢）。

    安全依据（三条都实测过）：① 本内核里 `R"(...)"` 原始串 0 个；② 没有以 `\\\\` 续行的注释（否则
    删首行会把下一行变成代码）；③ 不碰含 `/*` `*/` 的行 ⇒ 删掉的永远是纯注释行，代码逐字节不变。
    """
    ls = txt.split('\\n')
    drop = [False] * len(ls)
    removed = 0
    prev = False
    for i, l in enumerate(ls):
        s = l.lstrip()
        isc = (s.startswith('//') and not l.rstrip().endswith('\\\\')
               and '/*' not in l and '*/' not in l)
        if isc and prev and removed < target:
            drop[i] = True
            removed += len(l.encode('utf-8')) + 1
        prev = isc
    return '\\n'.join(l for i, l in enumerate(ls) if not drop[i]), removed

'''
anchor = "\ndef main():\n"
assert t.count(anchor)==1
t = t.replace(anchor, fn + "\ndef main():\n")

old = """    txt = sub1(txt, ROW_TAIL_OLD, ROW_TAIL_NEW, 'rowtail')
    wr(kp, txt)"""
new = """    txt = sub1(txt, ROW_TAIL_OLD, ROW_TAIL_NEW, 'rowtail')
    txt, cut = trim_comments(txt, TRIM_TARGET)
    print('  注释瘦身：删掉 %d B 的旧叙事注释行（保留每个注释块首行；代码零改动）' % cut)
    wr(kp, txt)"""
assert t.count(old)==1
t = t.replace(old,new)
io.open(p,'w',encoding='utf-8',newline='\n').write(t)
print('patched builder with trim')
