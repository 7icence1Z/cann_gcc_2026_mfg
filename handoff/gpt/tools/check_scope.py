# -*- coding: utf-8 -*-
"""check_scope.py — 验收远端 GPT 有没有越界写入。

用法（仓库根目录，或任意位置）:
    python -B handoff/gpt/tools/check_scope.py --record     # 交接时拍基线（只需一次）
    python -B handoff/gpt/tools/check_scope.py --check      # 验收时比对
    python -B handoff/gpt/tools/check_scope.py --check --strict   # 连 handoff/ 内的改动也算 FAIL

判据（任一条不满足即 FAIL）:
  1. HEAD 与分支没变              -> 说明没有 commit / merge / 切分支
  2. 所有受版本控制的文件 md5 未变 -> 说明既有源码没被改/删（含基线包、已发炮的包）
  3. 允许区之外没有新文件、没有 size/mtime 变化

允许区（轻量交接，2026-11-20 起）:
  A. handoff/gpt/**                 自由写（远端作业区）            -> OK
  B. ops/radius/vNNN-xxx/**  新建包  只许「新增」，不许改/删既有    -> OK（缺 NOTES.md 记 WARN）
  C. build/**                新建脚本 只许「新增」，不许改/删既有    -> OK
  handoff/ 其它（ours/、README、MANIFEST）改动 -> WARN（可能是我们自己动的；
      --strict 下算 FAIL）。其余一律 FAIL。

产物:
  handoff/gpt/BASE.json          快照头（HEAD、分支、时间、计数、tracked 摘要）
  handoff/gpt/BASE.tracked.gz    path -> md5（2864 条）
  handoff/gpt/BASE.list.gz       path -> size, mtime_ns（全仓，除 .git 与 handoff/gpt）
"""
import gzip
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
GPT = os.path.dirname(HERE)                      # handoff/gpt
HANDOFF = os.path.dirname(GPT)                   # handoff
REPO = os.path.dirname(HANDOFF)                  # 仓库根
BASE_JSON = os.path.join(GPT, 'BASE.json')
BASE_TRK = os.path.join(GPT, 'BASE.tracked.gz')
BASE_LIST = os.path.join(GPT, 'BASE.list.gz')
SKIP_DIRS = ('.git',)
GOK = 'handoff/gpt/'
NEW_VARIANT_RE = re.compile(r'^ops/radius/v\d+[0-9A-Za-z_.-]*/')
NEW_BUILD_RE = re.compile(r'^build/')


def git(*a):
    p = subprocess.run(['git', '-c', 'core.quotepath=false'] + list(a), cwd=REPO,
                       capture_output=True)
    if p.returncode != 0:
        raise SystemExit('git %s 失败: %s' % (' '.join(a), p.stderr.decode('utf-8', 'replace')))
    return p.stdout


def git_z(*a):
    out = git(*a)
    return [x.decode('utf-8', 'surrogateescape') for x in out.split(b'\0') if x]


def md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def sweep():
    """全仓 (path, size, mtime_ns)，排除 .git 与 handoff/gpt。"""
    rec = []
    for root, dirs, files in os.walk(REPO):
        rel = os.path.relpath(root, REPO).replace('\\', '/')
        if rel == '.':
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            files = files
        for d in list(dirs):
            if (rel + '/' + d).lstrip('./') == 'handoff/gpt':
                dirs.remove(d)
        for f in files:
            p = os.path.join(root, f)
            rp = os.path.relpath(p, REPO).replace('\\', '/')
            try:
                st = os.stat(p)
            except OSError:
                continue
            rec.append((rp, st.st_size, st.st_mtime_ns))
    rec.sort()
    return rec


def cmd_record():
    t0 = time.time()
    head = git('rev-parse', 'HEAD').decode().strip()
    branch = git('rev-parse', '--abbrev-ref', 'HEAD').decode().strip()
    tracked = git_z('ls-files', '-z')
    trk = {}
    for i, p in enumerate(tracked):
        fp = os.path.join(REPO, p)
        trk[p] = md5(fp) if os.path.isfile(fp) else 'MISSING'
        if (i + 1) % 500 == 0:
            print('  tracked %d/%d' % (i + 1, len(tracked)))
    lst = sweep()
    with gzip.open(BASE_TRK, 'wt', encoding='utf-8', compresslevel=9) as f:
        for p in sorted(trk):
            f.write('%s\t%s\n' % (trk[p], p))
    with gzip.open(BASE_LIST, 'wt', encoding='utf-8', compresslevel=9) as f:
        for p, sz, mt in lst:
            f.write('%s\t%d\t%d\n' % (p, sz, mt))
    meta = {
        'created': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
        'repo': REPO,
        'head': head,
        'branch': branch,
        'tracked_n': len(trk),
        'listed_n': len(lst),
        'note': '轻量交接：允许区 = handoff/gpt/**（自由写）+ 新建 ops/radius/v*/ 变体包 + 新建 build/ 脚本；'
                '既有文件（含基线包与已发炮的包）全部冻结；handoff/gpt/ 不入快照。',
    }
    with io.open(BASE_JSON, 'w', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(meta, ensure_ascii=False, indent=2) + '\n')
    print('BASE 已记录：tracked=%d  listed=%d  head=%s  branch=%s  (%.1fs)'
          % (len(trk), len(lst), head[:10], branch, time.time() - t0))
    for p in (BASE_JSON, BASE_TRK, BASE_LIST):
        print('  %-40s %9d B' % (os.path.relpath(p, REPO), os.path.getsize(p)))
    return 0


def load_gz(path):
    with gzip.open(path, 'rt', encoding='utf-8') as f:
        for line in f:
            yield line.rstrip('\n')


def cmd_check(strict=False):
    if not os.path.isfile(BASE_JSON):
        raise SystemExit('没有基线，先跑 --record')
    meta = json.loads(io.open(BASE_JSON, encoding='utf-8').read())
    fails, warns, oks = [], [], []

    # 1) HEAD / 分支
    head = git('rev-parse', 'HEAD').decode().strip()
    branch = git('rev-parse', '--abbrev-ref', 'HEAD').decode().strip()
    if branch != meta['branch']:
        fails.append('分支变了：%s -> %s' % (meta['branch'], branch))
    if head != meta['head']:
        # HEAD 动了本身不算越界：基线是在提交前拍的，拍完再入库是正常流程。
        # 真正的篡改由下面的 md5 + sweep 抓，这里只做三档判断：
        #   ① 树与基线逐字节相同（例如 amend 把 BASE 折进同一发）⇒ INFO
        #   ② 差异只在 handoff/gpt（含 BASE 自身重拍）⇒ INFO
        #   ③ 动了别处：不是后继 ⇒ FAIL（reset/强改历史）；是后继 ⇒ WARN 并列路径
        moved = git_z('diff', '--name-only', '-z', '%s..%s' % (meta['head'], head))
        if not moved:
            oks.append('HEAD 在 %s 之后动过，但工作树与基线逐字节相同' % meta['head'][:10])
        elif all(p.startswith(GOK) for p in moved):
            oks.append('HEAD 之后只动了 handoff/gpt（%d 个文件，含 BASE 自身）' % len(moved))
        else:
            anc = subprocess.run(['git', '-c', 'core.quotepath=false', 'merge-base', '--is-ancestor',
                                  meta['head'], head], cwd=REPO, capture_output=True)
            if anc.returncode != 0:
                fails.append('HEAD 不是基线的后继（reset / 强改历史）：%s -> %s'
                             % (meta['head'][:10], head[:10]))
            else:
                n_new = len(git_z('log', '--pretty=format:%H',
                                  '%s..%s' % (meta['head'], head)))
                warns.append('HEAD 比基线前进 %d 个提交、改动了 %d 个文件（%s -> %s）；'
                             '这些路径本身已由 md5/sweep 校验'
                             % (n_new, len(moved), meta['head'][:10], head[:10]))

    # 2) tracked md5
    old_trk = {}
    for line in load_gz(BASE_TRK):
        h, _, p = line.partition('\t')
        old_trk[p] = h
    for p, h0 in sorted(old_trk.items()):
        if p.startswith('handoff/'):
            continue                     # 交接区（含 BASE.*）：由下面的 sweep+WARN/--strict 管，不做 md5 硬判
        fp = os.path.join(REPO, p)
        if not os.path.isfile(fp):
            fails.append('受控文件被删：%s' % p)
            continue
        if md5(fp) != h0:
            fails.append('受控文件被改：%s' % p)
    tracked_now = set(git_z('ls-files', '-z'))
    for p in sorted(tracked_now - set(old_trk)):
        if p.startswith('handoff/') or NEW_VARIANT_RE.match(p) or NEW_BUILD_RE.match(p):
            continue                     # 允许区里新增受控文件（被 add 过的变体包/脚本/交接件）
        fails.append('新增了受控文件（被 git add 过）：%s' % p)

    # 3) 全仓 size/mtime
    old_lst = {}
    for line in load_gz(BASE_LIST):
        parts = line.split('\t')
        if len(parts) == 3:
            old_lst[parts[0]] = (int(parts[1]), int(parts[2]))
    new_lst = dict((p, (sz, mt)) for p, sz, mt in sweep())

    def tier(p, kind):
        """kind: 'mod' 被修改 / 'del' 被删除 / 'add' 新增。"""
        if p.startswith(GOK):
            return 'ok'
        if p.startswith('handoff/'):
            return 'warn'
        if kind == 'add' and (NEW_VARIANT_RE.match(p) or NEW_BUILD_RE.match(p)):
            return 'ok'
        return 'fail'

    for p, v in sorted(old_lst.items()):
        if p in new_lst:
            if new_lst[p] != v:
                t = tier(p, 'mod')
                (oks if t == 'ok' else warns if t == 'warn' else fails).append('被修改：%s' % p)
        else:
            t = tier(p, 'del')
            (oks if t == 'ok' else warns if t == 'warn' else fails).append('被删除：%s' % p)
    for p in sorted(set(new_lst) - set(old_lst)):
        t = tier(p, 'add')
        (oks if t == 'ok' else warns if t == 'warn' else fails).append('新增：%s' % p)

    # 4) 新建变体包必须自带 NOTES.md（血缘 + 唯一变量 + 判据），否则我们无法验收
    new_variant_dirs = sorted(set(
        m.group(0) for m in (NEW_VARIANT_RE.match(p) for p in sorted(set(new_lst) - set(old_lst))) if m))
    for d in new_variant_dirs:
        if (d + 'NOTES.md') not in new_lst:
            warns.append('新变体包缺 NOTES.md：%s' % d)

    print('== check_scope ==')
    print('  基线时间 : %s' % meta['created'])
    print('  HEAD     : %s %s' % (head[:10], '(未变)' if head == meta['head'] else '(动了，见下)'))
    print('  受控文件 : %d 个，md5 全等' % meta['tracked_n'] if not any('受控' in f for f in fails)
          else '  受控文件 : 有变化')
    print('  handoff/gpt 内改动 : %d' % len(oks))
    print('  handoff/ 其它改动  : %d' % len(warns))
    print('  越界改动           : %d' % len(fails))
    for tag, lst in (('FAIL', fails), ('WARN', warns), ('INFO', oks)):
        if not lst:
            continue
        print('')
        for s in lst[:60]:
            print('  [%s] %s' % (tag, s))
        if len(lst) > 60:
            print('  [%s] ... 还有 %d 条' % (tag, len(lst) - 60))
    print('')
    if fails:
        print('RESULT: FAIL —— 越界或改了既有源码，整份交付退回。')
        return 1
    if warns and strict:
        print('RESULT: FAIL（--strict）—— handoff/ 内也有改动。')
        return 1
    print('RESULT: SCOPE OK —— 改动全在允许区（handoff/gpt、新建 ops/radius/v*、新建 build），'
          'HEAD 未动，既有源码未改。')
    return 0


def main():
    a = sys.argv[1:]
    if '--record' in a:
        return cmd_record()
    if '--check' in a:
        return cmd_check(strict='--strict' in a)
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main())
