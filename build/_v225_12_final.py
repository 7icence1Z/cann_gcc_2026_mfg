# -*- coding: utf-8 -*-
"""v225-wraplt 第 12 步：终检（把"我说的"与"磁盘上的"逐项对账）。

检查项：
  A. kernel 的 md5 / 字节数 / 行数 与 NOTES 声明一致；底座未动
  B. 8 文件与底座的逐字节关系 = 7 IDENTICAL + 1 DIFF（唯一变量）
  C. 包内所有文件纯 LF、无控制字符（NOTES.md / kernel 等等）
  D. NOTES.md 的章节结构 = §1/§1.7/§2/§3/§4/§4.5，**没有 §5**
  E. NOTES §4 里引用的门禁 7 行 == build/_v225_03_gate.log 的实际内容
  F. 只读件未被本包改动：tools/radius_ref.py 的实测 md5 与 relock 日志一致
  G. 私有 A/B exe 目录存在，共享 build/radius_io.exe 未被 A/B 触碰（只报 md5，不判定归属）
  H. 本包目录内**没有**多出来的文件（只有 8 个上传文件 + NOTES.md）
"""
import hashlib
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v225-wraplt')
BASE = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan')
UP = ['CMakeLists.txt', 'README.md', 'op_host/CMakeLists.txt', 'op_host/radius.cpp',
      'op_kernel/CMakeLists.txt', 'op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
      'op_kernel/tiling_key_radius.h']
OUT = []
FAIL = []


def say(s=''):
    print(s)
    OUT.append(s)


def md5(b):
    return hashlib.md5(b).hexdigest().upper()


def check(cond, label, detail=''):
    say('  %-4s %-56s %s' % ('OK' if cond else 'FAIL', label, detail))
    if not cond:
        FAIL.append(label)


def main():
    say('== v225-wraplt / 12 终检 ==')

    # ---------- A
    say('')
    say('[A] kernel 与基线常量')
    k225 = open(os.path.join(PKG, 'op_kernel', 'radius.cpp'), 'rb').read()
    k218 = open(os.path.join(BASE, 'op_kernel', 'radius.cpp'), 'rb').read()
    check(md5(k225) == '3E16C9FFAB891F942B1129391828A068', 'v225 kernel md5',
          md5(k225))
    check(len(k225) == 15096, 'v225 kernel bytes', str(len(k225)))
    check(k225.count(b'\n') == 335, 'v225 kernel lines', str(k225.count(b'\n')))
    check(md5(k218) == 'B2B1D4F8AA337BFDFD45E0F6627F824A', 'v218 kernel md5 (底座未动)',
          md5(k218))
    check(len(k218) == 15040, 'v218 kernel bytes', str(len(k218)))
    check(len(k225) - len(k218) == 56, '字节差 == 56（惟 6 行文本）',
          '%+d' % (len(k225) - len(k218)))

    # ---------- 判据计数
    say('')
    say('[A2] kernel 内的判据计数（在磁盘文件上重新数一遍）')
    txt = k225.decode('utf-8')
    n_le = txt.count('<= r2')
    n_lt = txt.count('< r2')
    n_gate = txt.count('r2 > 0.0f')
    check(n_le == 0, '剩余 `<= r2` == 0', str(n_le))
    check(n_lt == 5, '`< r2` == 5', str(n_lt))
    check(n_gate == 1, '`r2 > 0.0f` 门控仍在 == 1', str(n_gate))
    for tok in ('eps', 'nextafter', '1e-'):
        check(tok not in txt, '无近似件 `%s`' % tok)
    for ln in (141, 149, 157, 165, 176):
        line = txt.split('\n')[ln - 1]
        check('< r2' in line, 'L%d 是 `< r2`' % ln, line.strip())

    # ---------- B
    say('')
    say('[B] 8 文件与底座的关系')
    same = 0
    for f in UP:
        a = open(os.path.join(BASE, f), 'rb').read()
        b = open(os.path.join(PKG, f), 'rb').read()
        if a == b:
            same += 1
        elif f != 'op_kernel/radius.cpp':
            check(False, '%s 不该变' % f)
    check(same == 7, '7/8 逐字节相同', '%d/8' % same)
    check(open(os.path.join(PKG, 'op_kernel', 'radius.cpp'), 'rb').read() != k218,
          'op_kernel/radius.cpp 是唯一变量')

    # ---------- C
    say('')
    say('[C] 换行卫生：**我生成的文件**必须纯 LF；逐字节复制的文件按"与原包同字节"要求处理')
    bad = []
    # C1 我生成的文件：NOTES.md + 4 个上传件（A6 只查这 4 个）
    generated = ['NOTES.md', 'op_host/radius.cpp', 'op_kernel/radius.cpp',
                 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
    for f in generated:
        d = open(os.path.join(PKG, f), 'rb').read()
        if b'\r' in d:
            bad.append('%s 含 CR(%d)' % (f, d.count(b'\r')))
            continue
        ctrl = [c for c in d.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
        if ctrl:
            bad.append('%s 含控制字符 %r' % (f, ctrl[:5]))
    check(not bad, '生成件（NOTES + 4 上传件）纯 LF 且无控制字符',
          '; '.join(bad) if bad else '%d 个文件干净' % len(generated))
    # C2 我自己写的 build/_v225_* 脚本与日志
    bad2 = []
    for f in sorted(os.listdir(os.path.join(ROOT, 'build'))):
        if not f.startswith('_v225_') or f == '_v225_io':
            continue
        p = os.path.join(ROOT, 'build', f)
        if not os.path.isfile(p):
            continue
        d = open(p, 'rb').read()
        if b'\r' in d:
            bad2.append('%s 含 CR(%d)' % (f, d.count(b'\r')))
            continue
        try:
            ctrl = [c for c in d.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
        except UnicodeDecodeError:
            bad2.append('%s 不是 UTF-8' % f)
            continue
        if ctrl:
            bad2.append('%s 含控制字符 %r' % (f, ctrl[:5]))
    check(not bad2, '我写的 build/_v225_* 脚本与日志纯 LF 且无控制字符',
          '; '.join(bad2) if bad2 else '干净')
    # C3 逐字节复制件：CR 只允许出现在"底座也有同样 CR"的文件里
    say('')
    say('[C2] 逐字节复制件里的 CR（只允许"与底座完全相同"那一份）')
    for f in UP:
        a = open(os.path.join(BASE, f), 'rb').read()
        b = open(os.path.join(PKG, f), 'rb').read()
        cr = b.count(b'\r')
        if cr:
            check(a == b and a.count(b'\r') == cr,
                  '%s 有 %d 个 CR 但**与底座逐字节相同**' % (f, cr),
                  '任务书要求 8 文件逐字节复制；pack_gate A6 只查 4 个上传件')

    # ---------- D
    say('')
    say('[D] NOTES.md 章节结构')
    notes = io.open(os.path.join(PKG, 'NOTES.md'), encoding='utf-8').read()
    heads = [l for l in notes.splitlines() if l.startswith('## ')]
    want = ['## §1 ', '## §1.7 ', '## §2 ', '## §3 ', '## §4 ', '## §4.5 ']
    check(len(heads) == len(want), '一级章节数 == 6', str(len(heads)))
    for w, h in zip(want, heads):
        check(h.startswith(w), '章节 %s' % w.strip(), h.strip()[:40])
    check('## §5' not in notes and '## 5' not in notes, '**没有 §5**')
    for sec in ('① 一共改了几处', '② 在什么输入上', '③ `r = 0`', '④ 为什么这一格'):
        check(sec in notes, '§1.7 含 %s' % sec[:14])

    # ---------- E
    say('')
    say('[E] NOTES §4 引用的门禁输出 == 实际日志')
    gate = io.open(os.path.join(ROOT, 'build', '_v225_03_gate.log'),
                   encoding='utf-8').read().rstrip('\n').splitlines()
    check(len(gate) == 7, '门禁日志 7 行', str(len(gate)))
    hits = [l for l in gate if l not in notes]
    check(not hits, '7 行逐字出现在 NOTES §4', '缺: %s' % hits if hits else '逐字一致')
    check(any(l.startswith('RESULT: PASS') for l in gate), '日志含 `RESULT: PASS`',
          [l for l in gate if l.startswith('RESULT')][0])
    check('RESULT: PASS 可以提交' in notes, 'NOTES 抄了 `RESULT: PASS 可以提交`')

    # ---------- F / G
    say('')
    say('[F] 只读件状态（本包未改 tools/）')
    ref = open(os.path.join(ROOT, 'tools', 'radius_ref.py'), 'rb').read()
    relock = io.open(os.path.join(ROOT, 'build', '_v225_11_relock.log'),
                     encoding='utf-8').read()
    check(md5(ref) in relock, '当前 radius_ref.py md5 出现在锁内日志里', md5(ref))
    check('tools/radius_ref.py' not in notes or '只读' in notes, 'NOTES 声明 ref 只读')
    say('')
    say('[G] 私有 A/B 目录与共享 exe')
    for tag in ('v218', 'v225'):
        p = os.path.join(ROOT, 'build', '_v225_io', tag, 'build', 'radius_io.exe')
        check(os.path.exists(p), '私有 exe 存在: %s' % tag, os.path.relpath(p, ROOT))
    exe = os.path.join(ROOT, 'build', 'radius_io.exe')
    say('  info 共享 build/radius_io.exe md5 = %s（由 pre_submit/cell_diff 掌管，A/B 不碰）'
        % (md5(open(exe, 'rb').read()) if os.path.exists(exe) else '不存在'))

    # ---------- H
    say('')
    say('[H] 包内文件清单（应只有 8 上传件 + NOTES.md）')
    found = []
    for dirpath, _d, files in os.walk(PKG):
        for f in files:
            found.append(os.path.relpath(os.path.join(dirpath, f), PKG).replace('\\', '/'))
    found.sort()
    check(sorted(found) == sorted(UP + ['NOTES.md']), '文件集合正确',
          '%d 个: %s' % (len(found), ', '.join(found)))

    say('')
    say('RESULT: %s' % ('ALL PASS' if not FAIL else 'FAIL %d 项: %s' % (len(FAIL), FAIL)))
    with io.open(os.path.join(ROOT, 'build', '_v225_12_final.log'), 'w',
                 encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(OUT) + '\n')
    d = open(os.path.join(ROOT, 'build', '_v225_12_final.log'), 'rb').read()
    assert b'\r\n' not in d
    print('\n[log] build/_v225_12_final.log')
    return 0 if not FAIL else 1


if __name__ == '__main__':
    sys.exit(main())
