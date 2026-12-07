# -*- coding: utf-8 -*-
"""v1606 的靶向边界审计（`check_scope.py` 的基线停在 2026-11-23，对本轮工作区恒 FAIL ⇒ 用这个）。

它只回答三个问题：
  ① 我（halfw）本轮碰过的文件，是否全部落在允许区 = `ops/radius/v1606-halff16/**` ∪ `build/cb01/halfw/**`？
  ② 新包的**除 op_kernel/radius.cpp 之外**的每个文件，是否与血统包 v940-c2vec 逐字节相同（md5）？
  ③ 允许区内的新文件是否都是 LF（`\\r\\n` 计数必须为 0）且无控制字符？
用法： python -B build\\cb01\\halfw\\audit_v1606.py
"""
import hashlib
import io
import os
import sys
import time

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
PKG = 'v1606-halff16'
BASE = 'v940-c2vec'
# 本轮会话开始时间（审计"我碰过的文件"的时间下界；取整到小时，宁可多查不可漏查）
SINCE = time.mktime(time.strptime('2026-11-26 13:00:00', '%Y-%m-%d %H:%M:%S'))
ALLOW = [os.path.join('ops', 'radius', PKG), os.path.join('build', 'cb01', 'halfw')]
# 包内**允许**与血统包不同的文件：`op_kernel/radius.cpp` = 唯一变量本体；
#   `NOTES.md` = 强制要求自带（AGENTS.md 交接规则第 4 条），照抄血统包反而违规。
DIFF_OK = {'op_kernel/radius.cpp', 'NOTES.md'}
# ①「硬冻结区」：这些目录/文件对**所有** agent 都是冻结的（AGENTS.md §远端交接硬性规则）
#   `build/` 整体**不在**此列：`build/cb01/<别的 agent>/` 正在被并发写，mtime 无法归因。
HARD = ['data', 'tools', 'docs', 'refs', 'handoff/ours', 'AGENTS.md']
HARD_SKIP = [os.path.join('ops', 'radius', PKG)]


def md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest().upper()


def main():
    bad = 0
    # ---------- ① 全项目硬冻结区：本轮不许有任何改动 ----------
    print('① 硬冻结区（%s）本轮 mtime >= %s 的文件'
          % (' / '.join(HARD), time.strftime('%Y-%m-%d %H:%M', time.localtime(SINCE))))
    hits = 0
    for d in HARD:
        base = os.path.join(ROOT, d)
        if os.path.isfile(base):
            if os.path.getmtime(base) >= SINCE:
                print('    [区外] %s' % d)
                hits += 1
            continue
        for dp, dns, fns in os.walk(base):
            dns[:] = [x for x in dns if x not in ('.git', '__pycache__', '.vs')]
            for fn in fns:
                p = os.path.join(dp, fn)
                try:
                    m = os.path.getmtime(p)
                except OSError:
                    continue
                if m >= SINCE:
                    print('    [区外] %s' % os.path.relpath(p, ROOT))
                    hits += 1
    print('    ⇒ %d 个%s' % (hits, '（0 = 一个都没动）' if hits == 0 else '  <<< FAIL'))
    bad += hits

    # ---------- ①b 允许区内我自己写了哪些文件 ----------
    print('\n①b 允许区内的文件（本包的交付面）')
    for a in ALLOW:
        base = os.path.join(ROOT, a)
        cnt = 0
        for dp, dns, fns in os.walk(base):
            dns[:] = [x for x in dns if x not in ('__pycache__',)]
            for fn in sorted(fns):
                p = os.path.join(dp, fn)
                st = os.stat(p)
                if st.st_mtime >= SINCE:
                    cnt += 1
                    print('    %-52s %8d B  %s'
                          % (os.path.relpath(p, ROOT), st.st_size,
                             time.strftime('%H:%M', time.localtime(st.st_mtime))))
        print('    %s：本轮新增/改动 %d 个文件' % (a, cnt))

    # ---------- ② 新包除 kernel 外与血统包逐字节相同 ----------
    pkgd = os.path.join(ROOT, 'ops', 'radius', PKG)
    based = os.path.join(ROOT, 'ops', 'radius', BASE)
    print('\n② %s vs %s 逐文件 md5' % (PKG, BASE))
    n = 0
    for dp, dns, fns in os.walk(pkgd):
        for fn in fns:
            p = os.path.join(dp, fn)
            rel = os.path.relpath(p, pkgd)
            q = os.path.join(based, rel)
            if not os.path.isfile(q):
                print('    [新增] %-40s （血统包里没有）' % rel)
                n += 1
                continue
            a, b = md5(p), md5(q)
            same = (a == b)
            tag = 'SAME' if same else 'DIFF'
            if not same and rel.replace('\\', '/') not in DIFF_OK:
                print('    [!!] %-40s %s %s != %s' % (rel, tag, a, b))
                bad += 1
            else:
                print('    %-41s %s %s%s' % (rel, tag, a,
                                             '' if same else '   （允许：见 DIFF_OK）'))
            n += 1
    # 血统包有、新包没有的（漏拷）
    for dp, dns, fns in os.walk(based):
        for fn in fns:
            rel = os.path.relpath(os.path.join(dp, fn), based)
            if not os.path.isfile(os.path.join(pkgd, rel)):
                print('    [!!] 漏拷 %s' % rel)
                bad += 1
    print('    共 %d 个文件' % n)

    # ---------- ③ 允许区内新文件的行尾/控制字符 ----------
    print('\n③ 允许区新写入文件的行尾与编码')
    for a in ALLOW:
        for dp, dns, fns in os.walk(os.path.join(ROOT, a)):
            dns[:] = [x for x in dns if x not in ('_suite', '_prim', '__pycache__')]
            for fn in fns:
                if not fn.endswith(('.py', '.h', '.md', '.cpp')):
                    continue
                p = os.path.join(dp, fn)
                raw = open(p, 'rb').read()
                crlf = raw.count(b'\r\n')
                cr = raw.count(b'\r') - crlf
                try:
                    txt = raw.decode('utf-8')
                    ctrl = [c for c in txt if ord(c) < 0x20 and c not in '\n\t']
                except UnicodeDecodeError as e:
                    print('    [!!] %-42s 非 UTF-8: %s' % (os.path.relpath(p, ROOT), e))
                    bad += 1
                    continue
                okc = (crlf == 0 and cr == 0 and not ctrl)
                if not okc:
                    bad += 1
                print('    %-46s %7d B  CRLF=%d CR=%d ctrl=%d %s'
                      % (os.path.relpath(p, ROOT), len(raw), crlf, cr, len(ctrl), '' if okc else '<<< FAIL'))
    print('\nRESULT: %s  (%d 处问题)' % ('PASS' if bad == 0 else 'FAIL', bad))
    return 0 if bad == 0 else 1


sys.exit(main())
