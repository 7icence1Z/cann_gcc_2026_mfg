# -*- coding: utf-8 -*-
"""revive-ledger 解析器：build/shotlog.tsv -> build/revive-ledger/ledger.csv

只读 build/shotlog.tsv（绝不写）；只写 build/revive-ledger/ 下三个文件：
    ledger.csv           408/409 行统一成 variant,sid,time,t1..t8,status1..8,note
    shotlog.snapshot.tsv 解析时那一份字节级快照（sha256 记录在 REPORT §1，保证可复现）

用法：
    python -B build/revive-ledger/parse_ledger.py            # 解析 + 写 ledger.csv，打印质量统计
    python -B build/revive-ledger/parse_ledger.py --frozen    # 只认快照（sha 必须等于 FROZEN_SHA）
    python -B build/revive-ledger/parse_ledger.py --selftest  # 只跑断言，不写文件

台账列的语义（上游 tools/shots_verify.py 只要求 sid/case1/case2 非空，故列数是变长的）：
    7 列：# time | variant | sid | case1 | case2 | note | cases3to8        （早期大量行）
    6 列：历史上出现过三种错位写法（见 REPORT §1），一律按内容识别，不按列号
    5 列：time | variant | sid | case1(=8 格 µs 或文字) | note
早期行把逐格结果拆在三列里：
    case1 = 'Pass prec=1 56.324us' / 'WA prec=0.3875 14.527us' / 'Skipped prec=0' / 'Compile Error prec=0'
    cases3to8 = '3-7=SSSSS 8=S' / '3-7=PPPPP 8=P@13.853us' / '3-8=Skipped' / '3=34.94 4=13.25 ...'(分数,非 µs)
"""
import argparse
import csv
import hashlib
import io
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
try:                                   # Windows 控制台默认 GBK，中文/µ 会崩
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass
SRC = os.path.join(ROOT, "build", "shotlog.tsv")
OUT = os.path.join(HERE, "ledger.csv")
SNAPSHOT = os.path.join(HERE, "shotlog.snapshot.tsv")

# 解析时（2026-11-25 20:3x）读到的 build/shotlog.tsv 指纹。任务书写的是「409 行 = 1 表头 + 408」，
# 实测已多出 1 行（17:59 v1004-mix 那一发），见 REPORT §1。
FROZEN_SHA = "e03a4f3a21c8ac2687b7db94d5c03f16c2de43b0f41dea28473fe7cfe044bc0c"
FROZEN_LINES = 410          # 含表头
FROZEN_HEADER = "# time(+08:00)"
SPEC_LINES = 409           # 任务书口径

N_CASES = 8

COLS = (["variant", "sid", "time"]
        + ["t%d" % i for i in range(1, N_CASES + 1)]
        + ["status%d" % i for i in range(1, N_CASES + 1)]
        + ["verdict", "n_t", "note", "line_no", "st_inferred", "cells_src", "parse_warn"])


VERDICTS = [("Compile Error", r"Compile Error|编译失败|编不过"),
            ("Runtime Error", r"Runtime Error|\bRE\b|RunTime"),
            ("Wrong Answer", r"Wrong Answer|\bWA\b"),
            ("Pass", r"8/8\s*Pass|8\s*/\s*8")]


def status_verdict(st, n_t):
    """判词**只认平台状态列**（note 里的 WA/RE 常是在讨论历史，不可靠）。"""
    if "Compile Error" in st:
        return "Compile Error"
    if "Wrong Answer" in st:
        return "Wrong Answer"
    if "Runtime Error" in st:
        return "Runtime Error"
    if "TLE" in st:
        return "TLE"
    if n_t == 8 and all(x == "Pass" for x in st):
        return "Pass"
    return ""

# ---------------------------------------------------------------- token layer
SEP = re.compile(r"[、,，/|]+")
NUM = r"-?\d+(?:\.\d+)?"
NUMTOK = re.compile(r"^(%s)\s*(?:u?s|µs)?$" % NUM)

STATUS_ALIAS = {
    "pass": "Pass", "p": "Pass", "s": "Skipped", "skip": "Skipped",
    "skipped": "Skipped", "wa": "Wrong Answer", "w": "Wrong Answer",
    "wrong answer": "Wrong Answer", "re": "Runtime Error", "r": "Runtime Error",
    "runtime error": "Runtime Error", "tle": "TLE", "t": "TLE",
    "run": "Running", "running": "Running", "compile error": "Compile Error",
    "c": "Compile Error",
}

TOK_RULES = [
    # 2008.163(WA)
    (re.compile(r"^(%s)\s*\(\s*(WA|RE|Wrong Answer|Runtime Error)\s*\)$" % NUM, re.I), "num_paren_status"),
    # 680.677WA
    (re.compile(r"^(%s)\s*(WA|RE|SKIP|S|TLE|RUN)\s*$" % NUM, re.I), "num_status"),
    # WA(0.181) 169.646   /  WA(0.0064)
    (re.compile(r"^(WA|RE|Wrong Answer|Runtime Error)\s*\(\s*([\d.]+)?\s*\)\s*((?:%s))?$" % NUM, re.I), "status_paren_status_num"),
    # P@13.853us / W0.9565 / S
    (re.compile(r"^([PWSRT])\s*([\d.]*)\s*(?:@\s*(%s)\s*(?:u?s|µs)?)?$" % NUM), "range_letter"),
    # bare number  (可带 us)
    (re.compile(r"^(%s)\s*(?:u?s|µs)?$" % NUM), "num"),
    # bare status word
    (re.compile(r"^(Pass|Skipped|SKIP|Skip|WA|RE|TLE|Running|RUN|Wrong Answer|Runtime Error|Compile Error)$", re.I), "status"),
    # empty marker
    (re.compile(r"^[-—–]+$"), "empty"),
]


def norm_status(s):
    if s is None:
        return ""
    k = s.strip().lower()
    return STATUS_ALIAS.get(k, s.strip())


def parse_token(tok):
    """-> (time_or_None, status, kind) ; kind='junk' 表示不是合法的格记号。"""
    t = tok.strip()
    if not t:
        return None, "", "empty"
    for rx, kind in TOK_RULES:
        m = rx.match(t)
        if not m:
            continue
        if kind == "num_paren_status":
            return float(m.group(1)), norm_status(m.group(2)), "cell"
        if kind == "num_status":
            return float(m.group(1)), norm_status(m.group(2)), "cell"
        if kind == "status_paren_status_num":
            tm = m.group(3)
            return (float(tm) if tm else None), norm_status(m.group(1)), "cell"
        if kind == "range_letter":
            tm = m.group(3)
            return (float(tm) if tm else None), norm_status(m.group(1)), "cell"
        if kind == "num":
            return float(m.group(1)), "", "cell"
        if kind == "status":
            return None, norm_status(m.group(1)), "cell"
        if kind == "empty":
            return None, "", "cell"
    return None, "", "junk"


def split_cells(field):
    out = []
    for x in SEP.split(field):
        x = x.strip()
        if not x:
            continue
        m = TAILCUT.search(x)          # '…-（c4 WA prec=…，c5-c8 Skipped）' 这类尾巴剪掉
        if m:
            x = x[:m.start()].strip()
        if x:
            out.append(x)
    return out


def cell_score(field):
    """这一列有多像「8 格结果列」：优先 8 个 token，其次 token 合法率高。"""
    toks = split_cells(field)
    if not toks:
        return -1, []
    parsed = [parse_token(t) for t in toks]
    good = sum(1 for _t, _s, k in parsed if k == "cell")
    if len(toks) == N_CASES:
        return 100 + good, parsed
    return good - abs(len(toks) - N_CASES), parsed


# ------------------------------------------------------------- range strings
RANGERX = re.compile(r"^\s*(\d)\s*-\s*(\d)\s*=\s*(.+?)(?:\s+8\s*=\s*(.+))?$")
SINGLE = re.compile(r"^\s*(\d)\s*=\s*(.+?)\s*$")


def parse_range_field(field):
    """'3-7=SSSSS 8=S' / '3-7=PPPPP 8=P@13.853us' -> {cell: (t, status)} ; 非本格式返回 {}。"""
    f = field.strip()
    out = {}
    m = RANGERX.match(f)
    if m:
        lo, hi = int(m.group(1)), int(m.group(2))
        body = m.group(3)
        tail = m.group(4)
        cells = list(range(lo, hi + 1))
        if re.match(r"^\s*Skipped\s*$", body, re.I):      # '3-8=Skipped'
            for c in cells:
                out[c] = (None, "Skipped")
            if tail:
                t2, s2, k2 = parse_token(tail)
                if k2 == "cell":
                    out[8] = (t2, s2)
            return out
        # token 流：RUN / TLE / P@x us / W0.9565 / S
        pos = 0
        ci = 0
        while pos < len(body) and ci < len(cells):
            m2 = re.match(r"\s*(RUN|TLE|P|W|S|R|T)\s*([\d.]*)\s*(?:@\s*(%s)\s*(?:u?s|µs)?)?" % NUM,
                          body[pos:], re.I)
            if not m2:
                break
            tm = m2.group(3)
            st = norm_status(m2.group(1))
            out[cells[ci]] = (float(tm) if tm else None, st)
            ci += 1
            pos += m2.end()
        if tail:
            t2, s2, k2 = parse_token(tail)
            if k2 == "cell":
                out[8] = (t2, s2)
        return out
    # '3=34.94 4=13.25 ...' —— 早期另一套写法，值是**逐格分数**不是 µs ⇒ 明确丢弃
    parts = f.split()
    if len(parts) >= 5 and all(SINGLE.match(p) for p in parts):
        return {"__scores__": True}
    return {}


# --------------------------------------------------------------- row parsing
SIDRX = re.compile(r"^[0-9a-f]{24}$")
TIMERX = re.compile(r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(:\d{2})?")
# 长名必须在短名前（'Runtime Error' vs 'RE'），否则会把 Skipped 抢成第 1 格
EARLYRX = re.compile(
    r"^(Compile Error|Runtime Error|Wrong Answer|Skipped|Running|Pass|SKIP|WA|RE|TLE)\b\s*(.*)$", re.I)


def parse_early_cell(field):
    """'Pass prec=1 56.324us' -> ('Pass', 56.324) ; 'Compile Error prec=0' -> ('Compile Error', None)."""
    f = field.strip()
    m = EARLYRX.match(f)
    if not m:
        return None
    st = norm_status(m.group(1))
    rest = m.group(2)
    tm = re.search(r"(%s)\s*(?:u?s|µs)\s*$" % NUM, rest)
    return (st, float(tm.group(1)) if tm else None)


CTRL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
CELLNOTE = re.compile(r"^c(\d)\s+([\d.]+)")
TAILCUT = re.compile(r"[（；]")


def san(s):
    """把源码里的非法控制字符变成可见的 <XX>（台账里真实存在：\\a 被写成 0x07，
    AGENTS.md §7 记过这个坑：PowerShell 双引号里的反引号转义）。"""
    return CTRL.sub(lambda m: "<%02X>" % ord(m.group(0)), s)


def parse_row(line, lineno):
    f = line.split("\t")
    warn = []
    if CTRL.search(line):
        warn.append("控制字符x%d" % len(CTRL.findall(line)))
    # 1) 三要素按内容定位（台账里有一行把 sid/time 写反了，见 L359）
    time_s = variant = sid = ""
    idx_used = set()
    for i, v in enumerate(f[:4]):
        v2 = v.strip()
        if not sid and SIDRX.match(v2):
            sid = v2
            idx_used.add(i)
        elif not time_s and TIMERX.match(v2):
            time_s = v2
            idx_used.add(i)
    for i, v in enumerate(f[:4]):
        if i in idx_used:
            continue
        if not variant and re.match(r"^v\d", v.strip()):
            variant = v.strip()
            idx_used.add(i)
    if not (time_s and variant and sid):
        warn.append("三要素缺失")
        for i, v in enumerate(f[:3]):
            v2 = v.strip()
            if not time_s and TIMERX.match(v2):
                time_s = v2
            elif not variant and re.match(r"^v\d", v2):
                variant = v2
            elif not sid and SIDRX.match(v2):
                sid = v2
    payload = [(i, v) for i, v in enumerate(f) if i not in idx_used]

    t = [None] * N_CASES
    st = [""] * N_CASES
    inferred = 0
    cells_src = ""
    score_style = False
    cells_used = set()

    # 2) 找一个「8 格 µs 列」（取候选里得分最高者，容忍 2 个 '-' 之类的空格）
    best = None
    for i, v in payload:
        sc, parsed = cell_score(v)
        if sc >= 100 + 4:
            if best is None or sc > best[0]:
                best = (sc, i, v, parsed)
    if best is not None:
        _sc, i, v, parsed = best
        cells_src = "col%d" % i
        cells_used.add(i)
        for k, (tm, sm, kind) in enumerate(parsed[:N_CASES]):
            t[k] = tm
            if sm:
                st[k] = sm
            elif tm is not None:
                st[k] = "Pass"          # 8 格列表里裸数字 = Pass（见 REPORT §1 的推断说明）
                inferred += 1
            if kind == "junk":
                warn.append("cell%d非法" % (k + 1))
        if len(parsed) > N_CASES:
            warn.append("格子数>8")
    else:
        # 3) 早期格式：case1/case2 两个 'Pass prec=1 56.324us'，按出现次序绑到第 1/2 格
        early = []
        for i, v in payload:
            pe = parse_early_cell(v)
            if pe:
                early.append((i, v, pe))
            elif re.match(r"^%s\s*(?:u?s|µs)?$" % NUM, v.strip()):
                early.append((i, v, ("", float(NUMTOK.match(v.strip()).group(1)))))
        if early:
            cells_src = "early" + "".join(":col%d" % e[0] for e in early[:2])
            cells_used.update(e[0] for e in early[:2])
            for k, (i, v, (sm, tm)) in enumerate(early[:2]):
                st[k] = sm
                t[k] = tm
            if st[0] == "Compile Error":
                for k in range(len(early), N_CASES):
                    st[k] = "Compile Error"
        # 4) 区间状态列 '3-7=SSSSS 8=S' / '3=P@13.8us'
        for i, v in payload:
            if early and i in [e[0] for e in early[:2]]:
                continue
            r = parse_range_field(v)
            if not r:
                continue
            if r.get("__scores__"):
                score_style = True
                warn.append("逐格分数列(col%d)" % i)
                continue
            for c, (tm, sm) in r.items():
                if 1 <= c <= N_CASES:
                    if tm is not None:
                        t[c - 1] = tm
                    if sm:
                        st[c - 1] = sm
                    elif tm is not None and not st[c - 1]:
                        st[c - 1] = "Pass"
                        inferred += 1
            cells_src += (("+" if cells_src else "range:") + "col%d" % i)
            cells_used.add(i)
        # 5) 兜底：整行只有一个 'cN <µs>' 形态的自由文本（v819 那种）
        if all(x is None for x in t):
            for i, v in payload:
                m = CELLNOTE.match(v.strip())
                if m:
                    c = int(m.group(1))
                    if 1 <= c <= N_CASES:
                        t[c - 1] = float(m.group(2))
                        if re.search(r"Wrong Answer|WA", v):
                            st[c - 1] = "Wrong Answer"
                        elif re.search(r"Runtime Error|\bRE\b", v):
                            st[c - 1] = "Runtime Error"
                        cells_src += (("+" if cells_src else "cellnote:") + "col%d" % i)
                        cells_used.add(i)
                    break
            # 全格 Skipped 的旁证（L305 那种）
            txt = " ".join(v for _i, v in payload)
            m = re.search(r"c(\d)\s*[-–]\s*c?(\d)\s*(?:被\s*平台\s*)?Skipped", txt)
            if m:
                for c in range(int(m.group(1)), int(m.group(2)) + 1):
                    if 1 <= c <= N_CASES and not st[c - 1]:
                        st[c - 1] = "Skipped"
            elif "全格 Skipped" in txt:
                for c in range(1, N_CASES + 1):
                    if not st[c - 1]:
                        st[c - 1] = "Skipped"
    # 6) note = 剩下最长的自由文本列
    note = ""
    used = set(idx_used) | cells_used
    for i, v in payload:
        if i in used:
            continue
        if "prec=" in v or re.match(r"^(Pass|WA|RE|Skipped|Compile Error)\b", v.strip()):
            continue
        if len(v.strip()) > len(note):
            note = v.strip()
    if not note:                                     # 全是早期待解析列时，取最后一个非空
        for i, v in reversed(payload):
            if v.strip():
                note = v.strip()
                break
    n_t = sum(1 for x in t if x is not None)
    vd = status_verdict(st, n_t)
    if not vd and n_t == 0:
        for name, rx in VERDICTS:      # 无格子读数时才退回 note 判词
            if re.search(rx, note, re.I if name == "Pass" else 0):
                vd = name
                break
    if vd in ("Pass", "") and re.search(r"Wrong Answer|\bWA\b", note):
        warn.append("note说WA但格标Pass")
    return {
        "variant": variant, "sid": sid, "time": time_s,
        "t": t, "st": st, "note": san(note), "line_no": lineno,
        "n_t": n_t,
        "cells_src": cells_src, "warn": ";".join(warn),
        "score_style": score_style,
        "verdict": vd,
        "st_inferred": inferred,
    }


# ------------------------------------------------------------------- driver
def load(src):
    raw = open(src, "rb").read()
    sha = hashlib.sha256(raw).hexdigest()
    assert b"\r" not in raw, "源文件含 CR（应为纯 LF）"
    text = raw.decode("utf-8")
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines = lines[:-1]
    return raw, sha, lines


def build(src, out_path, write=True):
    raw, sha, lines = load(src)
    header = lines[0]
    assert header.startswith(FROZEN_HEADER), "表头不符: %r" % header
    rows = [parse_row(l, i + 2) for i, l in enumerate(lines[1:])]
    # ---- 断言（可重跑的自检）
    assert len(rows) >= 400, "解析行数异常: %d" % len(rows)
    for r in rows:
        assert r["variant"] and r["sid"] and r["time"], "三要素缺失 @line %d" % r["line_no"]
        assert len(r["t"]) == N_CASES and len(r["st"]) == N_CASES
        assert all(x is None or (isinstance(x, float) and x >= 0) for x in r["t"])
        for s in r["st"]:
            assert s in ("", "Pass", "Wrong Answer", "Runtime Error", "Compile Error",
                         "Skipped", "TLE", "Running"), "未知状态 %r @line %d" % (s, r["line_no"])
        for v in r["t"] + r["st"] + [r["note"]]:
            if isinstance(v, str):
                bad = [c for c in v if ord(c) < 0x20 and c not in "\t"]
                assert not bad, "非法控制字符 %r @line %d" % (bad, r["line_no"])
    if write:
        with io.open(out_path, "w", encoding="utf-8", newline="\n") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(COLS)
            for r in rows:
                w.writerow([r["variant"], r["sid"], r["time"]]
                           + [("%.3f" % x if x is not None else "") for x in r["t"]]
                           + r["st"]
                           + [r["verdict"], r["n_t"], r["note"], r["line_no"],
                              r["st_inferred"], r["cells_src"], r["warn"]])
        # 用 csv 读回来再核一遍列数/行数
        back = list(csv.reader(io.open(out_path, encoding="utf-8", newline="")))
        assert len(back[0]) == len(COLS), "列数不符"
        assert len(back) - 1 == len(rows), "写回行数不符"
        assert all(len(x) == len(COLS) for x in back), "存在列数不齐的行"
    return rows, sha, len(lines)


def stats(rows):
    n = len(rows)
    full = [r for r in rows if r["n_t"] == 8]
    none = [r for r in rows if r["n_t"] == 0]
    partial = [r for r in rows if 0 < r["n_t"] < 8]
    s = ["解析行数 %d" % n,
         "8/8 全 µs：%d（%.1f%%）" % (len(full), 100.0 * len(full) / n),
         "部分 µs：%d（%.1f%%）" % (len(partial), 100.0 * len(partial) / n),
         "零 µs ：%d（%.1f%%）" % (len(none), 100.0 * len(none) / n)]
    from collections import Counter
    c = Counter(r["n_t"] for r in rows)
    s.append("n_t 分布 %r" % dict(sorted(c.items())))
    s.append("cells_src 前缀 %r" % dict(Counter(r["cells_src"].split(":")[0].split("+")[0] for r in rows)))
    s.append("warn 非空行 %d" % sum(1 for r in rows if r["warn"]))
    s.append("verdict 分布 %r" % dict(Counter(r["verdict"] or "(空)" for r in rows)))
    s.append("状态被推断(裸数字=Pass)的格数 %d，涉及行 %d"
             % (sum(r["st_inferred"] for r in rows), sum(1 for r in rows if r["st_inferred"])))
    stc = Counter()
    for r in rows:
        for x in r["st"]:
            stc[x or "(空)"] += 1
    s.append("状态计数 %r" % dict(stc))
    return "\n".join(s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frozen", action="store_true", help="只读快照并要求 sha 命中")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--src", default=None)
    args = ap.parse_args()

    src = args.src or (SNAPSHOT if args.frozen else SRC)
    rows, sha, nlines = build(src, OUT, write=not args.selftest)
    rep = []
    rep.append("src   = %s" % src)
    rep.append("sha256= %s" % sha)
    rep.append("lines = %d (含表头)  数据行 = %d" % (nlines, nlines - 1))
    if sha == FROZEN_SHA:
        rep.append("指纹 = 与冻结快照一致（FROZEN_SHA）")
    else:
        rep.append("⚠ 指纹与 FROZEN_SHA 不一致（源文件在研究期间被追加过），行数 %d vs 冻结 %d"
                   % (nlines, FROZEN_LINES))
    rep.append("")
    rep.append(stats(rows))
    rep.append("")
    rep.append("写盘: %s" % OUT)
    txt = "\n".join(rep)
    print(txt)
    with io.open(os.path.join(HERE, "_parse_log.txt"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(txt + "\n")
    if args.frozen:
        assert sha == FROZEN_SHA, "--frozen 要求 sha 命中冻结值"
    if not args.selftest:
        # 快照（首次）：保证以后的 --frozen 可复现
        if not os.path.exists(SNAPSHOT) and os.path.abspath(src) != os.path.abspath(SNAPSHOT):
            shutil.copyfile(src, SNAPSHOT)
            print("写盘: %s（源文件字节级快照）" % SNAPSHOT)


if __name__ == "__main__":
    main()
