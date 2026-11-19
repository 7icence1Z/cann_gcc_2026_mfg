# -*- coding: utf-8 -*-
"""shots —— 炮次台账的唯一权威入口（成绩 + 耗时 + 提交号），见子命令说明。

为什么要有它：2026-11-17 审计发现「134 个变体的 NOTES.md 没有提交号、78 个变体三处台账
全无记录、shotlog.tsv 只有 2 行」，也就是说**打了多少炮、每炮什么读数，事后无法对账**。
根因是记录靠手写、散在三处。现在改成：提交号是唯一键，读数一律从判题 API 拉，
本工具负责收集/缓存/出表；提交路径负责把 sid 追加进来。

判题 API 的 query 不计次数、不耗额度（只有 submit 才消耗），所以随时可重拉。

用法：
    python tools/shots.py sync              # 从各处收集 sid，补齐缓存（只读 API）
    python tools/shots.py table             # 出总表（成绩 + 耗时）
    python tools/shots.py table --tsv       # 顺便重写 build/shotlog.tsv
    python tools/shots.py table --md        # 顺便重写 ops/radius/SHOTS.md 的表体
    python tools/shots.py add <sid> <variant> [note]   # 新炮登记（先 add，再 sync）
    python tools/shots.py audit             # 哪些变体缺 sid / 缺读数
"""
import argparse
import io
import json
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "build", "shots_cache.json")
SHOTLOG = os.path.join(ROOT, "build", "shotlog.tsv")
SID_RE = re.compile(r"\b[0-9a-f]{24}\b")
PENDING = os.path.join(ROOT, "build", "shots_pending.tsv")


def rd(p):
    try:
        return io.open(p, encoding="utf-8", errors="replace").read()
    except OSError:
        return ""


def load_cache():
    if os.path.exists(CACHE):
        try:
            return json.loads(rd(CACHE))
        except ValueError:
            pass
    return {}


def save_cache(c):
    io.open(CACHE, "w", encoding="utf-8", newline="\n").write(
        json.dumps(c, ensure_ascii=False, indent=1, sort_keys=True))


def collect():
    """(sid -> variant) 与 (sid -> note)。来源：各变体 NOTES/PROBE、三处台账、pending。"""
    m, note = {}, {}
    base = os.path.join(ROOT, "ops", "radius")
    if os.path.isdir(base):
        for v in sorted(os.listdir(base)):
            d = os.path.join(base, v)
            if not os.path.isdir(d) or not v.startswith("v"):
                continue
            txt = rd(os.path.join(d, "NOTES.md")) + rd(os.path.join(d, "PROBE.md"))
            for s in SID_RE.findall(txt):
                m.setdefault(s, v)
    for p in (SHOTLOG, os.path.join(base, "SHOTS.md"), os.path.join(base, "LEDGER.md"),
              PENDING):
        for line in rd(p).splitlines():
            sids = SID_RE.findall(line)
            if not sids:
                continue
            v = None
            mm = re.search(r"\bv\d+[0-9a-zA-Z_-]*", line)
            if mm:
                v = mm.group(0)
            for s in sids:
                if v:
                    m.setdefault(s, v)
                note.setdefault(s, line.strip()[:180])
    return m, note


def query(sid):
    p = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "cannjudge.py"),
                        "query", "--sid", sid],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = p.stdout or ""
    if not out.strip():
        return None
    head = out.splitlines()[0]
    st = re.search(r"status=([A-Za-z ]+?)\s+number=", head)
    status = st.group(1).strip() if st else "?"
    rows = []
    for line in out.splitlines()[1:]:
        if not line.strip() or "time_us" in line:
            continue
        g = re.match(r"^\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S.*?)\s+(\S+)\s*$", line)
        if not g:
            continue
        t, tb, cs, pr = g.group(2), g.group(3), g.group(4).strip(), g.group(5)
        rows.append({"time_us": None if t in ("-", "None") else float(t),
                     "status": cs,
                     "prec": None if pr in ("-", "None") else float(pr)})
    return {"status": status, "cases": rows, "fetched": time.strftime("%Y-%m-%dT%H:%M:%S")}


def cmd_sync(a):
    m, note = collect()
    c = load_cache()
    todo = [s for s in m if s not in c or a.force]
    print("收集到 %d 个 sid，需拉取 %d 个" % (len(m), len(todo)))
    for i, s in enumerate(sorted(todo)):
        r = query(s)
        if r is None:
            print("  [%d/%d] %s 查询失败" % (i + 1, len(todo), s))
            continue
        r["variant"] = m.get(s, "?")
        c[s] = r
        if (i + 1) % 5 == 0:
            print("  [%d/%d] ..." % (i + 1, len(todo)))
            save_cache(c)
        time.sleep(0.2)
    for s, v in m.items():
        if s in c and not c[s].get("variant"):
            c[s]["variant"] = v
        if s in c and note.get(s) and not c[s].get("note"):
            c[s]["note"] = note[s]
    save_cache(c)
    print("缓存 %s：%d 条" % (os.path.relpath(CACHE, ROOT), len(c)))
    return 0


def sid_time(sid):
    """提交墙钟时间（+08:00）。MongoDB 风格 ObjectId 的前 4 字节是大端 Unix 秒，
    实测与手记时间一致（v164: sid 还原 11:39:13 / 手记 11:40:36）⇒ 判题 API 不返回时间也能恢复。"""
    try:
        ts = int(sid[:8], 16)
    except (ValueError, TypeError):
        return ""
    import datetime
    return datetime.datetime.fromtimestamp(
        ts, datetime.timezone(datetime.timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")


def _fmt(r):
    """一个用例读数的标准写法：状态 + precision + 耗时（缺哪项就省哪项）。"""
    cs = r.get("cases") or []
    out = []
    for i in range(2):
        if i < len(cs):
            c = cs[i]
            st = {"Pass": "Pass", "Wrong Answer": "WA"}.get(c["status"], c["status"])
            bits = [st]
            if c.get("prec") is not None:
                bits.append("prec=%.5g" % c["prec"])
            if c.get("time_us") is not None:
                bits.append("%.3fus" % c["time_us"])
            out.append(" ".join(bits))
        else:
            out.append("-")
    return out


def _fmt_tail(r):
    """用例 3–8 的紧凑摘要（2026-11-19 21:1x 加，`docs/05` §8.2 第 2 条 / §8.3 矛盾④）。

    为什么要有它：三要素只记「sid + 用例 1 + 用例 2」，于是 7/8 那一炮（第 125 炮）在台账里
    只显示 `Pass / Pass` —— 「用例 3–7 全 `1`、用例 4 用了 `135.7 ms`、用例 8 读精确 `0.5`」
    这套本段最重要的成绩在**唯一权威表里看不见**。用例 2 Pass 之后每次发射的新信息**全部**落在用例 3–8 上，
    所以这一列不是装饰。

    写法：`3-7=PPPPP 8=W0.5@36.291us`
      `P` = Pass；`W<prec>` = WA（保留 4 位有效数字）；`S` = 首败后没回传（Skipped/无读数）；
      其它状态取状态名前 3 字母（`TLE` / `RUN` …）。用例 8 另附耗时（`@`），因为它是最常被比较的那一格。
    """
    cs = r.get("cases") or []
    abbr = {"Pass": "P", "Wrong Answer": "W", "Skipped": "S"}
    tok = []
    for i in range(2, 8):
        if i < len(cs):
            c = cs[i]
            st = c.get("status") or "?"
            t = abbr.get(st)
            if t is None:
                t = ("TLE" if "ime" in st and "imit" in st else st[:3].upper())
            if st == "Wrong Answer" and c.get("prec") is not None:
                t = "W%.4g" % c["prec"]
            tok.append(t)
        else:
            tok.append("S")
    head = "3-7=" + "".join(tok[:5])
    c8 = tok[5]
    if len(cs) > 7 and cs[7].get("time_us") is not None and c8 != "S":
        c8 += "@%.3fus" % cs[7]["time_us"]
    return head + " 8=" + c8


def cmd_table(a):
    m, _ = collect()
    c = load_cache()
    rows = []
    for s, v in m.items():
        r = c.get(s)
        if not r:
            # 2026-11-18 11:2x 修：collect() 用 `\b[0-9a-f]{24}\b` 抓 sid，而**用例的 testcase_id 也是 24 位十六进制**
            #   ⇒ 谁把 testcase_id 写进 NOTES.md，就会被当成一炮收进台账（已踩过一次：v249 的 API 表把 8 个用例 id 写进去了）。
            #   凡是 `cannjudge query` 拉不到数据的一律不进表；真正的 sid 一定拉得到。
            print("  [skip] 收集到但 API 拉不到（多半不是 sid）：%s -> %s" % (s, v))
            continue
        c1, c2 = _fmt(r)
        rows.append((v, s, r.get("status", "?"), c1, c2, _fmt_tail(r)))
    rows.sort(key=lambda t: (sid_time(t[1]) or "~", t[0]))

    # 注意：新列 `cases3to8` **必须加在最后一列**。`tools/semlib.py` 的 `shot_rows()`/`case_readings()`
    #   硬取 `f[:6]` 且把第 6 个字段当 `note`；插在中间会把 `note` 挤掉、静默改掉所有下游读数。
    tsv = ["# time(+08:00)\tvariant\tsid\tcase1\tcase2\tnote\tcases3to8"]
    hdr = "%-19s %-24s %-26s %-22s %s" % ("time(+08:00)", "variant", "sid", "case1", "case2")
    print(hdr)
    print("-" * len(hdr))
    for v, s, st, c1, c2, tail in rows:
        t = sid_time(s) or "?"
        print("%-19s %-24s %-26s %-22s %s" % (t[5:], v, s, c1, c2))
        tsv.append("%s\t%s\t%s\t%s\t%s\t%s\t%s" % (t, v, s, c1, c2, st, tail))
    if a.tsv:
        io.open(SHOTLOG, "w", encoding="utf-8", newline="\n").write("\n".join(tsv) + "\n")
        print("\n已重写 %s（%d 行）" % (os.path.relpath(SHOTLOG, ROOT), len(tsv) - 1))
    if a.md:
        md = os.path.join(ROOT, "ops", "radius", "SHOTS.md")
        body = ["<!-- AUTO-SHOTS-BEGIN 由 tools/shots.py table --md 生成，勿手改 -->",
                "| 提交时间(+08:00) | variant | sid | 用例1 | 用例2 | 用例3–8（2026-11-19 21:1x 起） |",
                "|---|---|---|---|---|---|"]
        for v, s2, st, c1, c2, tail in rows:
            body.append("| %s | `%s` | `%s` | %s | %s | %s |"
                        % (sid_time(s2) or "?", v, s2, c1, c2, tail))
        body.append("<!-- AUTO-SHOTS-END -->")
        txt = rd(md)
        b, e = "<!-- AUTO-SHOTS-BEGIN", "<!-- AUTO-SHOTS-END -->"
        if b in txt and e in txt:
            pre = txt.split(b)[0]
            post = txt.split(e, 1)[1]
            txt = pre + "\n".join(body) + post
        else:
            txt = txt.rstrip() + "\n\n## 补录：按提交号从判题 API 回填（权威）\n\n" + "\n".join(body) + "\n"
        io.open(md, "w", encoding="utf-8", newline="\n").write(txt)
        print("已更新 %s 的自动块（%d 炮）" % (os.path.relpath(md, ROOT), len(rows)))
    return 0


def cmd_add(a):
    line = "%s\t%s\t%s\t%s\n" % (a.variant, a.sid, a.note or "", time.strftime("%Y-%m-%dT%H:%M:%S"))
    hdr = "# variant\tsid\tnote\ttime\n"
    old = rd(PENDING)
    if not old:
        old = hdr
    if a.sid not in old:
        io.open(PENDING, "a", encoding="utf-8", newline="\n").write(line)
        print("已登记 %s -> %s（接下来跑 shots.py sync）" % (a.sid, a.variant))
    else:
        print("已存在: %s" % a.sid)
    return 0


def cmd_audit(a):
    base = os.path.join(ROOT, "ops", "radius")
    c = load_cache()
    sids_in_cache = set(c)
    miss_sid, miss_read = [], []
    for v in sorted(os.listdir(base)):
        d = os.path.join(base, v)
        if not os.path.isdir(d) or not v.startswith("v"):
            continue
        txt = rd(os.path.join(d, "NOTES.md")) + rd(os.path.join(d, "PROBE.md"))
        sids = SID_RE.findall(txt)
        if not sids:
            miss_sid.append(v)
        elif not any(s in sids_in_cache for s in sids):
            miss_read.append(v)
    print("变体 %d 个" % (len(miss_sid) + len(miss_read) + len(c)))
    print("NOTES.md 无提交号: %d 个" % len(miss_sid))
    print("有提交号但缓存里没有读数: %d 个" % len(miss_read))
    print("缓存内可对账的炮: %d" % len(sids_in_cache))
    return 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd")
    s1 = sub.add_parser("sync"); s1.add_argument("--force", action="store_true")
    s2 = sub.add_parser("table"); s2.add_argument("--tsv", action="store_true"); s2.add_argument("--md", action="store_true")
    s3 = sub.add_parser("add"); s3.add_argument("sid"); s3.add_argument("variant"); s3.add_argument("note", nargs="?", default="")
    sub.add_parser("audit")
    a = ap.parse_args()
    return {"sync": cmd_sync, "table": cmd_table, "add": cmd_add, "audit": cmd_audit}[a.cmd or "audit"](a)


if __name__ == "__main__":
    sys.exit(main())
