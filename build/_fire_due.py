#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""过夜自动发炮闸（每 1 小时最多一发，严格按上一发真实时刻算）。

规则（用户明示）：
  * 默认每 1 小时最多一发真优化炮；"免间隔"只适用于用户逐点头名的 v394–v398/v399/v413，本脚本不认任何豁免。
  * 队列见 build/research/speed/FIRE_QUEUE.txt，一行一个包名（ops/radius/<名>）。
  * 只发**已过门禁**的包：`_suite_vec.py` PASS + NOTES.md 里没有 24 位 sid（未发）。

用法：
  python -X utf8 -B build/_fire_due.py --dry    # 只报告差多少分钟、下一发是谁
  python -X utf8 -B build/_fire_due.py          # 到点就发，并轮询到出结果，自动补台账
"""
from __future__ import annotations

import io
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(REPO, "build", "shotlog.tsv")
QUEUE = os.path.join(REPO, "build", "research", "speed", "FIRE_QUEUE.txt")
CST = timezone(timedelta(hours=8))
SID_RE = re.compile(r"\b6[0-9a-f]{23}\b")
GAP_MIN = 20.4   # [2026-11-23 12:2x] 用户把间隔下限改为 **20 min**（原 10 min）；0.4 min 余量防 429。


def last_shot() -> datetime | None:
    """真·上一发时刻 = max(台账末行, shots_pending 末行)。

    [2026-11-21 08:49 修复] 原来只读台账 ⇒ 台账还没 sync 时看不到刚发出的那一炮。
    实测后果：v428(08:45:2x) 刚发，本脚本按台账 08:34:39 算 ⇒ 08:49:11 又发了 v427，
    实际间隔只有 3.9 min（平台这次没给 429，纯属运气）。现在把 pending 也算进去。
    """
    best = None
    lines = io.open(LOG, encoding="utf-8", newline="").read().strip().split("\n")
    for line in reversed(lines):
        if line.startswith("#"):
            continue
        f = line.split("\t")
        try:
            best = datetime.strptime(f[0].strip(), "%Y-%m-%d %H:%M:%S").replace(tzinfo=CST)
            break
        except Exception:
            continue
    pdg = os.path.join(REPO, "build", "shots_pending.tsv")
    if os.path.exists(pdg):
        plines = [l for l in io.open(pdg, encoding="utf-8", newline="").read().strip().split("\n") if l.strip()]
        for line in reversed(plines):
            f = line.split("\t")
            if len(f) < 4:
                continue
            try:
                d = datetime.strptime(f[3].strip(), "%Y-%m-%dT%H:%M:%S").replace(tzinfo=CST)
            except Exception:
                continue
            if best is None or d > best:
                best = d
            break
    return best


def pending() -> list[str]:
    if not os.path.exists(QUEUE):
        return []
    out = []
    for line in io.open(QUEUE, encoding="utf-8").read().split("\n"):
        # [2026-11-22 02:5x] PS 5.1 的 `Set-Content -Encoding utf8` 会写 BOM ⇒ 首项变成 '\ufeffv519-ubref'，
        #   于是 NOTES 路径不存在 ⇒ 被当成"已发"而静默跳过。这里无条件剥掉 BOM。
        s = line.split("#")[0].replace("\ufeff", "").strip()
        if s:
            out.append(s)
    return out


def unfired(pkg: str) -> bool:
    notes = os.path.join(REPO, "ops", "radius", pkg, "NOTES.md")
    if not os.path.exists(notes):
        # [2026-11-22 02:5x] 原来 return False ⇒ 上层当成"已有 sid、视为已发"，既不发也不弹队列。
        #   包名写错（含 BOM/typo）时这是最坏的行为。改成 True：按"未发"处理，让人看见。
        print("!! 警告：%s 的 NOTES.md 不存在（包名打错了？）⇒ 按未发处理" % pkg)
        return True
    return SID_RE.search(io.open(notes, encoding="utf-8", newline="").read()) is None


def save_queue(items: list[str]) -> None:
    io.open(QUEUE, "w", encoding="utf-8", newline="").write("\n".join(items) + ("\n" if items else ""))


def run(*cmd: str) -> tuple[int, str]:
    p = subprocess.run([sys.executable, "-X", "utf8", "-B", *cmd], cwd=REPO, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def main() -> int:
    dry = "--dry" in sys.argv
    now = datetime.now(CST)
    ls = last_shot()
    wait = 0.0 if ls is None else GAP_MIN - (now - ls).total_seconds() / 60.0
    q = pending()
    print("现在 %s；上一发 %s；距 %.0f min 门还差 %.1f 分钟；待发 %s"
          % (now.strftime("%H:%M:%S"), ls.strftime("%H:%M:%S") if ls else "?", GAP_MIN - 0.4, max(0.0, wait), q or "（空）"))
    if not q:
        print("队列空 ⇒ 不发。")
        return 0
    if wait > 0:
        # [2026-11-21 09:22 修复] 这里原来会 `sleep` 到点后**用睡着之前读到的旧队列**去发
        #   （sleep 期间队列被改过就发错包：09:21 就因此发了本该被 v432 顶掉的 v425-nbshape）。
        #   现在一律返回，让外层 60 s 循环下一圈拿着**最新队列**重新判断。
        print("未到点（还差 %.1f 分钟）⇒ 不发，下一圈再判。" % wait)
        return 0
    pkg = q[0]
    if not unfired(pkg):
        print("%s 的 NOTES.md 已有 sid ⇒ 视为已发，跳过；**不弹出队列**，等人看（2026-11-21 09:1x："
              "v430-intab 就是被这里静默弹出、白白错过后半夜的）。" % pkg)
        return 0
    if dry:
        print("[dry] 会发 %s" % pkg)
        return 0
    pdir = os.path.join("ops", "radius", pkg)
    print("发炮：%s ..." % pkg)
    rc, out = run(os.path.join("tools", "cannjudge.py"), "submit", "--problem", "radius", "--dir", pdir)
    m = re.search(r"sid=([0-9a-f]{24})", out)
    if not m:
        print("!! 提交失败，输出：\n" + out[-1500:])
        return 2
    sid = m.group(1)
    print("sid = %s" % sid)
    save_queue(q[1:])

    last = ""
    for _ in range(40):
        time.sleep(20)
        rc, out = run(os.path.join("tools", "cannjudge.py"), "query", "--sid", sid)
        if out != last:
            tail = "\n".join([l for l in out.strip().split("\n") if l.strip()][:11])
            print(tail)
            last = out
        if re.search(r"status=(Pass|Wrong Answer|Runtime Error|Time Limit|Compile)", out):
            break
    # 台账
    run(os.path.join("tools", "shots.py"), "sync")
    run(os.path.join("build", "_ledger_fix.py"))
    rc, out = run(os.path.join("tools", "shots_verify.py"))
    print(out.strip().split("\n")[-1])
    print("记得把读数回填 ops/radius/%s/NOTES.md 并推分支。" % pkg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
