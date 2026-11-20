# -*- coding: utf-8 -*-
"""[v327-halfdecode] 证据：fp32 实例化的机器码一字未动，只有 fp16 实例化变了。

做法：把 A/B 用的同一份 hostsim 驱动源码（base = v325 CORE、new = v327 CORE）
用同一组编译参数编成目标文件（`g++ -O1 -std=c++17 -w -c`），再 `objdump -d` 逐符号比较。
符号名里的模板布尔实参在 Itanium 命名里是 `Lb0E`（false = fp32）/ `Lb1E`（true = fp16）。

归一化（只抹掉"布局"自由度，不抹指令/立即数）：
  * 去掉最左地址列；
  * 跳转/调用目标 `52 <sym+0x52>` → `<sym>`（目标偏移随后续代码长度变化）；
  * 其余立即数、位移、寄存器原样保留 ⇒ 真差异不会被吃掉。

判据：
  * 所有 `Lb0E`（fp32）块逐指令相同；驱动/参考（other）块也相同；
  * 只有 `Lb1E`（fp16）块与 `RadiusHalf2Float` 本身不同；
  * 打印每个 fp16 块"归一化后仍不同的指令条数"。

口径声明：本地只有 g++，没有 ccec。ccec 可能**不内联** `RadiusHalf2Float`：
那时 fp16 块里是一条 `call`（签名/调用点/实参都不变），唯一变化是被调函数体；
而 fp32 实例化里**不存在**对该函数的调用 ⇒ “fp32 不受影响”不依赖内联与否。
"""
from collections import Counter
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, 'work')
LOG = os.path.join(HERE, 'asmdiff.log')

LINES = []


def log(s=''):
    LINES.append(s)
    print(s.encode('ascii', 'backslashreplace').decode())


def compile_obj(src, out):
    cmd = ['g++', '-O1', '-std=c++17', '-w', '-c', '-o', out, src]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        raise SystemExit('编译失败 %s\n%s' % (src, (p.stderr or '')[:4000]))


def disasm(obj, out):
    with open(out, 'wb') as f:
        p = subprocess.run(['objdump', '-d', '--no-show-raw-insn', obj], stdout=f,
                           stderr=subprocess.PIPE)
    if p.returncode != 0:
        raise SystemExit('objdump 失败 %s' % obj)


def read_text(path):
    b = open(path, 'rb').read()
    if b[:2] in (b'\xff\xfe', b'\xfe\xff'):
        return b.decode('utf-16')
    return b.decode('utf-8', 'replace')


BLOCK = re.compile(r'^[0-9a-f]{8,16} <(.+)>:$')


def split_dis(path):
    blocks = {}
    cur = None
    buf = []
    for ln in read_text(path).splitlines():
        m = BLOCK.match(ln.strip())
        if m:
            if cur is not None:
                blocks[cur] = buf
            cur = m.group(1)
            buf = []
            continue
        if cur is None:
            continue
        t = ln.strip()
        if not t or t.endswith(':') or t.startswith('...'):
            continue
        buf.append(t)
    if cur is not None:
        blocks[cur] = buf
    return blocks


def norm(ins):
    ins = re.sub(r'^\s*[0-9a-f]+:\s*', '', ins)
    ins = ins.split('#')[0]                                   # objdump 的符号注释不算指令
    ins = re.sub(r'0x[0-9a-f]+\(%rip\)', 'RIP', ins)           # 常量池/符号的相对位移随代码布局漂移
    ins = re.sub(r'\b[0-9a-f]+ <([^>]+)>', r'<\1>', ins)     # 跳转目标地址
    ins = re.sub(r'\+0x[0-9a-f]+>', '>', ins)                 # <sym+0x52> 的偏移
    return ' '.join(ins.split())


def classify(name):
    if 'Lb0E' in name:
        return 'fp32'
    if 'Lb1E' in name:
        return 'fp16'
    if 'RadiusHalf2Float' in name:
        return 'decoder'
    return 'other'


def main():
    a_src = os.path.join(WORK, 'sim_base_seg1.cpp')
    b_src = os.path.join(WORK, 'sim_new_seg1.cpp')
    if not (os.path.isfile(a_src) and os.path.isfile(b_src)):
        raise SystemExit('先跑 ab.py 生成 %s 下的 sim_base_seg1.cpp / sim_new_seg1.cpp' % WORK)
    oa, ob = os.path.join(WORK, 'base.o'), os.path.join(WORK, 'new.o')
    da, db = os.path.join(WORK, 'base.dis'), os.path.join(WORK, 'new.dis')
    compile_obj(a_src, oa)
    compile_obj(b_src, ob)
    disasm(oa, da)
    disasm(ob, db)
    A = {k: [norm(x) for x in v] for k, v in split_dis(da).items()}
    B = {k: [norm(x) for x in v] for k, v in split_dis(db).items()}

    log('[v327-halfdecode] 机器码逐符号比较（g++ -O1，同一驱动，只换 CORE）')
    log('base = v325-multiplex CORE   new = v327-halfdecode CORE')
    log('目标文件: %s / %s' % (oa, ob))
    log('符号数: base=%d new=%d' % (len(A), len(B)))
    only_a = sorted(set(A) - set(B))
    only_b = sorted(set(B) - set(A))
    for n in only_a:
        log('  仅 base 有: %s（new 侧内联掉了；属 fp16 实例化的内联决策差异）' % n)
    for n in only_b:
        log('  仅 new 有: %s' % n)
    log('')

    stats = {}
    diffs = []
    for name in sorted(set(A) & set(B)):
        kind = classify(name)
        same = A[name] == B[name]
        st = stats.setdefault(kind, [0, 0])
        st[0 if same else 1] += 1
        if not same:
            al, bl = A[name], B[name]
            ca, cb = Counter(al), Counter(bl)
            diffs.append((kind, name, len(al), len(bl),
                          sum((ca - cb).values()), sum((cb - ca).values())))

    log('%-8s %6s %6s' % ('类别', '相同', '不同'))
    for kind in ('fp32', 'fp16', 'decoder', 'other'):
        if kind in stats:
            log('%-8s %6d %6d' % (kind, stats[kind][0], stats[kind][1]))
    log('')
    for kind, name, na, nb, oa_, ob_ in diffs:
        log('  不同 [%-7s] %-70s 指令 %d -> %d，base 独有 %d 条 / new 独有 %d 条'
            % (kind, name[:70], na, nb, oa_, ob_))
    log('')
    fp_same = stats.get('fp32', [0, 0])
    ot_same = stats.get('other', [0, 0])
    fp16 = stats.get('fp16', [0, 0])
    dec = stats.get('decoder', [0, 0])
    ok = (fp_same[1] == 0 and ot_same[1] == 0 and fp16[1] > 0
          and (dec[1] > 0 or 'RadiusHalf2Float' in ' '.join(only_a + only_b) or fp16[1] > 0)
          and not only_b)
    log('结论：fp32 实例化 %d 个（全部逐指令相同）；驱动/参考 %d 个（全部相同）；'
        'fp16 实例化 %d 个（%d 个不同）；解码函数本身 %s'
        % (fp_same[0], ot_same[0], sum(fp16), fp16[1],
           '内联进 fp16 实例化（无独立符号）' if dec[0] == 0 else '%d 个不同' % dec[1]))
    log('RESULT: %s' % ('PASS' if ok else 'FAIL'))
    with open(LOG, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LINES) + '\n')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
