# -*- coding: utf-8 -*-
"""最近 100 发 8/8 Pass 的逐格 Top-3 扫描（只读平台 GET，严禁提交）。

用法：
    python -X utf8 -B build/scan_last100_best.py                # 扫最近 100 个 sid
    python -X utf8 -B build/scan_last100_best.py --n 200        # 扫最近 200 个
    python -X utf8 -B build/scan_last100_best.py --refresh      # 忽略缓存重拉
    python -X utf8 -B build/scan_last100_best.py --md           # 只重写 md（用缓存）

产出：build/LAST100_BEST_BY_CASE.md ；缓存：build/last100_cache.json

纪律：
  · 只发 GET /api/submissions/<sid>，不发 POST（不提交、不占额度）。
  · 只统计 8/8 Pass 的发；任一格非 Pass / precision<1.0 / time<=0 整发丢弃。
  · 分数一律「衍生」= 100/(1+ln(t/tbest)/ln1.5)，tbest 用**同一次回传里**的 best_time。
  · 基准包 = v2265-c5-postS-ign（可 --base 改）。
"""
import io, json, math, os, sys, time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.stdout.reconfigure(encoding="utf-8")

LN15 = math.log(1.5)
PENDING = os.path.join(ROOT, "build", "shots_pending.tsv")
SHOTLOG = os.path.join(ROOT, "build", "shotlog.tsv")
CACHE = os.path.join(ROOT, "build", "last100_cache.json")
OUTMD = os.path.join(ROOT, "build", "LAST100_BEST_BY_CASE.md")
BASE_PKG = "v2265-c5-postS-ign"

# 用于"与基线包的核心代码差异"的机制词表（机械计数，不是语义判定）
TOKENS = [
    "RadiusSmallDirect", "RadiusQueryCells", "RadiusGridScan", "RadiusRunRangeBlocked",
    "RadiusCellXBandExact", "RadiusFlatIdx2", "RadiusUbDirect", "RadiusTile4Scan",
    "RadiusScanQuery", "RadiusRunSegVec", "RadiusCellExact", "RadiusCellRows",
    "MrgSort", "Sort32", "GatherMask", "perCore", "o0tie", "isLast", "wide_axis",
    "Flat", "segGate", "qblk", "GRID_QMAX", "block_dim", "SMALL_US", "USE_CSR",
]


# ---------------------------------------------------------------- 台账
def load_pending():
    """-> [(name, sid, note, ts)]，按文件顺序 = 时间顺序。"""
    rows = []
    with io.open(PENDING, encoding="utf-8", errors="replace") as f:
        for raw in f:
            line = raw.rstrip("\r\n")
            if not line.strip() or line.startswith("#"):
                continue
            f4 = line.split("\t")
            while len(f4) < 4:
                f4.append("")
            rows.append((f4[0].strip(), f4[1].strip(), f4[2].strip(), f4[3].strip()))
    return rows


def load_shotlog_sids():
    """shotlog 末端的 (name, sid, ts)，用于补齐 pending 里没有的最近发。"""
    out = []
    if not os.path.exists(SHOTLOG):
        return out
    with io.open(SHOTLOG, encoding="utf-8", errors="replace") as f:
        for raw in f:
            line = raw.rstrip("\r\n")
            if not line.strip() or line.startswith("#"):
                continue
            for tok in line.split("\t"):
                tok = tok.strip()
                if tok.startswith("6b0") and len(tok) == 26:
                    out.append(("", tok, "", ""))
    return out


# ---------------------------------------------------------------- 平台
def fetch(sid, retries=2):
    import cannjudge as cj
    for k in range(retries + 1):
        try:
            dd = cj.request("GET", "/api/submissions/%s" % sid)
            return dd.get("data", dd) if isinstance(dd, dict) else None
        except BaseException as e:                      # noqa: BLE001
            if k == retries:
                return {"__error__": "%s: %s" % (type(e).__name__, e)}
            time.sleep(0.8 * (k + 1))
    return None


def cells_of(dd):
    """-> (8 个 µs, 8 个 best_time) 或 None（不是 8/8 Pass）。"""
    if not isinstance(dd, dict) or "__error__" in dd:
        return None
    res = dd.get("result") or []
    if len(res) < 8:
        return None
    us, tb = [], []
    for it in res[:8]:
        st = str(it.get("testcase_status") or "").lower()
        t = float(it.get("time") or 0.0)
        b = float(it.get("best_time") or 0.0)
        prec = it.get("precision_ratio")
        try:
            prec = float(prec)
        except (TypeError, ValueError):
            prec = 0.0
        passed = ("pass" in st or "accept" in st or st in ("1", "ac")) and t > 0
        if not passed or (0.0 < prec < 1.0):
            return None
        us.append(t)
        tb.append(b)
    return us, tb


def derived(us, tb):
    s = [100.0 / (1.0 + math.log(us[i] / tb[i]) / LN15) for i in range(8) if tb[i] > 0]
    return sum(s) / len(s) if s else 0.0


# ---------------------------------------------------------------- 本地包
def pkg_stats(pkg):
    k = os.path.join(ROOT, "ops", "radius", pkg, "op_kernel", "radius.cpp")
    if not os.path.exists(k):
        return None
    b = open(k, "rb").read()
    t = b.decode("utf-8", "replace")
    nosp = t.replace(" ", "")
    cnt = {}
    for tok in TOKENS:
        cnt[tok] = nosp.count(tok.replace(" ", "")) if " " in tok else t.count(tok)
    one = ""
    nf = os.path.join(ROOT, "ops", "radius", pkg, "NOTES.md")
    if os.path.exists(nf):
        lines = io.open(nf, encoding="utf-8", errors="replace").read().split("\n")
        for i, l in enumerate(lines):
            if "唯一变量" in l:
                for j in range(i + 1, min(i + 6, len(lines))):
                    s = lines[j].strip().strip("|").strip()
                    if len(s) > 20 and not s.startswith("#"):
                        one = s
                        break
                break
        if not one:
            for l in lines[:12]:
                s = l.strip().lstrip("#").strip()
                if len(s) > 20:
                    one = s
                    break
    return {"kb": len(b) // 1024, "lines": t.count("\n"), "cnt": cnt, "one": one[:300]}


def main():
    argv = sys.argv[1:]
    n = 100
    if "--n" in argv:
        n = int(argv[argv.index("--n") + 1])
    refresh = "--refresh" in argv
    base = argv[argv.index("--base") + 1] if "--base" in argv else BASE_PKG

    pend = load_pending()
    seen = set()
    picks = []
    for name, sid, note, ts in pend:
        if not sid or sid in seen:
            continue
        seen.add(sid)
        picks.append({"name": name, "sid": sid, "ts": ts, "note": note})
    picks = picks[-n:]                       # 台账末 n 个 = 最近 n 发
    print("台账共 %d 个 sid；本次扫最近 %d 发（%s .. %s）"
          % (len(seen), len(picks), picks[0]["ts"], picks[-1]["ts"]))

    cache = {}
    if os.path.exists(CACHE) and not refresh:
        try:
            cache = json.load(io.open(CACHE, encoding="utf-8"))
        except Exception:
            cache = {}
    todo = [p for p in picks if p["sid"] not in cache]
    print("缓存命中 %d，需拉取 %d" % (len(picks) - len(todo), len(todo)))

    if todo:
        def work(p):
            dd = fetch(p["sid"])
            c = cells_of(dd)
            rec = {"name": p["name"], "ts": p["ts"], "note": p["note"],
                   "create_time": (dd or {}).get("create_time", ""),
                   "status": (dd or {}).get("status", ""),
                   "err": (dd or {}).get("__error__", "")}
            if c:
                rec["us"], rec["tb"] = c[0], c[1]
                rec["derived"] = round(derived(*c), 3)
            cache[p["sid"]] = rec
            return p["sid"], bool(c)
        with ThreadPoolExecutor(max_workers=12) as ex:
            futs = [ex.submit(work, p) for p in todo]
            done = 0
            for f in futs:
                done += 1
                try:
                    f.result()
                except BaseException:
                    pass
                if done % 20 == 0:
                    print("  ...%d/%d" % (done, len(todo)))
        io.open(CACHE, "w", encoding="utf-8", newline="\n").write(
            json.dumps(cache, ensure_ascii=False, indent=1))

    ok = [dict(sid=k, **v) for k, v in cache.items()
          if v.get("us") and len(v["us"]) == 8 and k in {p["sid"] for p in picks}]
    ok.sort(key=lambda r: r.get("create_time") or r.get("ts") or "")
    print("最近 %d 发中 8/8 Pass 且有八格读数 = %d" % (len(picks), len(ok)))

    base_st = pkg_stats(base)
    top = {}
    for i in range(8):
        c = sorted([(r["us"][i], r) for r in ok], key=lambda x: x[0])
        top[i] = c[:3]

    # ---- Markdown
    L = []
    A = L.append
    A("# 最近 %d 发（8/8 Pass）逐格 Top-3 —— c1~c8 历史最快" % len(picks))
    A("")
    A("> 生成：`python -X utf8 -B build/scan_last100_best.py`　基准包：`%s`" % base)
    A("> 覆盖：`build/shots_pending.tsv` 末 %d 个 sid（%s .. %s）"
      % (len(picks), picks[0]["ts"], picks[-1]["ts"]))
    A("> **只统计 8/8 Pass**（八格全 Pass、`precision_ratio` 全 ≥1.0、`time>0`）；"
      "分数为**衍生**：`100/(1+ln(t/tbest)/ln1.5)`，`tbest` 取自同一次回传的 `best_time`。")
    A("> 数据源：`GET /api/submissions/<sid>`（只读，**未提交任何东西**）。")
    A("")
    A("## 0. 一眼结论")
    A("")
    A("| 格 | 最快 µs | 包 | sid | 提交时间 | 衍生均分 |")
    A("|---|---|---|---|---|---|")
    for i in range(8):
        if top[i]:
            v, r = top[i][0]
            A("| c%d | **%.3f** | `%s` | `%s` | %s | %.2f |"
              % (i + 1, v, r["name"] or "?", r["sid"], r["create_time"] or r["ts"],
                 r.get("derived", 0.0)))
    A("")
    A("## 1. 逐格 Top-3（最近 %d 发内）" % len(picks))
    A("")
    for i in range(8):
        A("### c%d" % (i + 1))
        A("")
        A("| # | µs | 包 | sid | 提交时间 | 衍生均分 |")
        A("|---|---|---|---|---|---|")
        for j, (v, r) in enumerate(top[i], 1):
            A("| %d | **%.3f** | `%s` | `%s` | %s | %.2f |"
              % (j, v, r["name"] or "?", r["sid"], r["create_time"] or r["ts"],
                 r.get("derived", 0.0)))
        if len(top[i]) > 1:
            d = top[i][1][0] - top[i][0][0]
            A("")
            A("> 第 1 与第 2 差 **%.3f µs（%.2f%%）**%s"
              % (d, 100.0 * d / top[i][0][0],
                 "；**同带**（<0.5%）⇒ 不可当机制判据" if d < 0.005 * top[i][0][0] else ""))
        A("")

    A("## 2. 与基准包 `%s` 的核心代码差异" % base)
    A("")
    if base_st is None:
        A("> ⚠️ 基准包 `%s` 不在本地 `ops/radius/` 下，无法做机械 diff。" % base)
    else:
        A("> 基准包：`%s`，kernel %d KB / %d 行。" % (base, base_st["kb"], base_st["lines"]))
        A("> 差异列 = 该包 kernel 里机制词的出现次数 **减去** 基准包的次数（只显示 `Δ≠0` 的）；"
          "这是**机械计数**，用来定位差异区域，不是语义判定。")
        A("")
        A("| 包 | 赢的格 | kernel | vs 基准的机制计数差 | 该包自述的「唯一变量」|")
        A("|---|---|---|---|---|")
        pkgs = []
        for i in range(8):
            for v, r in top[i]:
                if r["name"] and r["name"] not in [p[1] for p in pkgs]:
                    pkgs.append((r["name"], r["name"]))
        for pname, _ in pkgs:
            st = pkg_stats(pname)
            wins = [("c%d" % (i + 1)) for i in range(8) for v, r in top[i] if r["name"] == pname]
            if st is None:
                A("| `%s` | %s | MISSING | — | — |" % (pname, " ".join(wins)))
                continue
            dif = []
            for tok in TOKENS:
                a, b = st["cnt"].get(tok, 0), base_st["cnt"].get(tok, 0)
                if a != b:
                    dif.append("%s %+d" % (tok, a - b))
            A("| `%s` | %s | %d→%d 行 | %s | %s |"
              % (pname, " ".join(wins), base_st["lines"], st["lines"],
                 "、".join(dif[:8]) if dif else "**无差异**",
                 (st["one"] or "—").replace("|", "/")[:160]))
        A("")

    A("## 3. 本次统计的样本（8/8 Pass，按提交时间）")
    A("")
    A("| 提交时间 | 包 | sid | 衍生均分 | c1..c8 µs |")
    A("|---|---|---|---|---|")
    for r in ok:
        A("| %s | `%s` | `%s` | %.2f | %s |"
          % (r["create_time"] or r["ts"], r["name"] or "?", r["sid"], r.get("derived", 0.0),
             " / ".join("%.3f" % x for x in r["us"])))
    A("")
    A("_只读扫描：未提交任何包、未占额度。_")

    io.open(OUTMD, "w", encoding="utf-8", newline="\n").write("\n".join(L) + "\n")

    print()
    for i in range(8):
        if top[i]:
            v, r = top[i][0]
            print("c%d %8.3f  %-30s %s  %s  均分%.2f"
                  % (i + 1, v, (r["name"] or "?")[:30], r["sid"][:8],
                     r["create_time"] or r["ts"], r.get("derived", 0.0)))
    print("\n-> %s" % OUTMD)


if __name__ == "__main__":
    main()
