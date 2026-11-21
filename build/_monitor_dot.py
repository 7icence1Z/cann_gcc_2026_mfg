#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""监测远端分支动态（本仓唯一的"对端"通道）。

它做三件事，全部只读：
  1. `git fetch origin`；
  2. 列出 `origin/dot/radius-device-batch-20261120` 上**上次之后**的新 commit（状态存 build/monitor/dot_seen.txt）；
  3. 把这些新 commit 的改动清单、以及 `handoff/gpt/**` 里新增/改动的 README 摘要追加到 build/monitor/DOT_FEED.tsv。

用法：
  python -X utf8 -B build/_monitor_dot.py            # 只看增量
  python -X utf8 -B build/_monitor_dot.py --backfill # 从 1a3e30e5 起重列一遍
  python -X utf8 -B build/_monitor_dot.py --files    # 顺带打印每个新 commit 的文件清单
"""
from __future__ import annotations

import argparse
import io
import os
import subprocess
import sys
from datetime import datetime, timezone, timedelta

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BRANCH = "origin/dot/radius-device-batch-20261120"
OURS = "origin/overnight/radius-overnight-1121"
STATE = os.path.join(REPO, "build", "monitor", "dot_seen.txt")
FEED = os.path.join(REPO, "build", "monitor", "DOT_FEED.tsv")
BASELINE = "1a3e30e5"          # 我第一次看这个分支时它停在这里
CST = timezone(timedelta(hours=8))


def run(*cmd: str) -> str:
    p = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return (p.stdout or "") + (("\n" + p.stderr) if p.returncode != 0 else "")


def git(*args: str) -> str:
    return run("git", "--no-pager", *args)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backfill", action="store_true")
    ap.add_argument("--files", action="store_true")
    args = ap.parse_args()

    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    print("[1/3] git fetch origin ...")
    print(git("fetch", "origin", "--prune").strip() or "  (无输出)")

    # [2026-11-22 01:1x 修] **探针失效的真因**：fetch 失败/落后时 `rev-parse`
    #   仍会返回**本地缓存**的旧 sha，脚本就报"没有新提交" ⇒ 看起来一切正常。
    #   现在拿 `ls-remote`（每次真问一次远端）当唯一裁判：对不上就直接退非 0，
    #   绝不把"探针坏了"伪装成"远端没动"。
    remote_sha = ""
    for line in git("ls-remote", "origin", "refs/heads/" + BRANCH.split("/", 1)[1]).strip().split("\n"):
        parts = line.split("\t")
        if len(parts) == 2 and parts[1].strip().endswith(BRANCH.split("/", 1)[1]):
            remote_sha = parts[0].strip()
    local_sha = git("rev-parse", BRANCH).strip()
    if not remote_sha:
        print("!! PROBE FAILED: ls-remote 没取到远端分支 sha（网络/凭据？）")
        return 3
    if remote_sha != local_sha:
        print("!! PROBE STALE: 远端 %s ≠ 本地 %s ⇒ fetch 没落地，读数不可信" % (remote_sha[:8], (local_sha or "?")[:8]))
        return 3
    print("  远端 = 本地 = %s（ls-remote 已核对）" % remote_sha[:8])

    # [2026-11-22 01:1x 修] **漏记的真因**：`dot_seen.txt` 被单独推进到 e7ecfc4a，
    #   而 DOT_FEED 最后一行停在 14b68431 ⇒ 中间 31 个提交被静默吞掉。
    #   台账（DOT_FEED 最后一行的 sha）才是"我们真的看过并记下"的唯一凭据；
    #   状态文件只允许**落后或相等**，超前一律回卷到台账，并把漏掉的那段重列出来。
    seen = BASELINE
    feed_last = ""
    if os.path.exists(FEED):
        for line in io.open(FEED, encoding="utf-8"):
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 2 and parts[1].strip():
                feed_last = parts[1].strip()
    if feed_last:
        seen = feed_last
    if os.path.exists(STATE) and not args.backfill:
        st = io.open(STATE, encoding="utf-8").read().strip()
        if st and feed_last and not feed_last.startswith(st[:8]) and not st.startswith(feed_last[:8]):
            print("!! 状态文件领先/偏离台账：state=%s feed=%s ⇒ 以台账为准回卷" % (st[:8], feed_last[:8]))
        elif st and not feed_last:
            seen = st

    head = git("rev-parse", BRANCH).strip()
    if not head:
        print("!! 取不到 %s（fetch 失败？）" % BRANCH)
        return 2

    print("[2/3] %s: %s ... %s" % (BRANCH, seen[:8], head[:8]))
    if head.startswith(seen):
        print("  没有新提交（远端与我们上次看的一致）")
        rng = ""
        commits = []
    else:
        rng = "%s..%s" % (seen, BRANCH)
        # [2026-11-22 01:2x 修] merge 之后 dot 上会同时出现**我们自己的**提交，把它们当"对端动态"
        #   报出来是噪声（一次报了 72 个，其中 71 个是我们自己的）⇒ 用 `--not OURS` 只留我们线路里没有的。
        #   注意：`--not` 必须作为**独立参数**传，拼进同一个字符串会让 git 把整段当成一个 revision。
        logargs = ["log", "--reverse", "--date=iso-local", "--pretty=format:%h\t%ad\t%s"]
        if git("rev-parse", OURS).strip():
            logargs += ["--not", OURS]          # --not 必须排在位置参数之前
        logargs += [rng]
        log = git(*logargs).strip()
        commits = [l for l in log.split("\n") if l.strip()]
        print("  新提交 %d 个：" % len(commits))
        for line in commits:
            print("   - " + line)

    ours = git("rev-parse", OURS).strip()
    div = git("rev-list", "--left-right", "--count", "%s...%s" % (OURS, BRANCH)).strip() if ours else "?"
    print("[3/3] 我们 vs 远端提交数 (ours<->dot): %s" % (div or "?"))

    rows = []
    if commits:
        for line in commits:
            sha, date, subj = (line.split("\t", 2) + ["", ""])[:3]
            files = git("show", "--stat=200", "--oneline", "--no-renames", sha).strip().split("\n")[1:]
            files = [f.strip() for f in files if f.strip()]
            if args.files:
                print("  [%s] %s" % (sha, subj))
                for f in files:
                    print("      " + f)
            blob = " | ".join(files)
            if len(blob) > 600:
                blob = blob[:600] + " ...(截断)"
            rows.append((sha, date, subj, blob))
        with io.open(FEED, "a", encoding="utf-8", newline="") as f:
            for sha, date, subj, files in rows:
                f.write("\t".join([datetime.now(CST).strftime("%Y-%m-%d %H:%M:%S"), sha, date, subj, files]) + "\n")
        # 先落台账、再推状态：中途崩掉最多重复记一遍，绝不会漏记
        io.open(STATE, "w", encoding="utf-8", newline="").write(head + "\n")
        print("  已写入 %s（%d 行）" % (os.path.relpath(FEED, REPO), len(rows)))

    # handoff 里给我们的新说明：只提示路径，内容自己读
    briefs = git("ls-tree", "-r", "--name-only", BRANCH, "--", "handoff/gpt").strip().split("\n")
    briefs = [b for b in briefs if b.lower().endswith("readme.md")]
    if briefs:
        print("  handoff 内 README（%d 个）：" % len(briefs))
        for b in briefs[-6:]:
            print("   * " + b)
    return 0


if __name__ == "__main__":
    sys.exit(main())
