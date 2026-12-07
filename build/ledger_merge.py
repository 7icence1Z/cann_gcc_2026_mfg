#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Merge every firing ledger in this repo into build/LEDGER_MASTER.tsv + .md.

Read-only w.r.t. every existing file.  New files only:
  build/ledger_merge.py
  build/LEDGER_MASTER.tsv
  build/LEDGER_MASTER.md

Conflict policy: same (sid, case) with different values in different ledgers
keeps ALL rows; the source_file / source_line columns identify each one.
No interpolation, no estimated numbers, no model-account numbers.
"""
import os
import re
import csv
import io
import sys
import hashlib
import statistics
from collections import defaultdict, OrderedDict
from datetime import datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, "build")
OUT_TSV = os.path.join(BUILD, "LEDGER_MASTER.tsv")
OUT_MD = os.path.join(BUILD, "LEDGER_MASTER.md")

# ----------------------------------------------------------------------------
# small helpers
# ----------------------------------------------------------------------------

def rel(p):
    return os.path.relpath(p, ROOT).replace("\\", "/")


def read_lines(p):
    with open(p, "r", encoding="utf-8", newline="") as f:
        return f.read().splitlines()


def clean(x):
    if x is None:
        return ""
    return (x.replace("**", "").replace("`", "")
             .replace("\u00a0", " ").replace("（", "(").replace("）", ")")
             .strip())


def num(x):
    """First float in a table cell; None if no number."""
    s = clean(x)
    if re.fullmatch(r"\d+\s*/\s*\d+", s):
        return None
    s = s.replace(",", "").replace(" ", "")
    m = re.search(r"[-+]?\d+(?:\.\d+)?", s)
    if not m:
        return None
    try:
        v = float(m.group())
    except ValueError:
        return None
    return v


def is_sid(s):
    s = clean(s).replace("…", "").replace("...", "")
    return bool(re.fullmatch(r"6[0-9a-f]{7,23}", s))


def is_pkg(s):
    return bool(re.match(r"^v\d{3,4}[a-z0-9\-]*$", clean(s)))


def is_time(s):
    s = clean(s)
    return bool(
        re.match(r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}", s)
        or re.match(r"^\d{1,2}-\d{1,2}\s+\d{1,2}:\d{2}", s)
        or re.match(r"^\d{1,2}:\d{2}$", s)
    )


def norm_status(s):
    s = clean(s).upper()
    if not s:
        return ""
    if "COMPILE" in s:
        return "Compile Error"
    if "RUNTIME" in s or re.search(r"\bRE\b", s):
        return "RE"
    if "WRONG" in s or re.search(r"\bWA\b", s):
        return "WA"
    if s.startswith("PASS") or s.startswith("8/8"):
        return "Pass"
    if "SKIP" in s:
        return "Skipped"
    if s in ("-", "—", "–"):
        return "Skipped"
    return "unknown"


def cell_status(x, default="Pass"):
    s = clean(x).upper()
    if "COMPILE" in s:
        return "Compile Error"
    if "RUNTIME" in s or re.search(r"\bRE\b", s):
        return "RE"
    if "WRONG" in s or re.search(r"\bWA\b", s):
        return "WA"
    if "SKIP" in s:
        return "Skipped"
    if num(x) is not None:
        return default
    if s in ("-", "—", "–", ""):
        return "Skipped"
    return "unknown"


def parse_us_cell(s):
    """Parse a `Pass prec=1 56.324us` / `WA ... 14.527us` blob."""
    s = clean(s)
    st = norm_status(s)
    m = re.search(r"([-+]?\d+(?:\.\d+)?)\s*us", s, re.I)
    if not m:
        # bare number is accepted only when a status token is present
        m2 = re.fullmatch(r"([-+]?\d+(?:\.\d+)?)", s)
        if m2:
            return st or "unknown", float(m2.group(1))
        return st, None
    return st, float(m.group(1))


# ----------------------------------------------------------------------------
# time normalisation.  All ledgers are either local (UTC+8) or ISO UTC (`Z`).
# Output is `YYYY-MM-DD HH:MM` for both zones.
# ----------------------------------------------------------------------------

def parse_time(raw, default_date=None):
    s = clean(raw)
    if not s:
        return "", ""
    s = s.replace("T", " ")
    s = re.sub(r"\s+", " ", s)

    y = mo = d = None
    hh = mm = 0
    tz = None

    m = re.search(
        r"(\d{4})-(\d{2})-(\d{2})[ ](\d{1,2}):(\d{2})(?::(\d{2}))?"
        r"(?:\.\d+)?\s*(Z|[+-]\d{2}:?\d{2})?", s)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        hh, mm = int(m.group(4)), int(m.group(5))
        tz = m.group(7)
    else:
        m = re.search(r"(\d{1,2})-(\d{1,2})[ ](\d{1,2}):(\d{2})", s)
        if m:
            y = int(default_date[:4]) if default_date else 2026
            mo, d = int(m.group(1)), int(m.group(2))
            hh, mm = int(m.group(3)), int(m.group(4))
        else:
            m = re.search(r"^(\d{1,2}):(\d{2})", s)
            if m and default_date:
                y, mo, d = (int(x) for x in default_date.split("-"))
                hh, mm = int(m.group(1)), int(m.group(2))
            else:
                return "", ""
    try:
        wall = datetime(y, mo, d, hh, mm)
    except ValueError:
        return "", ""

    if tz and tz.upper() == "Z":
        utc = wall
        loc = wall + timedelta(hours=8)
    elif tz and re.fullmatch(r"[+-]\d{2}:?\d{2}", tz):
        sign = 1 if tz[0] == "+" else -1
        off = int(tz[1:3]) * 60 + int(tz[-2:])
        loc = wall
        utc = wall - timedelta(minutes=sign * off)
    else:
        # naive timestamps in this repo are Beijing local time
        loc = wall
        utc = wall - timedelta(hours=8)
    return utc.strftime("%Y-%m-%d %H:%M"), loc.strftime("%Y-%m-%d %H:%M")


# ----------------------------------------------------------------------------
# row collection
# ----------------------------------------------------------------------------

class Raw(object):
    __slots__ = ("pkg", "sid", "time_raw", "case", "us", "status", "score",
                 "source_file", "source_line", "note", "default_date")

    def __init__(self, pkg, sid, time_raw, case, us, status, score,
                 source_file, source_line, note="", default_date=None):
        self.pkg = clean(pkg)
        self.sid = clean(sid)
        self.time_raw = clean(time_raw)
        self.case = int(case)
        self.us = float(us)
        self.status = clean(status) or "unknown"
        self.score = clean(score)
        self.source_file = source_file
        self.source_line = int(source_line)
        self.note = clean(note)
        self.default_date = default_date


RAW = []
SEEN = set()


def add(pkg, sid, time_raw, case, us, status, score, source_file, source_line,
        note="", default_date=None):
    if us is None:
        return
    try:
        us = float(us)
    except (TypeError, ValueError):
        return
    if not (1 <= int(case) <= 8) or us <= 0:
        return
    key = (source_file, int(source_line), clean(sid), int(case), round(us, 6),
           clean(status), clean(score))
    if key in SEEN:
        return
    SEEN.add(key)
    RAW.append(Raw(pkg, sid, time_raw, case, us, status, score,
                   source_file, source_line, note, default_date))


# ----------------------------------------------------------------------------
# parser: shotlog.tsv / shotlog.snapshot.tsv (mixed layouts)
# ----------------------------------------------------------------------------

def _parse_cases3to8(blob, pkg, sid, t, src, ln, note, default_date):
    if not blob:
        return
    for tok in re.split(r"\s+", blob.strip()):
        if not tok:
            continue
        m = re.match(r"^(\d)(?:-(\d))?=(.*)$", tok)
        if not m:
            continue
        a = int(m.group(1))
        b = int(m.group(2)) if m.group(2) else a
        val = m.group(3)
        if a < 3 or a > 8:
            continue
        if b > a:
            chars = val
            for off, ch in enumerate(chars):
                c = a + off
                if c > 8:
                    break
                st = {"P": "Pass", "S": "Skipped", "W": "WA",
                      "R": "RE", "-": "Skipped"}.get(ch.upper(), "unknown")
                if st in ("Pass", "WA", "RE"):
                    # no numeric reading in the shorthand
                    continue
        else:
            st = "unknown"
            us = None
            mm = re.match(r"^([PSWR])(?:@([0-9.]+)us?)?$", val, re.I)
            if mm:
                st = {"P": "Pass", "S": "Skipped", "W": "WA",
                      "R": "RE"}.get(mm.group(1).upper(), "unknown")
                if mm.group(2):
                    us = float(mm.group(2))
            else:
                mm = re.match(r"^@?([0-9.]+)us?$", val, re.I)
                if mm:
                    st, us = "Pass", float(mm.group(1))
            if us:
                add(pkg, sid, t, a, us, st, "", src, ln, note, default_date)


def parse_shotlog_like(path):
    src = rel(path)
    for ln, line in enumerate(read_lines(path), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        f = [x.strip() for x in line.split("\t")]
        if len(f) < 5:
            continue

        # early 8-in-one: time, pkg, sid, "a / b / ... / h", note, ...
        if (len(f) >= 4 and is_time(f[0]) and is_pkg(f[1]) and is_sid(f[2])
                and f[3].count("/") >= 7):
            vals = re.findall(r"[-+]?\d+(?:\.\d+)?", f[3])
            if len(vals) >= 8:
                note = " | ".join(f[4:])
                st = "Pass" if all(float(v) > 0 for v in vals[:8]) else "unknown"
                for i, v in enumerate(vals[:8], 1):
                    add(f[1], f[2], f[0], i, v, st, "", src, ln, note)
                continue

        # early 7-column: time, pkg, sid, case1, case2, note, cases3to8
        if (is_time(f[0]) and is_pkg(f[1]) and is_sid(f[2])
                and len(f) >= 6 and ("Pass" in f[3] or "WA" in f[3]
                                     or "Skipped" in f[3] or "RE" in f[3])):
            note = f[5] if len(f) >= 7 else ""
            for case, blob in ((1, f[3]), (2, f[4])):
                st, us = parse_us_cell(blob)
                if us:
                    add(f[1], f[2], f[0], case, us, st, "", src, ln, note)
            tail = f[6] if len(f) >= 7 else ""
            _parse_cases3to8(tail, f[1], f[2], f[0], src, ln, note, None)
            continue

        # late format: the first three columns are a permutation of
        # time / pkg / sid, then status / [n/8] / score / c1..c8 / note.
        ti = next((i for i, x in enumerate(f[:4]) if is_time(x)), None)
        si = next((i for i, x in enumerate(f[:4]) if is_sid(x)), None)
        pi = next((i for i, x in enumerate(f[:4]) if is_pkg(x)), None)
        if ti is None or si is None or pi is None:
            continue
        rest = [x for i, x in enumerate(f) if i not in (ti, si, pi)]
        overall = ""
        for x in rest[:4]:
            st = norm_status(x)
            if st and st != "unknown":
                overall = st
                break
        passcnt = ""
        for x in rest[:4]:
            m = re.fullmatch(r"(\d)\s*/\s*8", clean(x))
            if m:
                passcnt = m.group(1)
                break

        runs = []
        for start in range(len(rest)):
            seq = rest[start:start + 8]
            if len(seq) == 8 and all(
                    num(x) is not None or clean(x) in ("-", "—", "–", "")
                    for x in seq):
                runs.append((start, seq))
        if not runs:
            continue
        # A late row is [status] [n/8] [score] c1..c8 [note].  The score is a
        # bare number immediately before the cells and can itself start an
        # 8-number run (e.g. 37.810 | 7.317 | 6.440 | ...).  c1/c2/c7/c8 are
        # the µs cells and are always < 30 µs in this repo, so use that to
        # reject a run that starts on the score.  Prefer the last plausible
        # run because the score is before the cells, not after them.
        plausible = []
        for start, seq in runs:
            v0, v1, v6, v7 = num(seq[0]), num(seq[1]), num(seq[6]), num(seq[7])
            if None not in (v0, v1, v6, v7) and max(v0, v1, v6, v7) < 30:
                plausible.append((start, seq))
        start, seq = (plausible or runs)[-1]
        score = ""
        for x in reversed(rest[:start]):
            if re.fullmatch(r"\d+(?:\.\d+)?", clean(x)) and not re.fullmatch(
                    r"\d+\s*/\s*8", clean(x)):
                score = clean(x)
                break
        note = " ".join(rest[start + 8:])

        for i, cell in enumerate(seq, 1):
            v = num(cell)
            if v is None:
                continue
            if overall in ("Pass", "WA", "RE"):
                st = overall
            elif passcnt == "8":
                st = "Pass"
            else:
                st = "unknown"
            add(f[pi], f[si], f[ti], i, v, st, score, src, ln, note)


# ----------------------------------------------------------------------------
# parser: revive-ledger/ledger.csv (trustworthy per-cell statuses)
# ----------------------------------------------------------------------------

def parse_ledger_csv(path):
    src = rel(path)
    with open(path, "r", encoding="utf-8", newline="") as f:
        rd = csv.reader(f)
        header = next(rd)
        for ln, row in enumerate(rd, 2):
            if len(row) < 19:
                continue
            pkg, sid, t = row[0], row[1], row[2]
            ts = row[3:11]
            ss = row[11:19]
            note = row[21] if len(row) > 21 else ""
            verdict = row[19] if len(row) > 19 else ""
            for i, (tv, sv) in enumerate(zip(ts, ss), 1):
                v = num(tv)
                if v is None:
                    continue
                st = norm_status(sv) or "unknown"
                add(pkg, sid, t, i, v, st, "", src, ln, note or verdict)


# ----------------------------------------------------------------------------
# parser: shots_scored.tsv (ISO UTC, mean score, t1..t8)
# ----------------------------------------------------------------------------

def parse_shots_scored(path):
    src = rel(path)
    for ln, line in enumerate(read_lines(path), 1):
        if not line.strip():
            continue
        f = line.split("\t")
        # create, pkg, sid, npass, mean, "score_c1..c8", "us_c1..c8"
        if len(f) < 7 or f[0].lower() == "create":
            continue
        create, pkg, sid = f[0], f[1], f[2]
        try:
            npass = int(f[3])
        except ValueError:
            npass = -1
        mean = f[4]
        us = re.split(r"\s+", f[6].strip()) if len(f) > 6 else []
        for i, x in enumerate(us[:8], 1):
            v = num(x)
            if v is None:
                continue
            st = "Pass" if npass == 8 else "unknown"
            add(pkg, sid, create, i, v, st, mean, src, ln,
                "npass=%s" % npass)


# ----------------------------------------------------------------------------
# parser: v2220_dropped_wins/_scan/cells.tsv
# first column is often time or sid, despite the `variant` header.
# ----------------------------------------------------------------------------

def parse_cells_tsv(path):
    src = rel(path)
    for ln, line in enumerate(read_lines(path), 1):
        if not line.strip():
            continue
        f = [x.strip() for x in line.split("\t")]
        if len(f) < 11 or f[0].lower() == "variant":
            continue
        f0, sid = f[0], f[1]
        pkg = f0 if is_pkg(f0) else ""
        t = f0 if is_time(f0) else ""
        if not is_sid(sid):
            continue
        srcname = f[10] if len(f) > 10 else ""
        pending = f[11] if len(f) > 11 else ""
        note = "cells.tsv src=%s pending=%s" % (srcname, pending)
        for i, x in enumerate(f[2:10], 1):
            v = num(x)
            if v is None:
                continue
            add(pkg, sid, t, i, v, "unknown", "", src, ln, note)


# ----------------------------------------------------------------------------
# parser: cellmix/shots_full.tsv
# ----------------------------------------------------------------------------

def parse_shots_full(path):
    src = rel(path)
    lines = read_lines(path)
    if not lines:
        return
    header = [x.strip() for x in lines[0].split("\t")]
    idx = {h: i for i, h in enumerate(header)}
    for ln, line in enumerate(lines[1:], 2):
        if not line.strip():
            continue
        f = line.split("\t")
        if len(f) < 16:
            continue
        pkg = f[idx["variant"]]
        sid = f[idx["sid"]]
        t = f[idx["time"]]
        eight = f[idx["8of8"]] if "8of8" in idx else ""
        try:
            passcnt = int(f[idx["passcnt"]])
        except (KeyError, ValueError):
            passcnt = -1
        note = f[idx["note"]] if "note" in idx and idx["note"] < len(f) else ""
        for i in range(1, 9):
            v = num(f[idx["c%d" % i]])
            if v is None:
                continue
            if eight.upper() == "Y":
                st = "Pass"
            elif passcnt > 0:
                st = "unknown"
            else:
                st = "Skipped"
            add(pkg, sid, t, i, v, st, "", src, ln, note)


# ----------------------------------------------------------------------------
# Markdown table helpers
# ----------------------------------------------------------------------------

def split_md(line):
    return [x.strip() for x in line.strip().strip("|").split("|")]


def iter_md_tables(path):
    lines = read_lines(path)
    i = 0
    while i < len(lines) - 1:
        if lines[i].lstrip().startswith("|") and lines[i + 1].lstrip().startswith("|"):
            sep = lines[i + 1].strip()
            if "-" in sep and re.fullmatch(r"\|?[\s:|\-]+\|?", sep):
                start = i + 1
                header = split_md(lines[i])
                rows = []
                j = i + 2
                while j < len(lines) and lines[j].lstrip().startswith("|"):
                    rows.append((j + 1, split_md(lines[j])))
                    j += 1
                yield start, header, rows
                i = j
                continue
        i += 1


def _col(names, *pats):
    for i, n in enumerate(names):
        for p in pats:
            if p in n:
                return i
    return None


def parse_md_shot_tables(path, default_date=None, default_status="Pass",
                         require_sid=True):
    src = rel(path)
    for start, header, rows in iter_md_tables(path):
        names = [clean(h).lower() for h in header]
        if not any(n == "c1" for n in names) or not any(n == "c8" for n in names):
            continue
        pi = _col(names, "包", "pkg")
        si = _col(names, "sid")
        if pi is None or (require_sid and si is None):
            continue
        ti = _col(names, "时间", "提交时间", "发射时间")
        mi = _col(names, "均分", "score")
        sti = _col(names, "状态")
        ni = _col(names, "备注")
        ci = {}
        for i in range(1, 9):
            j = next((k for k, n in enumerate(names) if n == "c%d" % i), None)
            if j is None:
                j = next((k for k, n in enumerate(names) if n.startswith("c%d" % i)), None)
            ci[i] = j
        if any(ci[i] is None for i in range(1, 9)):
            continue
        for ln, row in rows:
            row = row + [""] * (max(len(header), max(ci.values()) + 1) - len(row))
            pkg = clean(row[pi])
            sid = clean(row[si]) if si is not None and si < len(row) else ""
            t = clean(row[ti]) if ti is not None and ti < len(row) else ""
            overall = norm_status(row[sti]) if sti is not None and sti < len(row) else default_status
            if overall == "":
                overall = default_status
            score = clean(row[mi]) if mi is not None and mi < len(row) else ""
            if score and num(score) is None:
                score = ""
            note = clean(row[ni]) if ni is not None and ni < len(row) else ""
            for i in range(1, 9):
                cell = row[ci[i]]
                v = num(cell)
                if v is None or v <= 0:
                    continue
                st = cell_status(cell, default=overall if overall in ("Pass", "WA", "RE") else "Pass")
                if st == "unknown":
                    st = "Pass"
                add(pkg, sid, t, i, v, st, score, src, ln, note, default_date)


def parse_last100(path):
    """LAST100 §3: one `c1..c8` slash-separated column."""
    src = rel(path)
    for start, header, rows in iter_md_tables(path):
        names = [clean(h).lower() for h in header]
        if not any("c1..c8" in n for n in names):
            continue
        ci = next(i for i, n in enumerate(names) if "c1..c8" in n)
        pi = _col(names, "包", "pkg")
        si = _col(names, "sid")
        ti = _col(names, "时间", "提交时间")
        mi = _col(names, "均分", "score")
        if pi is None or si is None or ti is None:
            continue
        for ln, row in rows:
            if ci >= len(row):
                continue
            vals = re.findall(r"[-+]?\d+(?:\.\d+)?", row[ci])
            if len(vals) < 8:
                continue
            pkg = clean(row[pi])
            sid = clean(row[si])
            t = clean(row[ti])
            score = clean(row[mi]) if mi is not None and mi < len(row) else ""
            for i, v in enumerate(vals[:8], 1):
                add(pkg, sid, t, i, v, "Pass", score, src, ln, "LAST100 §3")


def parse_overnight_summary(path):
    """OVERNIGHT_SUMMARY_1203: shot no + pkg, no sid/time."""
    src = rel(path)
    for start, header, rows in iter_md_tables(path):
        names = [clean(h).lower() for h in header]
        if not any(n == "c1" for n in names) or not any(n == "c8" for n in names):
            continue
        pi = _col(names, "包", "pkg")
        mi = _col(names, "均分", "score")
        if pi is None:
            continue
        ci = {i: next((k for k, n in enumerate(names) if n == "c%d" % i), None)
              for i in range(1, 9)}
        if any(v is None for v in ci.values()):
            continue
        shot = _col(names, "炮", "shot")
        for ln, row in rows:
            if len(row) <= pi:
                continue
            pkg = clean(row[pi])
            if not is_pkg(pkg):
                continue
            score = clean(row[mi]) if mi is not None and mi < len(row) else ""
            label = clean(row[shot]) if shot is not None and shot < len(row) else ""
            for i in range(1, 9):
                v = num(row[ci[i]]) if ci[i] < len(row) else None
                if v:
                    add(pkg, "", "", i, v, "Pass", score, src, ln,
                        "OVERNIGHT_SUMMARY %s" % label)


# ----------------------------------------------------------------------------
# parser: POSTMORTEM_1204.md §1.2 (column-oriented, 5 shots)
# ----------------------------------------------------------------------------

PM_META = {
    "v2335": ("v2335-us4-fma", "2026-12-03 19:32", "6b11536185ad43bbe080b535", "38.83"),
    "v2354": ("v2354-ubal", "2026-12-04 00:19", "6b1196a185ad43bbe0856f71", "37.93"),
    "v2357": ("v2357-nq7", "2026-12-04 00:50", "6b119dbd85ad43bbe0a0a730", "36.58"),
    "v2202": ("v2202-c5-cidfold", "2026-12-04 01:20", "6b11a4da85ad43bbe0bbc511", "38.46"),
    "v2366": ("v2366-c3cut", "2026-12-04 01:50", "6b11abf785ad43bbe0d5cdfa", "37.24"),
}


def parse_postmortem(path):
    src = rel(path)
    lines = read_lines(path)
    for start, header, rows in iter_md_tables(path):
        names = [clean(h) for h in header]
        if not (names and names[0] == "格" and any("tbest" in n.lower() for n in names)):
            continue
        cols = {}
        for j, n in enumerate(names):
            m = re.search(r"(v\d{3,4})", n)
            if m and m.group(1) in PM_META:
                cols[j] = m.group(1)
        if len(cols) < 3:
            continue
        means = {}
        for ln, row in rows:
            label = clean(row[0]) if row else ""
            if label.startswith("均分"):
                for j, key in cols.items():
                    if j < len(row):
                        v = num(row[j])
                        if v:
                            means[key] = "%.2f" % v
                continue
            m = re.fullmatch(r"c([1-8])", label)
            if not m:
                continue
            case = int(m.group(1))
            for j, key in cols.items():
                if j >= len(row):
                    continue
                v = num(row[j])
                if v is None:
                    continue
                pkg, t, sid, _ = PM_META[key]
                add(pkg, sid, t, case, v, "Pass", means.get(key, ""),
                    src, ln, "POSTMORTEM §1.2")
        # only one such table


# ----------------------------------------------------------------------------
# parser: VERDICTS_1204.md cell tables
# ----------------------------------------------------------------------------

def _context(lines, start, before=28):
    chunk = "\n".join(lines[max(0, start - before):start])
    pkgs = re.findall(r"(v\d{3,4}[a-z0-9\-]+)", chunk)
    sids = re.findall(r"(6b[0-9a-f]{22})", chunk)
    times = re.findall(r"(2026-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?)", chunk)
    if not times:
        times = re.findall(r"(\d{2}-\d{2} \d{2}:\d{2})", chunk)
    return (pkgs[-1] if pkgs else "", sids[-1] if sids else "",
            times[-1] if times else "")


def parse_verdicts(path):
    src = rel(path)
    lines = read_lines(path)
    for start, header, rows in iter_md_tables(path):
        names = [clean(h).lower() for h in header]
        has_cells = all(("c%d" % i) in names for i in range(1, 9))
        row_cell_table = (bool(names) and names[0] in ("格", "")
                          and any("µs" in n for n in names))
        if not (has_cells or row_cell_table):
            continue
        ctx_pkg, ctx_sid, ctx_time = _context(lines, start)

        # Case A: rows are c1..c8, one value column is `µs`
        if row_cell_table:
            vc = None
            for j, n in enumerate(names):
                if j == 0:
                    continue
                if "µs" in n and (re.search(r"v\d{3,4}", n) or n.strip() == "µs"):
                    vc = j
                    break
            if vc is not None:
                cellmap = {}
                cell_line = {}
                mean = None
                for ln, row in rows:
                    key = clean(row[0]).lower() if row else ""
                    m = re.fullmatch(r"c([1-8])", key)
                    if m:
                        v = num(row[vc]) if vc < len(row) else None
                        if v:
                            cellmap[int(m.group(1))] = v
                            cell_line[int(m.group(1))] = ln
                    elif "均分" in key:
                        vals = [num(x) for x in row[1:] if num(x) is not None]
                        if vals:
                            mean = vals[-1]
                if len(cellmap) >= 6:
                    mm = re.search(r"(v\d{3,4}[a-z0-9\-]+)", names[vc])
                    pkg = mm.group(1) if mm else ctx_pkg
                    for i, v in cellmap.items():
                        add(pkg, ctx_sid, ctx_time, i, v, "Pass",
                            "%.2f" % mean if mean else "", src,
                            cell_line.get(i, start),
                            "VERDICTS cell table")

        # Case B: columns are c1..c8; rows are shot labels (e.g. `v2389 µs`).
        # Skip tables that also have 包/sid columns: those are handled by the
        # shot-table parser and would get a wrong context time here.
        elif (has_cells
              and not any(("包" in n) or ("sid" in n) for n in names)):
            cidx = {i: names.index("c%d" % i) for i in range(1, 9)}
            for ln, row in rows:
                label = clean(row[0]) if row else ""
                m = re.match(r"(v\d{3,4}[a-z0-9\-]+)", label)
                if not m:
                    continue
                pkg = m.group(1)
                if "µs" not in label.lower() and label != pkg:
                    continue
                for i in range(1, 9):
                    j = cidx[i]
                    v = num(row[j]) if j < len(row) else None
                    if v:
                        add(pkg, ctx_sid, ctx_time, i, v, "Pass", "", src, ln,
                            "VERDICTS column table")


# ----------------------------------------------------------------------------
# parser: _histmin.py baseline (12-04 12:01, v2401-c3grid)
# ----------------------------------------------------------------------------

def parse_cell_rows_with_mu(path):
    """Tables shaped ``| 格 | c1..c8 |`` with a ``µs`` value row.

    This is the per-cell reading style used by ``OVERNIGHT_1204_STATUS.md``:
    one row holds c1..c8, the next row optionally holds Pass/WA per cell.
    """
    src = rel(path)
    lines = read_lines(path)
    for start, header, rows in iter_md_tables(path):
        names = [clean(h).lower() for h in header]
        if not names or names[0] not in ("格", ""):
            continue
        if not all(("c%d" % i) in names for i in range(1, 9)):
            continue
        if any("µs" in n for n in names):
            continue
        cidx = {i: names.index("c%d" % i) for i in range(1, 9)}
        ctx_pkg, ctx_sid, ctx_time = _context(lines, start)
        vals = {}
        sts = {}
        val_line = start
        for ln, row in rows:
            key = clean(row[0]).lower() if row else ""
            if key == "µs":
                val_line = ln
                for i in range(1, 9):
                    j = cidx[i]
                    v = num(row[j]) if j < len(row) else None
                    if v is not None:
                        vals[i] = v
            elif key in ("status", "状态"):
                for i in range(1, 9):
                    j = cidx[i]
                    if j < len(row):
                        sts[i] = clean(row[j]) or "unknown"
        if len(vals) < 6:
            continue
        if not ctx_pkg:
            continue
        if not ctx_sid:
            ctx_sid = PKG_SID.get(ctx_pkg, "")
        mean = ""
        for line in reversed(lines[max(0, start - 15):start]):
            m = re.search(r"(?:衍生均分|均分|score)\s*\**\s*([0-9]+(?:\.[0-9]+)?)", line)
            if m:
                mean = m.group(1)
                break
        for i, v in sorted(vals.items()):
            add(ctx_pkg, ctx_sid, ctx_time, i, v,
                sts.get(i, "Pass"), mean, src, val_line,
                "row-cell table (µs row)")


def parse_histmin_baseline(path):
    src = rel(path)
    lines = read_lines(path)
    cur = None
    cur_name = ""
    cur_line = None
    for ln, line in enumerate(lines, 1):
        m = re.search(r"\bcur\s*=\s*\[([^\]]+)\]", line)
        if m and len(re.findall(r"[-+]?\d+(?:\.\d+)?", m.group(1))) >= 8:
            cur = [float(x) for x in re.findall(r"[-+]?\d+(?:\.\d+)?", m.group(1))[:8]]
            cur_line = ln
        m = re.search(r"\bcur_name\s*=\s*[\"']([^\"']+)[\"']", line)
        if m:
            cur_name = m.group(1)
    if cur and cur_name:
        for i, v in enumerate(cur, 1):
            add(cur_name, "", "2026-12-04 12:01", i, v, "unknown", "",
                src, cur_line,
                "baseline per-cell; only source for 12-04 12:01 baseline")


# ----------------------------------------------------------------------------
# parser: shots_pending.tsv (metadata only, no readings)
# ----------------------------------------------------------------------------

def read_pending(path):
    """Return list of (pkg, sid, note, time_raw, line)."""
    out = []
    if not os.path.exists(path):
        return out
    for ln, line in enumerate(read_lines(path), 1):
        if not line.strip():
            continue
        f = [x.strip() for x in line.split("\t")]
        if len(f) < 4:
            continue
        pkg, sid, note, t = f[0], f[1], f[2], f[3]
        if not is_pkg(pkg):
            continue
        out.append((pkg, sid, note, t, ln))
    return out


# ----------------------------------------------------------------------------
# build raw rows
# ----------------------------------------------------------------------------

def parse_retro_compact(path):
    """`no  time  variant  sid  case1  case2`; each case cell is a blob like
    `Pass prec=1 56.324us` / `WA prec=0.3875 14.527us` (older A/B format)."""
    src = rel(path)
    for ln, line in enumerate(read_lines(path), 1):
        if not line.strip():
            continue
        f = line.split("\t")
        if len(f) < 6 or f[0].strip().lower() == "no":
            continue
        _, t, pkg, sid = f[0], f[1], f[2], f[3]
        for case, blob in ((1, f[4]), (2, f[5])):
            st, v = parse_us_cell(blob)
            if v is not None:
                add(pkg, sid, t, case, v, st, "", src, ln)


PARSERS = [
    ("build/shotlog.tsv", parse_shotlog_like),
    ("build/revive-ledger/shotlog.snapshot.tsv", parse_shotlog_like),
    ("build/revive-ledger/ledger.csv", parse_ledger_csv),
    ("build/cellmix/shots_full.tsv", parse_shots_full),
    ("build/v2220_dropped_wins/_scan/shots_scored.tsv", parse_shots_scored),
    ("build/v2220_dropped_wins/_scan/cells.tsv", parse_cells_tsv),
    ("build/retro/ledger_compact.tsv", parse_retro_compact),
    ("build/T109_LEDGER.md", lambda p: parse_md_shot_tables(p, "2026-12-03")),
    ("build/DAY_20261203_TABLE.md", lambda p: parse_md_shot_tables(p, "2026-12-03")),
    ("build/LAST100_BEST_BY_CASE.md", parse_last100),
    ("build/v2211_audit/PLATFORM_LEDGER_1202.md", parse_md_shot_tables),
    ("build/overnight/LEDGER_1130.md", lambda p: parse_md_shot_tables(p, "2026-11-30")),
    ("build/OVERNIGHT_SUMMARY_1203.md", parse_overnight_summary),
    ("build/HIDDEN_CASES_PLAYBOOK.md", parse_md_shot_tables),
    ("build/POSTMORTEM_1204.md", parse_postmortem),
    ("build/VERDICTS_1204.md", parse_verdicts),
    ("build/OVERNIGHT_1204_STATUS.md", parse_cell_rows_with_mu),
    ("build/_histmin.py", parse_histmin_baseline),
]


def load_all():
    parsed = []
    for relpath, fn in PARSERS:
        p = os.path.join(ROOT, relpath)
        if not os.path.exists(p):
            print("MISSING", relpath, file=sys.stderr)
            continue
        before = len(RAW)
        fn(p)
        parsed.append((relpath, len(RAW) - before))
    return parsed


# ----------------------------------------------------------------------------
# resolve pkg / sid / time, tag probes, build final rows
# ----------------------------------------------------------------------------

PROBE_PATTERNS = [
    r"probe", r"floor", r"nullprobe", r"entryfloor", r"notexact",
    r"(?<![0-9a-z])bd1(?![0-9])", r"do[ _-]?not[ _-]?fire", r"作废",
    # same semantic class, needed because these instrument packages otherwise
    # put isolated fast cells into the historical-best table:
    r"bisect", r"ruler", r"vsprice", r"(?<![a-z])lat4(?![0-9])",
    r"csrgate", r"c4nosp", r"c4stage5", r"msfloor",
]
INVALID_PATTERNS = [r"notexact", r"c4stage5"]


def probe_tag(pkg, note):
    hay = (pkg + " " + note).lower()
    probe = any(re.search(p, hay) for p in PROBE_PATTERNS)
    invalid = any(re.search(p, hay) for p in INVALID_PATTERNS)
    if invalid:
        return " [PROBE] [INVALID]"
    if probe:
        return " [PROBE]"
    return ""


class Row(object):
    __slots__ = ("iso_utc", "iso_local", "pkg", "sid", "case", "us", "score",
                 "status", "source_file", "source_line", "probe")

    def __init__(self, iso_utc, iso_local, pkg, sid, case, us, score, status,
                 source_file, source_line, probe):
        self.iso_utc = iso_utc
        self.iso_local = iso_local
        self.pkg = pkg
        self.sid = sid
        self.case = case
        self.us = us
        self.score = score
        self.status = status
        self.source_file = source_file
        self.source_line = source_line
        self.probe = probe


def finalise(pending):
    # full sid universe / prefixes
    full_sids = set()
    sid2pkg = {}
    pkg_sids = defaultdict(list)
    sid_times = defaultdict(list)

    for r in RAW:
        if re.fullmatch(r"6[0-9a-f]{23}", r.sid):
            full_sids.add(r.sid)
    for pkg, sid, note, t, ln in pending:
        if re.fullmatch(r"6[0-9a-f]{23}", sid):
            full_sids.add(sid)
            sid2pkg.setdefault(sid, pkg)
            pkg_sids[pkg].append(sid)
            sid_times[sid].append(t)
    for r in RAW:
        if re.fullmatch(r"6[0-9a-f]{23}", r.sid):
            if r.pkg:
                sid2pkg.setdefault(r.sid, r.pkg)
                pkg_sids[r.pkg].append(r.sid)
            if r.time_raw:
                sid_times[r.sid].append(r.time_raw)

    def resolve_sid(s, pkg):
        s = clean(s).replace("…", "").replace("...", "")
        if re.fullmatch(r"6[0-9a-f]{23}", s):
            return s
        pref = re.sub(r"[^0-9a-f]", "", s)
        if len(pref) < 6:
            return s
        cands = [x for x in full_sids if x.startswith(pref)]
        if pkg:
            same = [x for x in cands if sid2pkg.get(x) == pkg]
            if len(same) == 1:
                return same[0]
        if len(cands) == 1:
            return cands[0]
        return s

    # explicit per-cell status from any source, and "all 8 Pass" per sid
    sid_case_status = {}
    sid_cases = defaultdict(set)
    for r in RAW:
        sid = resolve_sid(r.sid, r.pkg)
        if r.status in ("Pass", "WA", "RE", "Compile Error", "Skipped"):
            sid_case_status[(sid, r.case)] = r.status
        sid_cases[sid].add(r.case)
    sid_all_pass = {}
    for sid in sid_cases:
        if sid and len(sid_cases[sid]) >= 8:
            sts = [sid_case_status.get((sid, c), "") for c in range(1, 9)]
            sid_all_pass[sid] = all(x == "Pass" for x in sts)

    rows = []
    for r in RAW:
        sid = resolve_sid(r.sid, r.pkg)
        pkg = r.pkg or sid2pkg.get(sid, "")
        # Some ledgers (baseline `_histmin.py`, `OVERNIGHT_SUMMARY_1203.md`)
        # only carry a package name.  A package that was fired exactly once
        # has an unambiguous sid; map it so the row is joinable.  If a package
        # was fired more than once, take the latest firing (pending order).
        if not sid and pkg:
            ps = list(dict.fromkeys(pkg_sids.get(pkg, [])))
            if ps:
                sid = ps[-1]
        if pkg and sid and sid not in sid2pkg:
            sid2pkg[sid] = pkg
        time_raw = r.time_raw
        if not time_raw:
            cand = sid_times.get(sid, [])
            if not cand and pkg:
                for s in pkg_sids.get(pkg, []):
                    cand += sid_times.get(s, [])
            if cand:
                time_raw = cand[-1]
        utc, loc = parse_time(time_raw, r.default_date)
        status = r.status
        if status in ("", "unknown") and sid_all_pass.get(sid):
            status = "Pass"
        if status in ("", "unknown") and sid_case_status.get((sid, r.case)) == "Pass":
            status = "Pass"
        tag = probe_tag(pkg, r.note)
        status_out = (status + tag).strip()
        score_out = r.score
        if score_out:
            sm = re.search(r"[-+]?\d+(?:\.\d+)?", score_out)
            score_out = sm.group(0) if sm else ""
        rows.append(Row(utc, loc, pkg, sid, r.case, r.us, score_out,
                        status_out, r.source_file, r.source_line, tag))

    # dedupe exact duplicate rows (same source line parsed twice)
    seen = set()
    out = []
    for r in rows:
        k = (r.iso_utc, r.iso_local, r.pkg, r.sid, r.case, round(r.us, 6),
             r.score, r.status, r.source_file, r.source_line)
        if k in seen:
            continue
        seen.add(k)
        out.append(r)
    out.sort(key=lambda r: (r.iso_local == "", r.iso_local, r.pkg, r.sid,
                            r.case, r.source_file, r.source_line))
    return out, sid2pkg, pkg_sids, pending


# ----------------------------------------------------------------------------
# statistics / report helpers
# ----------------------------------------------------------------------------

def md_table(headers, rows, aligns=None):
    out = ["| " + " | ".join(headers) + " |"]
    if aligns is None:
        aligns = ["---"] * len(headers)
    out.append("|" + "|".join(aligns) + "|")
    for r in rows:
        out.append("| " + " | ".join(str(x) for x in r) + " |")
    return "\n".join(out)


def fmt_us(v):
    return "%.3f" % v


_SRC_LINE_CACHE = {}


def _src_line_text(source_file, source_line):
    key = (source_file, source_line)
    if key not in _SRC_LINE_CACHE:
        p = os.path.join(ROOT, source_file)
        txt = ""
        try:
            with io.open(p, "r", encoding="utf-8", errors="replace") as f:
                for i, line in enumerate(f, 1):
                    if i == source_line:
                        txt = line
                        break
        except OSError:
            pass
        _SRC_LINE_CACHE[key] = txt
    return _SRC_LINE_CACHE[key]


def us_precision(r):
    """Number of decimal places actually written for this reading.

    `shots_scored.tsv` stores only 2 decimals while `PLATFORM_LEDGER_1202.md`
    stores 3 for the *same* shot.  A 2-decimal transcription must not win a
    "best µs" table just because rounding moved the value down.  We recover
    the precision from the source line and prefer the finest transcription.
    """
    line = _src_line_text(r.source_file, r.source_line)
    best = None
    for tok in re.findall(r"(?<![\w.])(\d+(?:\.\d+)?)(?![\w.])", line):
        try:
            v = float(tok)
        except ValueError:
            continue
        if abs(v - r.us) <= 0.01:
            dec = len(tok.split(".")[1]) if "." in tok else 0
            if best is None or dec > best:
                best = dec
    return best if best is not None else 2


def median_cells(rows):
    d = defaultdict(list)
    for r in rows:
        d[r.case].append(r)
    out = {}
    for c, rs in d.items():
        finest = max(us_precision(r) for r in rs)
        vals = [r.us for r in rs if us_precision(r) == finest]
        out[c] = statistics.median(vals)
    return out


# ----------------------------------------------------------------------------
# main
# ----------------------------------------------------------------------------

def main():
    pending_path = os.path.join(ROOT, "build", "shots_pending.tsv")
    pending = read_pending(pending_path)

    parsed = load_all()
    rows, sid2pkg, pkg_sids, pending = finalise(pending)

    # ---- validity sets -----------------------------------------------------
    def is_probe(r):
        return "[PROBE]" in r.status or "[INVALID]" in r.status

    valid = [r for r in rows if r.status.startswith("Pass") and not is_probe(r)]

    # per (sid, case) median reading among valid rows (for A/A)
    shot_rows = defaultdict(list)
    for r in valid:
        shot_rows[r.sid].append(r)
    shot_cells = {sid: median_cells(rs) for sid, rs in shot_rows.items()}
    shot_pkg = {sid: rs[0].pkg for sid, rs in shot_rows.items()}
    shot_time = {}
    for sid, rs in shot_rows.items():
        times = [r.iso_local for r in rs if r.iso_local]
        shot_time[sid] = max(times) if times else ""

    # per-case best / top5 (distinct sid)
    per_case = defaultdict(list)
    for r in valid:
        v = shot_cells.get(r.sid, {}).get(r.case)
        if v is None:
            continue
        rec = type("Cell", (), {})()
        rec.us = v
        rec.pkg = r.pkg
        rec.sid = r.sid
        rec.case = r.case
        rec.iso_local = r.iso_local
        per_case[r.case].append(rec)
    top5 = {}
    for c in range(1, 9):
        best_by_sid = {}
        for r in per_case[c]:
            cur = best_by_sid.get(r.sid)
            if cur is None or r.us < cur.us:
                best_by_sid[r.sid] = r
        ranked = sorted(best_by_sid.values(), key=lambda r: r.us)
        top5[c] = ranked[:5]

    # ---- source inventory --------------------------------------------------
    by_source = defaultdict(list)
    for r in rows:
        by_source[r.source_file].append(r)

    pair_vals = defaultdict(list)
    for r in rows:
        pair_vals[(r.sid, r.case)].append(r.us)
    conflict_pairs_all = {k for k, vs in pair_vals.items()
                          if len({round(v, 3) for v in vs}) > 1}
    # A 2-decimal transcription of the same reading (e.g. 6.82 vs 6.824)
    # is not a substantive conflict.  Keep both rows, but report the material
    # ones (spread > 0.02 µs) separately.
    conflict_pairs = {k for k in conflict_pairs_all
                      if max(pair_vals[k]) - min(pair_vals[k]) > 0.02}

    inv = []
    for relpath, nparsed in parsed:
        rs = by_source.get(relpath, [])
        sids = {r.sid for r in rs}
        times = [r.iso_local for r in rs if r.iso_local]
        span = "%s → %s" % (min(times), max(times)) if times else "—"
        cases_per_sid = defaultdict(set)
        for r in rs:
            cases_per_sid[r.sid].add(r.case)
        maxcases = max((len(v) for v in cases_per_sid.values()), default=0)
        arr = "Y" if maxcases >= 8 else ("partial(%d)" % maxcases if maxcases else "N")
        conf = len({(r.sid, r.case) for r in rs if (r.sid, r.case) in conflict_pairs})
        inv.append((relpath, len(rs), len(sids), span, arr, conf))

    # ---- §2 best -----------------------------------------------------------
    best = {c: top5[c][0] for c in range(1, 9) if top5[c]}

    # ---- §3 baseline -------------------------------------------------------
    baseline = {
        1: 7.610, 2: 7.053, 3: 67.948, 4: 420.812,
        5: 197.771, 6: 183.340, 7: 7.217, 8: 7.377,
    }
    baseline_pkg = "v2401-c3grid"
    baseline_sid = "6b123a2b85ad43bbe0ae2ecd"

    # ---- §4 A/A ------------------------------------------------------------
    def delta_row(a_sid, b_sid):
        a = shot_cells.get(a_sid, {})
        b = shot_cells.get(b_sid, {})
        ds = {}
        for c in range(1, 9):
            if c in a and c in b:
                ds[c] = b[c] - a[c]
        return ds

    def minutes_between(a_sid, b_sid):
        ta = shot_time.get(a_sid, "")
        tb = shot_time.get(b_sid, "")
        if not ta or not tb:
            return None
        try:
            da = datetime.strptime(ta, "%Y-%m-%d %H:%M")
            db = datetime.strptime(tb, "%Y-%m-%d %H:%M")
        except ValueError:
            return None
        return abs((db - da).total_seconds()) / 60.0

    def fmt_interval(m):
        if m is None:
            return "—"
        if m < 180:
            return "%d min" % round(m)
        if m < 2880:
            return "%.1f h" % (m / 60.0)
        return "%.1f d" % (m / 1440.0)

    def pair_line(label, a_sid, b_sid):
        ds = delta_row(a_sid, b_sid)
        vals = ["%+.3f" % ds[c] if c in ds else "—" for c in range(1, 9)]
        if ds:
            mean_abs = sum(abs(v) for v in ds.values()) / len(ds)
            max_abs = max(abs(v) for v in ds.values())
        else:
            mean_abs = max_abs = 0
        return ([label, fmt_interval(minutes_between(a_sid, b_sid))] + vals
                + ["%.3f" % mean_abs, "%.3f" % max_abs])

    # known A/A and lineage pairs (sids are full and verifiable in the TSV)
    aa_pairs = []
    for pkg in sorted(pkg_sids):
        if not pkg:
            continue
        sids = []
        for s in pkg_sids[pkg]:
            if s in shot_cells and s not in sids:
                sids.append(s)
        if len(sids) < 2:
            continue
        sids.sort(key=lambda s: shot_time.get(s, ""))
        for a, b in zip(sids, sids[1:]):
            aa_pairs.append((pkg + " (same pkg)", a, b))

    # explicit lineage pairs that cross package names
    explicit = [
        ("v2202 12-02 → v2202 12-04 (0-line A/A)",
         "6b0fd26a85ad43bbe02bc0ab", "6b11a4da85ad43bbe0bbc511"),
        ("v2202 12-02 → v2323-v2202-best",
         "6b0fd26a85ad43bbe02bc0ab", "6b11060585ad43bbe0723c3c"),
        ("v2189 #1 → #2 (same code, 13 min)",
         "6b0fa8eb85ad43bbe08f3a86", "6b0fabee85ad43bbe09b08e9"),
        ("v2310 03:49 → 03:53 (same pkg, 4 min)",
         "6b10e6cf85ad43bbe0fdb1fa", "6b10e79e85ad43bbe0007567"),
    ]

    # aggregate same-package consecutive pairs.  Only short intervals (<=30 min)
    # are used as a window-noise estimator: over hours/days the code itself
    # changes, so those deltas are capability changes, not window noise.
    agg = defaultdict(list)
    for _, a, b in aa_pairs:
        m = minutes_between(a, b)
        ds = delta_row(a, b)
        if m is None or m > 30 or len(ds) < 8:
            continue
        for c, v in ds.items():
            agg[c].append(v)

    # ---- §5 data integrity -------------------------------------------------
    score_by_sid = defaultdict(set)
    score_src = defaultdict(list)
    for r in rows:
        if r.score and num(r.score) is not None:
            score_by_sid[r.sid].add("%.2f" % num(r.score))
            score_src[r.sid].append((r.source_file, "%.2f" % num(r.score)))
    score_conflicts = [(sid, sorted(vs), score_src[sid])
                       for sid, vs in score_by_sid.items() if len(vs) > 1]
    score_conflicts.sort(key=lambda x: (-len(x[1]), x[0]))

    cases_by_sid = defaultdict(set)
    for r in rows:
        cases_by_sid[r.sid].add(r.case)
    missing_cells = [(sid, sorted(score_by_sid[sid]), len(cases_by_sid[sid]))
                     for sid in score_by_sid if len(cases_by_sid[sid]) < 8]

    src_per_pair = defaultdict(set)
    for r in rows:
        src_per_pair[(r.sid, r.case)].add(r.source_file)
    single_source = [k for k, v in src_per_pair.items() if len(v) == 1]

    # packages under ops/radius that never appear in shots_pending
    opsdir = os.path.join(ROOT, "ops", "radius")
    all_pkgs = sorted([d for d in os.listdir(opsdir)
                       if os.path.isdir(os.path.join(opsdir, d)) and is_pkg(d)]) \
        if os.path.isdir(opsdir) else []
    fired_pkgs = {p for p, s, n, t, l in pending}
    not_fired = [p for p in all_pkgs if p not in fired_pkgs]
    # packages.tsv stale `未发` flags
    pkg_tsv = os.path.join(ROOT, "build", "v2220_dropped_wins", "_scan", "packages.tsv")
    stale_unfired = []
    if os.path.exists(pkg_tsv):
        for ln, line in enumerate(read_lines(pkg_tsv), 1):
            f = line.split("\t")
            if len(f) >= 7 and f[1] in fired_pkgs and "未发" in f[6]:
                stale_unfired.append((f[1], ln))

    # time conflicts: same sid with local times > 2 min apart
    sid_times_out = defaultdict(set)
    for r in rows:
        if r.iso_local:
            sid_times_out[r.sid].add(r.iso_local)
    time_conflicts = [(sid, sorted(ts)) for sid, ts in sid_times_out.items()
                      if len(ts) > 1 and (datetime.strptime(max(ts), "%Y-%m-%d %H:%M")
                                          - datetime.strptime(min(ts), "%Y-%m-%d %H:%M")).total_seconds() > 120]

    # probe false positives (literal `probe` substring but benign package name)
    fp = sorted({r.pkg for r in rows if is_probe(r)
                 and re.search(r"(unprobe|noprobe)", r.pkg, re.I)})

    # ---- write TSV ---------------------------------------------------------
    tsv = io.StringIO()
    tsv.write("iso_utc\tiso_local\tpkg\tsid\tcase\tus\tscore\tstatus\tsource_file\tsource_line\n")
    for r in rows:
        score = ""
        if r.score and num(r.score) is not None:
            score = "%.2f" % num(r.score)
        tsv.write("\t".join([
            r.iso_utc, r.iso_local, r.pkg, r.sid, str(r.case),
            fmt_us(r.us), score, r.status, r.source_file, str(r.source_line),
        ]) + "\n")
    tsv_text = tsv.getvalue()

    with open(OUT_TSV, "w", encoding="utf-8", newline="\n") as f:
        f.write(tsv_text)

    # ---- build MD ----------------------------------------------------------
    md = []
    md.append("# LEDGER_MASTER —— 全仓发炮台账合并（逐格 µs）")
    md.append("")
    md.append("> 生成脚本：`build/ledger_merge.py`（只读既有台账，只新增本文件与 `LEDGER_MASTER.tsv`）。")
    md.append("> 一行 = 一个 `(sid, case)` 读数；**同一 `(sid, case)` 在不同台账里数值不同则全部保留**，")
    md.append("> 用 `source_file` + `source_line` 定位，不挑选、不平均、不插值。")
    md.append("> 时间统一为 `YYYY-MM-DD HH:MM`（本地 UTC+8）；原始时间串可在 `source_file:source_line` 逐字回读。")
    md.append("> `score` 列 = 该台账给的该 sid **均分**（不是逐格分）；空白 = 该台账未给均分。")
    md.append("> `us` 列 = 该行 case 的 µs 读数；`status` = 台账原文，后附 `[PROBE]` / `[INVALID]`。")
    md.append("")
    md.append("## §0 口径与总计")
    md.append("")
    md.append("- 抽出读数行：**%d**；不同 sid：**%d**；来源文件：**%d**。" %
              (len(rows), len({r.sid for r in rows}), len({r.source_file for r in rows})))
    md.append("- `(sid, case)` 冲突：原始 **%d** 对；其中实质冲突（极差 >0.02 µs）**%d** 对，其余是 2 位小数转抄。" %
              (len(conflict_pairs_all), len(conflict_pairs)))
    md.append("- `[PROBE]` 行：**%d**；`[INVALID]` 行：**%d**。" %
              (sum(1 for r in rows if "[PROBE]" in r.status),
               sum(1 for r in rows if "[INVALID]" in r.status)))
    md.append("- 判据：`score = 100/(1+ln(t/tbest)/ln1.5)`，`tbest` 是跑步机 ⇒ 本表只比 µs，不把分数当能力。")
    md.append("- 基线（§3 的 now）：`%s` / `%s` / 12-04 12:01，逐格来自 `build/_histmin.py:81`。" %
              (baseline_pkg, baseline_sid))
    md.append("")

    # §1
    md.append("## §1 台账清单（每个来源的行数 / sid 数 / 时间跨度 / 逐格数组 / 冲突）")
    md.append("")
    inv_rows = []
    for relpath, n, nsid, span, arr, conf in inv:
        inv_rows.append([relpath, n, nsid, span, arr, conf])
    md.append(md_table(
        ["来源文件", "读数行", "sid 数", "时间跨度（本地）", "逐格数组", "实质冲突 (sid,case) 数"],
        inv_rows, ["---", "---:", "---:", "---", "---", "---:"]))
    md.append("")
    md.append("**未作为逐行读数、只用于元数据或交叉核对的文件**：")
    md.append("")
    md.append(md_table(["文件", "用途 / 为什么没有逐行读数"], [
        ["`build/shots_pending.tsv`", "620+ 行发射元数据（pkg/sid/note/时间）；提供 sid→pkg/时间映射，不产生 µs 行；该文件 621 行里 **0 个空 sid**，从未发射的包另见 §5.3。"],
        ["`build/shots_pending.bak.tsv`", "同上，备份；不重复计入。"],
        ["`build/v2220_dropped_wins/_scan/records.md`", "逐格历史最低 + 包级汇总，**不是逐炮行**；仅用于 §2 交叉核对。"],
        ["`build/v2220_dropped_wins/_scan/packages.tsv`", "包元数据/`未发` 标志；用于 §5 的过期 `未发` 检查。"],
        ["`build/v2220_dropped_wins/_scan/name_join.tsv`", "包名映射，11 行；无读数。"],
        ["`build/v2220_dropped_wins/_scan/ab_vs_mainline.tsv`", "百分比 A/B，不是 µs 读数；不并入。"],
        ["`build/v2220_dropped_wins/_scan/unread.tsv`", "未读 sid 清单；用于 §5 缺口核对。"],
        ["`build/revive-numu/_shotlog_dump.tsv`", "**排除**：紧凑 `8=S`/`8=P@...` 被误写成 `c7=8.000`（真 c8 在其后），与 `ledger.csv` 冲突；保留在清单外并在 §5 说明。"],
        ["`build/v2220_dropped_wins/_scan/pkg_with_readings.tsv`", "9 行包级索引；无逐炮读数。"],
    ], ["---", "---"]))
    md.append("")
    md.append("**实质冲突最大的 `(sid, case)`（前 8 对，极差 >0.02 µs；全部行都保留在 TSV）**：")
    md.append("")
    conf_rows = []
    for (sid, case), vs in sorted(pair_vals.items(),
                                  key=lambda kv: -(max(kv[1]) - min(kv[1]))):
        uniq = sorted({round(v, 3) for v in vs})
        if len(uniq) <= 1 or (sid, case) not in conflict_pairs:
            continue
        srcs = sorted({r.source_file for r in rows if r.sid == sid and r.case == case})
        conf_rows.append([sid, "c%d" % case, " / ".join("%.3f" % v for v in uniq),
                          "%.3f" % (max(uniq) - min(uniq)), "<br>".join(srcs)])
        if len(conf_rows) >= 8:
            break
    md.append(md_table(["sid", "case", "不同 µs", "极差 µs", "来源"], conf_rows,
                       ["---", "---", "---", "---:", "---"]))
    md.append("")

    # §2
    md.append("## §2 每格历史最优（已排除 `[PROBE]` / `[INVALID]`）")
    md.append("")
    md.append("筛选条件：`status` 以 `Pass` 开头、无 `[PROBE]`/`[INVALID]`、同一 sid 取最小 µs。")
    md.append("**同炮 c1/c2 是窗口标尺**：若最优格的 c2 同时很低，说明那发撞上了好窗口，不能只读单格。")
    md.append("")
    best_rows = []
    for c in range(1, 9):
        if c not in best:
            best_rows.append(["c%d" % c, "—", "—", "—", "—", "—", "—"])
            continue
        b = best[c]
        sc = shot_cells.get(b.sid, {})
        c1 = fmt_us(sc[1]) if 1 in sc else "—"
        c2 = fmt_us(sc[2]) if 2 in sc else "—"
        best_rows.append(["c%d" % c, fmt_us(b.us), b.pkg, b.sid,
                          b.iso_local[:16], c1, c2])
    md.append(md_table(
        ["case", "best µs", "pkg", "sid", "date（本地）", "同炮 c1", "同炮 c2"],
        best_rows, ["---", "---:", "---", "---", "---", "---:", "---:"]))
    md.append("")
    md.append("**每格 top-5 候选（同 sid 去重；含第二名的差距，便于判断是否“同带”）**：")
    md.append("")
    top_rows = []
    for c in range(1, 9):
        for rank, r in enumerate(top5.get(c, []), 1):
            top_rows.append(["c%d" % c, rank, fmt_us(r.us), r.pkg, r.sid,
                             r.iso_local[:16],
                             "%.3f" % (r.us - best[c].us) if rank > 1 else "0.000"])
    md.append(md_table(
        ["case", "rank", "µs", "pkg", "sid", "date（本地）", "落后第一名 µs"],
        top_rows, ["---", "---:", "---:", "---", "---", "---", "---:"]))
    md.append("")
    # caveat for non-reproducible bests
    v2202 = "6b0fd26a85ad43bbe02bc0ab"
    if 8 in best and best[8].sid == v2202:
        md.append("> ⚠️ c8 的 `6.817` 来自 `v2202` 12-02 那一发；同一份代码 12-04 01:20 复测为 `7.114`")
        md.append("> （+0.297 µs，见 §4）⇒ **这个历史最优不可复现**，不要当成稳定能力。")
        md.append("")
    if 6 in best and best[6].pkg.startswith("v2328"):
        md.append("> c6 的 `178.420` 来自 `v2328-us4-b10`（8/8 Pass）；`v2178-c6-bisect-s2` 的")
        md.append("> `102.671` 只有 5/8、且是 c6 bisect 仪器，按 `[PROBE]` 排除，**不是产能读数**。")
        md.append("")

    # §3
    md.append("## §3 每格与「now」的差距（baseline = 12-04 12:01 `v2401-c3grid`）")
    md.append("")
    md.append("`gap = (baseline − best) / best × 100%`；正 = baseline 比历史最优慢（退步），负 = baseline 已是最优。")
    md.append("")
    gap_rows = []
    for c in range(1, 9):
        b = best.get(c)
        if not b:
            continue
        base = baseline[c]
        gap = (base - b.us) / b.us * 100.0
        mark = "退步" if base > b.us else "已最优"
        extra = ""
        if c in (1, 2, 7, 8):
            noise = {1: 0.05, 2: 0.18, 7: 0.15, 8: 0.05}[c]
            extra = "超出重复性" if abs(base - b.us) > 2 * noise else "在重复性内"
        gap_rows.append(["c%d" % c, fmt_us(base), fmt_us(b.us),
                         "%+.2f%%" % gap, "%+.3f" % (base - b.us), mark, extra])
    md.append(md_table(
        ["case", "baseline µs", "best µs", "gap", "绝对差 µs", "判定", "备注"],
        gap_rows, ["---", "---:", "---:", "---:", "---:", "---", "---"]))
    md.append("")
    n_reg = sum(1 for r in gap_rows if r[5] == "退步")
    md.append("**结论：%d/8 格为「退步」**。%s" %
              (n_reg, "当前基线没有任何一格处在历史最优；c1/c2/c3/c8 的差距最大。" if n_reg == 8
               else "逐格看，退步格见上表。"))
    md.append("")

    # §4
    md.append("## §4 同包 / 同代码 A/A 记录：真实窗口噪声")
    md.append("")
    md.append("同一 pkg（或明确同一代码）发了 ≥2 次时，逐格相减。片段间隔越短，越接近纯窗口噪声。")
    md.append("")
    aa_rows = []
    for label, a, b in explicit:
        if not a or not b or a not in shot_cells or b not in shot_cells:
            continue
        aa_rows.append(pair_line(label, a, b))
    rest_rows = []
    for label, a, b in aa_pairs:
        if any((a, b) == (x[1], x[2]) for x in explicit):
            continue
        m = minutes_between(a, b)
        rest_rows.append((m if m is not None else 1e18,
                          pair_line(label, a, b)))
    rest_rows.sort(key=lambda t: (t[0], t[1][0]))
    aa_rows += [r for _, r in rest_rows]
    md.append(md_table(
        ["A/A 对", "间隔", "c1 Δ", "c2 Δ", "c3 Δ", "c4 Δ", "c5 Δ", "c6 Δ",
         "c7 Δ", "c8 Δ", "mean|Δ|", "max|Δ|"],
        aa_rows, ["---", "---"] + ["---:"] * 8 + ["---:", "---:"]))
    md.append("")
    md.append("**同包短间隔（≤30 min）连发的逐格绝对漂移（只统计有 8 格的配对）**：")
    md.append("大于 30 min 的配对已从本汇总剔除——那期间代码本身会变，不能当窗口噪声。")
    md.append("")
    agg_rows = []
    for c in range(1, 9):
        vs = agg.get(c, [])
        if not vs:
            agg_rows.append(["c%d" % c, "—", "—", "—", "0"])
            continue
        agg_rows.append(["c%d" % c,
                         "%+.3f" % (sum(vs) / len(vs)),
                         "%.3f" % (sum(abs(v) for v in vs) / len(vs)),
                         "%.3f" % statistics.median(abs(v) for v in vs),
                         "%.3f" % max(abs(v) for v in vs),
                         str(len(vs))])
    md.append(md_table(["case", "平均有符号 Δ", "平均 |Δ|", "中位 |Δ|", "最大 |Δ|", "配对数"],
                       agg_rows, ["---", "---:", "---:", "---:", "---:", "---:"]))
    md.append("")
    md.append("> ⚠️ `v725` / `v731` / `v732` 的 c4/c5 出现 **+321.952 / +548.095 / −571.514 µs** 级差，")
    md.append("> 这不是窗口噪声，而是同一包名下的代码/输入变了（或某发走了不同分支）⇒ 噪声带看**中位 |Δ|**，")
    md.append("> 平均值只用来暴露异常。短间隔 8 格配对的中位 |Δ| 才是可用的窗口噪声量级。")
    md.append("")
    # explicit v2202 conclusion, computed
    a = shot_cells.get("6b0fd26a85ad43bbe02bc0ab", {})
    b = shot_cells.get("6b11a4da85ad43bbe0bbc511", {})
    ds = {c: b[c] - a[c] for c in range(1, 9) if c in a and c in b}
    if ds:
        pos = [c for c, v in ds.items() if v > 0]
        neg = [c for c, v in ds.items() if v < 0]
        md.append("### §4.1 `v2202-c5-cidfold` 的 0 行 A/A（12-02 16:10 vs 12-04 01:20）")
        md.append("")
        md.append("| case | 12-02 µs | 12-04 µs | Δ（后−前） |")
        md.append("|---|---:|---:|---:|")
        for c in range(1, 9):
            if c in ds:
                md.append("| c%d | %.3f | %.3f | %+.3f |" % (c, a[c], b[c], ds[c]))
        md.append("")
        md.append("**逐格结论**：8 格中 **%d 格变慢、%d 格变快**；平均有符号 Δ = **%+.3f µs**，"
                  "平均 |Δ| = **%.3f µs**，最大 |Δ| = **%.3f µs**。" %
                  (len(pos), len(neg), sum(ds.values()) / len(ds),
                   sum(abs(v) for v in ds.values()) / len(ds),
                   max(abs(v) for v in ds.values())))
        md.append("")
        md.append("**明确判断：`39.13` 是窗口/跑步机运气，不是能力。** 理由：")
        md.append("1. 同一份代码（0 行改动）两天后复测，8 格 Δ 的**符号不一致**：c3 `%+.3f` / c5 `%+.3f` 变慢，"
                  "c6 `%+.3f` / c4 `%+.3f` 变快，c1/c7/c8 小幅变慢，c2 变快。没有一致的机制方向。" %
                  (ds.get(3, 0), ds.get(5, 0), ds.get(6, 0), ds.get(4, 0)))
        md.append("2. 同一代码的分数从 `39.13` 掉到 `38.46`（−0.67），但逐格平均 Δ 只有 `%+.3f µs` ⇒ "
                  "**分数变化来自 ms 格逐格漂移（c3/c5/c6 各 1–3 µs）叠加 `tbest` 跑步机；"
                  "逐格没有单向变慢，所以不能把 39.13 当能力上限**。" %
                  (sum(ds.values()) / len(ds)))
        md.append("3. `v2323-v2202-best` 12-03 14:02 复测的 8 格（`7.350 / 6.990 / 65.289 / 415.340 / 199.711 / 187.094 / 7.077 / 7.063`）与 12-02 的差也是"
                  "**c3/c5 变慢、c4/c6 变快**的同一窗口指纹（见上表）⇒ 不是单发偶然。")
        d2189 = delta_row("6b0fa8eb85ad43bbe08f3a86",
                          "6b0fabee85ad43bbe09b08e9")
        md.append("4. `v2189` 的两次同码发射只隔 13 分钟，c4 就漂 `%+.3f µs`、c3 `%+.3f µs`（见上表）"
                  % (d2189.get(4, 0), d2189.get(3, 0)))
        md.append("   ⇒ ms 格的“几 µs”差异在同窗口内都不可当机制证据。")
        md.append("")
        md.append("**可复现的能力区间**：`v2202` 这一族在 12-03/12-04 的重复读数落在 **38.19–38.46 均分**、"
                  "µs 四格约 `6.98–7.35 / 6.99–7.10 / 7.06–7.19 / 7.06–7.11`；")
        md.append("`39.13`（以及 `shots_scored.tsv` 的 `39.38`）是单次好窗口 + 当时 `tbest` 的合成，不能当能力上限。")
        md.append("")
        md.append("> 另：`v2202` 12-02 的 c2 是 `7.097`，不是某些旧文档里 `6.570`；`6.570` 是 `v2088` 的 c2，")
        md.append("> 被误拼进 `v2202` 的“全格最优”复合数组。本表按实际 shot 行取数，故 §2 的同炮 c2 与 §4 的 Δ 都已改正。")
        md.append("")

    # §5
    md.append("## §5 数据完整性与 TODO")
    md.append("")
    md.append("### §5.1 有分数但缺逐格读数的 sid")
    md.append("")
    if missing_cells:
        mr = [[sid, " / ".join(vs), "%d/8" % n] for sid, vs, n in
              sorted(missing_cells, key=lambda x: x[0])[:15]]
        md.append(md_table(["sid", "台账分数", "已抽出格数"], mr,
                           ["---", "---", "---:"]))
    md.append("")
    md.append("- 共 **%d** 个 sid 有分数但不足 8 格；前 15 个见上表。最典型：`v2178-c6-bisect-s2`"
              % len(missing_cells))
    md.append("  只有 6 格（c7/c8 缺）且 5/8 Pass；它的 c6 `102.671` 是 c6 bisect 仪器，已按 `[PROBE]` 排除。")
    md.append("")
    md.append("### §5.2 只有一个来源的读数")
    md.append("")
    md.append("- `(sid, case)` 只有一个 `source_file` 的：**%d / %d**（%.1f%%）。" %
              (len(single_source), len(src_per_pair),
               100.0 * len(single_source) / max(1, len(src_per_pair))))
    recent_single = []
    for (sid, case), srcs in src_per_pair.items():
        if len(srcs) == 1 and sid in ("6b11a4da85ad43bbe0bbc511",
                                      "6b1196a185ad43bbe0856f71",
                                      "6b119dbd85ad43bbe0a0a730",
                                      "6b123a2b85ad43bbe0ae2ecd"):
            recent_single.append([sid, "c%d" % case, list(srcs)[0]])
    if recent_single:
        md.append("")
        md.append(md_table(["sid", "case", "唯一来源"], recent_single[:12],
                           ["---", "---", "---"]))
    md.append("- **§4 的 12-04 A/A、§3 的 baseline 都只有单一来源**（`POSTMORTEM_1204.md` / `_histmin.py:81`），")
    md.append("  没有第二个独立台账可对；这是本表最大的可复核性缺口。")
    md.append("")
    md.append("### §5.3 sid 为空的包 / 过期 `未发`")
    md.append("")
    md.append("- `ops/radius/` 下 **%d** 个包目录，`shots_pending.tsv` 里有发射记录的 **%d** 个；"
              "**%d** 个从未进入 `shots_pending`（因此台账里没有 sid；不是空 sid 的读数行）。" %
              (len(all_pkgs), len(fired_pkgs), len(not_fired)))
    if not_fired:
        md.append("- 未发示例（最新编号）：" + "、".join("`%s`" % x for x in not_fired[-10:]) + "。")
    if stale_unfired:
        md.append("- **过期 `未发` 标志 %d 个**（`packages.tsv` 写 `未发`，但 `shots_pending.tsv` 已有 sid）：" %
                  len(stale_unfired))
        md.append("  " + "、".join("`%s` (packages.tsv:%d)" % (p, l) for p, l in stale_unfired[:8]) + "。")
        md.append("  `v2401-c3grid` 的 `ops/radius/v2401-c3grid/NOTES.md` 也仍写 `未发`，但 12-04 11:57 已发")
        md.append("  （`shots_pending.tsv:620`，sid `6b123a2b85ad43bbe0ae2ecd`）⇒ **NOTES 状态过期，不能当未发证据**。")
    md.append("")
    md.append("### §5.4 分数冲突（同一 sid 不同台账的均分不同）")
    md.append("")
    sc_rows = []
    ordered_sc = []
    for x in score_conflicts:
        if x[0] == "6b0fd26a85ad43bbe02bc0ab":
            ordered_sc.insert(0, x)
        else:
            ordered_sc.append(x)
    for sid, vs, srcs in ordered_sc[:10]:
        uniq_src = []
        for s, v in srcs:
            if (s, v) not in uniq_src:
                uniq_src.append((s, v))
        sc_rows.append([sid, " / ".join(vs),
                        "<br>".join("%s: %s" % (s, v) for s, v in uniq_src[:4])])
    md.append(md_table(["sid", "不同均分", "来源（文件: 值）"], sc_rows,
                       ["---", "---", "---"]))
    md.append("")
    md.append("- 最典型：`6b0fd26a85ad43bbe02bc0ab`（v2202 12-02）在 `shots_scored.tsv:106` 记 **39.38**，")
    md.append("  在 `LAST100_BEST_BY_CASE.md:180` 记 **39.13**（`T109_LEDGER.md` §3 也引用 39.13）。两行都保留在 TSV。")
    md.append("- 另有大量“同一 sid、不同日期”的均分差（如 v2098 38.53 vs 38.01、v2090 38.53 vs 38.02），")
    md.append("  这是 `tbest` 跑步机导致的复算差，不是台账抄错；**跨日期只能比 µs，不能比分数**。")
    md.append("")
    md.append("### §5.5 已知解析/口径异常")
    md.append("")
    md.append("1. **`revive-numu/_shotlog_dump.tsv` 的 c7 `8.000` 是解析 artifact**：紧凑 `8=S` / `8=P@...`")
    md.append("   被当成 c7 数值，真正的 c8 在其后。本表**不采用**该文件，避免把假 8.000 记成读数。")
    md.append("2. **T109 §3.1 的“v2202 全格最优”是复合数组**（c2 `6.570` 来自 v2088、c3 `60.386` 来自 v2188 等），")
    md.append("   不是同一炮的 8 格。本表已按 `shots_scored.tsv:106` 的实际 shot 行取 `v2202`，")
    md.append("   并在 §4 明确写出 c2 实际为 `7.097`。")
    md.append("3. **probe 关键词的良性误伤**：%s 等包名含 `probe` 子串但并非探针；" %
              ("、".join("`%s`" % x for x in fp) if fp else "（无）"))
    md.append("   按“子串命中”规则仍标 `[PROBE]`，以免漏掉真探针；它们都不在 §2 的 top-5 里，不影响最优表。")
    md.append("   另外 `notexact`（非精确语义）与 `c4stage5`（跳过阶段 5+6）还额外标 `[INVALID]`，")
    md.append("   即使 status 是 Pass 也不得进入 §2 的最优候选。")
    md.append("4. **`v2414-c6spgate` / `v2415-armclass`** 在 12-04 11:27 / 12:27 已进入 `shots_pending.tsv`，")
    md.append("   但截至本表生成时没有任何台账含它们的逐格读数 ⇒ **不能当数据**；§3 的 now 仍用 12:01 的 v2401。")
    md.append("5. **时间冲突**：%d 个 sid 在不同台账里的本地时间相差 >2 min（多为同一发的 UTC/本地混写或补录）；" %
              len(time_conflicts))
    md.append("   本表保留每个来源的时间，不强行合并。")
    md.append("6. **2 位小数转抄**：`shots_scored.tsv` 只存 2 位小数，同一读数会与 3 位台账差 0.001–0.005 µs；")
    md.append("   本表保留全部行（TSV 不挑选），但 §2 的 best/top-5 按“最细精度”取该 sid 的读数，避免 `6.820` 压过 `6.824`。")
    md.append("7. **实质冲突 %d 对（极差 >0.02 µs）未消解**：例如 `6b0c4115…` 的 c2 在 `shotlog.tsv:464` 是 "
              "`35.830`、在 `cells.tsv:11` / `shots_scored.tsv:32` 是 `7.050`；" % len(conflict_pairs))
    md.append("   `6b043955…` 的 c1 在 `shotlog.tsv:316` 是 `30.603`、在 `cells.tsv:156` 是 `9.440`。")
    md.append("   这两类差 20–28 µs，**不是舍入**（早期 `shotlog` 的 c1/c2 与 `shots_cache` 的 c1..c8 不是同一批读数）；")
    md.append("   本表两行都保留（见 §1 冲突表），但 §2 取最小值前必须人工复核这些 sid，不能直接当产能。")
    md.append("")
    md.append("### §5.6 TODO（按重要性）")
    md.append("")
    md.append("1. **给 §2 的 top-5 / §4 的 A/A 补独立第二来源**：尤其 c8 `6.817`、c6 `178.420`、")
    md.append("   v2202 12-04 A/A、baseline 12:01 这四组；现有抄录多为同一份数据的转抄，不是独立复测。")
    md.append("2. **回捞 `v2354` / `v2357` 的原始 `GET /api/submissions/<sid>`**，")
    md.append("   确认 `POSTMORTEM §1.2` 的逐格值（这两发只有该表一个来源）。")
    md.append("3. **修正 `revive-numu/_shotlog_dump.tsv` 的 c7 artifact**（或正式废弃该文件），")
    md.append("   否则任何按该文件统计 c7 的脚本都会把 `8.000` 当读数。")
    md.append("4. **更新 `v2401-c3grid/NOTES.md` 的 `未发` 状态**，并把 12-04 12:01 的 8 格 baseline")
    md.append("   从 `_histmin.py:81` 搬进正式台账（现在它只存在于一个脚本常量里）。")
    md.append("5. **统一 `score` 口径**：同一 sid 在 `shots_scored` 与 `LAST100/T109` 的 39.38 vs 39.13")
    md.append("   必须标注各自 `tbest` 快照；否则跨文件比分数必错。")

    md_text = "\n".join(md) + "\n"
    with open(OUT_MD, "w", encoding="utf-8", newline="\n") as f:
        f.write(md_text)

    # ---- self checks -------------------------------------------------------
    for p in (OUT_TSV, OUT_MD):
        b = open(p, "rb").read()
        assert not b.startswith(b"\xef\xbb\xbf"), "BOM in " + p
        assert b"\r\n" not in b, "CRLF in " + p
        assert b"\xef\xbf\xbd" not in b, "U+FFFD in " + p
    tlines = tsv_text.splitlines()
    assert tlines[0] == ("iso_utc\tiso_local\tpkg\tsid\tcase\tus\tscore\tstatus"
                         "\tsource_file\tsource_line")
    for line in tlines[1:]:
        assert len(line.split("\t")) == 10, line
    assert len(baseline) == 8

    # ---- report ------------------------------------------------------------
    print("rows=%d sids=%d sources=%d conflicts=%d probes=%d invalid=%d" % (
        len(rows), len({r.sid for r in rows}), len({r.source_file for r in rows}),
        len(conflict_pairs),
        sum(1 for r in rows if "[PROBE]" in r.status),
        sum(1 for r in rows if "[INVALID]" in r.status)))
    print("TSV %d bytes %d lines" % (os.path.getsize(OUT_TSV), len(tsv_text.splitlines())))
    print("MD  %d bytes %d lines" % (os.path.getsize(OUT_MD), len(md_text.splitlines())))
    print("TSV md5", hashlib.md5(open(OUT_TSV, "rb").read()).hexdigest())
    print("MD  md5", hashlib.md5(open(OUT_MD, "rb").read()).hexdigest())
    print("BEST")
    for c in range(1, 9):
        b = best.get(c)
        if b:
            print(" c%d %.3f %s %s %s" % (c, b.us, b.pkg, b.sid, b.iso_local))
    print("V2202 AA")
    va = shot_cells.get("6b0fd26a85ad43bbe02bc0ab", {})
    vb = shot_cells.get("6b11a4da85ad43bbe0bbc511", {})
    for c in range(1, 9):
        if c in va and c in vb:
            print(" c%d %.3f -> %.3f  %+.3f" % (c, va[c], vb[c], vb[c] - va[c]))


if __name__ == "__main__":
    main()
