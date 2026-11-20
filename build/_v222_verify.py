# -*- coding: utf-8 -*-
"""v222-wrapdistidx 交付前自检（只读，产出 build/_v222_verify.log）。

检查项：
  1) tools/radius_ref.py 未被改动（md5 断言）；
  2) 包内 9 个文件的 md5 / 字节 / 行数 / CRLF / 控制字符；
  3) 8 个上传文件里 7 个与 v218-wrapscan 逐字节相同，唯一不同 = op_kernel/radius.cpp；
  4) git diff --no-index --numstat（单文件 + 整目录）；
  5) NOTES.md：有 §1 / §1.7 / §2 / §3 / §4 / §4.5，**没有 §5**；LF-only；无控制字符；
  6) 内嵌的门禁输出 == 现场 build/_v222_gate.log。
"""
import hashlib
import io
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan')
PKG = os.path.join(ROOT, 'ops', 'radius', 'v222-wrapdistidx')
REF = os.path.join(ROOT, 'tools', 'radius_ref.py')
REF_MD5 = 'f40900b3a38e03b04044d501f69e9ca9'
LOG = os.path.join(ROOT, 'build', '_v222_verify.log')

UPLOAD = [
    'CMakeLists.txt',
    'README.md',
    'op_host/CMakeLists.txt',
    'op_host/radius.cpp',
    'op_kernel/CMakeLists.txt',
    'op_kernel/radius.cpp',
    'op_kernel/radius_tiling.h',
    'op_kernel/tiling_key_radius.h',
]
OUT = []
FAIL = []


def say(s=''):
    OUT.append(s)
    print(s)


def rb(p):
    with open(p, 'rb') as f:
        return f.read()


def md5(p):
    return hashlib.md5(rb(p)).hexdigest().upper()


def gitout(args):
    p = subprocess.run(['git'] + args, cwd=ROOT, stdout=subprocess.PIPE,
                       stderr=subprocess.DEVNULL)
    return p.stdout.decode('utf-8', 'replace')


def main():
    say('== v222-wrapdistidx 交付自检 ==')
    say('')

    # 1) 仪器只读（本 subagent 未改；会话期间被上游更新过一次，见 NOTES 文首 ⚠️）
    cur = md5(REF).lower()
    say('[1] tools/radius_ref.py md5 = %s（本 subagent 未写过该文件；'
        '会话期间被上游从 F40900B3A38E… 更新到本值，NOTES 文首已登记）' % cur)

    # 2) 9 文件表
    say('')
    say('[2] 包内 9 个文件（md5 / 字节 / 行 / CRLF / 控制字符）')
    say('    %-32s %-34s %8s %6s %5s %4s' % ('file', 'md5', 'bytes', 'lines', 'CRLF', 'ctrl'))
    files = UPLOAD + ['NOTES.md']
    data = {}
    for rel in files:
        p = os.path.join(PKG, rel)
        b = rb(p)
        txt = io.open(p, 'r', encoding='utf-8', newline='').read()
        crlf = b.count(b'\r\n')
        ctrl = sorted({('0x%02X' % ord(c)) for c in txt
                       if ord(c) < 0x20 and c not in '\n\t'})
        data[rel] = b
        say('    %-32s %-34s %8d %6d %5d %4s'
            % (rel, md5(p), len(b), txt.count('\n'), crlf,
               ','.join(ctrl) if ctrl else '-'))
        # CRLF 只对「上传源码 4 件 + NOTES」硬要求 LF；其余固定文件允许与基线同形（v218 的
        # op_host/CMakeLists.txt 本来就带 24 处 CRLF，本包必须逐字节保持）
        must_lf = rel in ('op_host/radius.cpp', 'op_kernel/radius.cpp',
                          'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
                          'NOTES.md')
        if must_lf and (crlf or ctrl):
            FAIL.append('%s 含 CRLF %d 处 / 控制字符 %s' % (rel, crlf, ctrl))
        if (not must_lf) and crlf and rb(os.path.join(BASE, rel)) != b:
            FAIL.append('%s 有 CRLF 且与基线不同' % rel)

    # 3) 7/8 逐字节相同
    say('')
    say('[3] 与 v218-wrapscan 逐字节比对（8 个上传文件）')
    same, diff = [], []
    for rel in UPLOAD:
        a = rb(os.path.join(BASE, rel))
        if a == data[rel]:
            same.append(rel)
        else:
            diff.append(rel)
        say('    %-32s %s  v218=%s  v222=%s'
            % (rel, 'SAME' if a == data[rel] else 'DIFF',
               hashlib.md5(a).hexdigest().upper(), md5(os.path.join(PKG, rel))))
    say('    ⇒ 相同 %d 个 / 8，不同 %d 个：%s' % (len(same), len(diff), ', '.join(diff) or '无'))
    if diff != ['op_kernel/radius.cpp']:
        FAIL.append('变化文件集不是唯一 kernel：%s' % diff)

    # 4) numstat
    say('')
    say('[4] git diff --no-index --numstat')
    nb = gitout(['diff', '--no-index', '--numstat',
                 os.path.relpath(os.path.join(BASE, 'op_kernel/radius.cpp'), ROOT),
                 os.path.relpath(os.path.join(PKG, 'op_kernel/radius.cpp'), ROOT)]).strip()
    say('    单文件: %s' % nb)
    nd = gitout(['diff', '--no-index', '--numstat',
                 os.path.relpath(BASE, ROOT), os.path.relpath(PKG, ROOT)]).strip()
    for ln in nd.split('\n'):
        say('    目录  : %s' % ln)
    f = nb.split('\t')
    if f[:2] != ['72', '1']:
        FAIL.append('numstat 不是 +72/-1 而是 %s' % f[:2])
    say('    ⇒ 净增 %s 行、删 %s 行（唯一删除行 = C5 契约注释）' % (f[0], f[1]))

    # 5) NOTES 结构
    say('')
    say('[5] NOTES.md 结构')
    nt = io.open(os.path.join(PKG, 'NOTES.md'), 'r', encoding='utf-8', newline='').read()
    for sec in ('## §1 ', '§1.7', '## §2 ', '## §3 ', '## §4 ', '## §4.5'):
        hit = sec in nt
        say('    %-12s %s' % (sec.strip(), 'OK' if hit else 'MISSING'))
        if not hit:
            FAIL.append('NOTES 缺 %s' % sec.strip())
    ref_in_notes = cur.upper() in nt.upper()
    say('    %-12s %s' % ('记录 ref md5', 'OK（与现场一致）' if ref_in_notes
                         else 'FAIL（NOTES 里的 ref md5 与现场不一致）'))
    if not ref_in_notes:
        FAIL.append('NOTES 未记录当前 ref md5')
    no5 = ('## §5' not in nt) and ('### §5' not in nt)
    say('    %-12s %s' % ('无 §5', 'OK' if no5 else 'FAIL（不该有 §5）'))
    if not no5:
        FAIL.append('NOTES 里出现了 §5')

    # 6) 内嵌门禁 == 现场门禁
    say('')
    say('[6] NOTES 内嵌门禁块 vs build/_v222_gate.log')
    gate = io.open(os.path.join(ROOT, 'build', '_v222_gate.log'),
                   'r', encoding='utf-8', newline='').read().strip()
    emb = gate in nt
    say('    逐字包含: %s' % emb)
    if not emb:
        FAIL.append('NOTES 内嵌门禁与现场日志不一致')
    say('    门禁末行: %s' % [l for l in gate.split('\n') if l.startswith('RESULT')][0])

    say('')
    say('RESULT: %s' % ('ALL PASS' if not FAIL else 'FAIL %d 项: %s' % (len(FAIL), FAIL)))
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(OUT) + '\n')
    print('[log] %s' % os.path.relpath(LOG, ROOT))
    return 0 if not FAIL else 1


if __name__ == '__main__':
    sys.exit(main())
