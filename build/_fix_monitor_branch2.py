# -*- coding: utf-8 -*-
"""_monitor_dot.py 第二轮改造：
  ① 默认监测 dot/radius-algorithms-20261122（对端新建的分支），支持 --branch 覆盖；
  ② 每个分支一份状态文件（dot_seen_<slug>.txt），换分支不再误用别的分支的台账游标；
  ③ 首次接管某分支时列它最近 25 条（而不是拿旧分支的 sha 当 seen 去 log 一个不存在的区间）；
  ④ 每轮 ls-remote 扫**所有** refs/heads/dot/*，出现别的 dot 分支就大声报一行
     （用户说过他会让对方别再新建；真新建了这里也能立刻看见，不用改代码）。
"""
import io
import os

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
p = os.path.join(REPO, "build", "_monitor_dot.py")
s = io.open(p, encoding="utf-8").read()

# ---- ① --branch 参数 ----
old = '    ap.add_argument("--files", action="store_true")'
new = ('    ap.add_argument("--files", action="store_true")\n'
       '    ap.add_argument("--branch", default="", help="监测哪个分支，如 dot/xxx（默认见 BRANCH_DEFAULT）")')
assert s.count(old) == 1, "argparse anchor"
s = s.replace(old, new)

# ---- ② 分支相关的运行期状态 + 扫描所有 dot 分支 ----
old = '    os.makedirs(os.path.dirname(STATE), exist_ok=True)\n'
new = '''    global BRANCH, STATE
    if args.branch:
        BRANCH = args.branch if args.branch.startswith("origin/") else "origin/" + args.branch
    _slug = BRANCH.split("/", 1)[1].replace("/", "_")
    os.makedirs(STATE_DIR, exist_ok=True)
    STATE = os.path.join(STATE_DIR, "dot_seen_%s.txt" % _slug)
    FIRST = not os.path.exists(STATE)
'''
assert s.count(old) == 1, "state anchor"
s = s.replace(old, new)

# ---- ③ 找新 dot 分支 ----
old = '''    print("  远端 = 本地 = %s（ls-remote 已核对）" % remote_sha[:8])
'''
new = '''    print("  远端 = 本地 = %s（ls-remote 已核对）" % remote_sha[:8])

    # [01:4x 用户令] 对端又新建了分支 ⇒ 这里每轮扫一遍所有 refs/heads/dot/*，
    #   出现非当前监测对象就报警，别等用户来告诉我。
    _mine = BRANCH.split("/", 1)[1]
    others = []
    for line in git("ls-remote", "--heads", "origin", "refs/heads/dot/*").strip().split("\\n"):
        _parts = line.split("\\t")
        if len(_parts) == 2 and _parts[1].strip().startswith("refs/heads/dot/"):
            _name = _parts[1].strip()[len("refs/heads/"):]
            if _name != _mine:
                others.append((_name, _parts[0].strip()))
    if others:
        print("  !! 还有别的 dot 分支（我没在监测）：")
        for _n, _h in others:
            print("     - %s = %s" % (_n, _h[:8]))
'''
assert s.count(old) == 1, "detect anchor"
s = s.replace(old, new)

# ---- ④ seen 的取法：首次接管不吃别人的台账游标 ----
old = '''    seen = BASELINE
    feed_last = ""'''
new = '''    seen = "" if FIRST else BASELINE
    feed_last = ""'''
assert s.count(old) == 1, "seen anchor"
s = s.replace(old, new)

old = '''    if feed_last:
        seen = feed_last'''
new = '''    if feed_last and not FIRST:
        seen = feed_last'''
assert s.count(old) == 1, "feed_last anchor"
s = s.replace(old, new)

old = '''    if os.path.exists(STATE) and not args.backfill:'''
new = '''    if os.path.exists(STATE) and not args.backfill and not FIRST:'''
assert s.count(old) == 1, "state-read anchor"
s = s.replace(old, new)

# ---- ⑤ 列表：首次接管列最近 25 条 ----
old = '''    print("[2/3] %s: %s ... %s" % (BRANCH, seen[:8], head[:8]))
    if head.startswith(seen):
        print("  没有新提交（远端与我们上次看的一致）")
        rng = ""
        commits = []
    else:
        rng = "%s..%s" % (seen, BRANCH)'''
new = '''    print("[2/3] %s: %s ... %s" % (BRANCH, (seen[:8] or "(首次接管)"), head[:8]))
    if seen and head.startswith(seen):
        print("  没有新提交（远端与我们上次看的一致）")
        rng = ""
        commits = []
    elif not seen:
        # 首次接管这个分支：没有可信游标，就列它最近 25 条（对我们自己是噪声，过滤掉）
        logargs = ["log", "--date=iso-local", "--pretty=format:%h\\t%ad\\t%s", "-25"]
        if git("rev-parse", OURS).strip():
            logargs += ["--not", OURS]
        logargs += [BRANCH]
        log = git(*logargs).strip()
        commits = [l for l in log.split("\\n") if l.strip()]
        print("  [首次接管此分支] 最近 %d 条：" % len(commits))
        for line in commits:
            print("   - " + line)
        rng = "%s..%s" % (commits[-1].split("\\t")[0], BRANCH) if commits else ""
    else:
        rng = "%s..%s" % (seen, BRANCH)'''
assert s.count(old) == 1, "list anchor"
s = s.replace(old, new)

io.open(p, "w", encoding="utf-8", newline="").write(s)
print("monitor repointed to", "dot/radius-algorithms-20261122")
