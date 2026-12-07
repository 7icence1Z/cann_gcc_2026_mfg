# -*- coding: utf-8 -*-
"""v2242-us4-floor 点火：先跑 34 用例门禁，再按硬 30 min 间隔提交。
纪律：间隔从 build/shots_pending.tsv 的最后一条算，不信任任何缓存。
"""
import subprocess, sys, json, re, time, pathlib, datetime

ROOT = pathlib.Path(r"D:\cann_gcc_2026_mfg")
PKG = "v2242-us4-floor"
LEDGER = ROOT / "build" / "shots_pending.tsv"
GAP_MIN = 30.0
MIN_SLACK = 20.0  # 秒，睡眠后至少再多 20 s

def sh(args, cwd=ROOT):
    p = subprocess.run(args, cwd=str(cwd), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "") + (p.stderr or "")

# ---- 1. 门禁 ----
print("=" * 70)
print("[1/3] 门禁 run_suite.py", PKG)
rc, out = sh([sys.executable, "-X", "utf8", "-B",
              r"build\v2202_suite\run_suite.py", PKG])
tail = "\n".join(out.strip().splitlines()[-14:])
print(tail)
m = re.search(r"(\d+)\s*/\s*(\d+)\s*(PASS|FAIL)", out, re.I)
passn = int(m.group(1)) if m else -1
totn = int(m.group(2)) if m else -1
ok_gate = (passn == totn and totn > 0 and "RESULT: PASS" in out.upper())
if not ok_gate and re.search(r"RESULT:\s*PASS", out, re.I):
    ok_gate = True
print("GATE => %d/%d  ok=%s" % (passn, totn, ok_gate))
if not ok_gate:
    print("!! 门禁未过，拒绝发炮。")
    sys.exit(2)

# ---- 2. 算间隔 ----
lines = [ln for ln in LEDGER.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
last = lines[-1]
cols = last.split("\t")
lastpkg, lastsid, lastT = cols[0], cols[1], cols[-1].strip()
print("[2/3] 台账末条: pkg=%s sid=%s T=%s" % (lastpkg, lastsid, lastT))
t_last = datetime.datetime.fromisoformat(lastT)
nxt = t_last + datetime.timedelta(minutes=GAP_MIN, seconds=MIN_SLACK)
now = datetime.datetime.now()
print("     now=%s  可发时刻(含20s余量)=%s  还需等 %.1f 分钟"
      % (now.strftime("%H:%M:%S"), nxt.strftime("%H:%M:%S"),
         max(0.0, (nxt - now).total_seconds()) / 60.0))
if now < nxt:
    time.sleep((nxt - now).total_seconds())

# ---- 3. 复验间隔，不达标就退出 ----
now = datetime.datetime.now()
gap = (now - t_last).total_seconds() / 60.0
print("[3/3] 复验: gap = %.2f 分钟 (硬门 %.1f)" % (gap, GAP_MIN))
if gap < GAP_MIN:
    print("!! 间隔不足，拒绝发炮。")
    sys.exit(3)

# ---- 4. 提交 ----
rc, out = sh([sys.executable, "-X", "utf8", "-B",
              r"tools\cannjudge.py", "submit", "--problem", "radius",
              "--dir", r"ops\radius\%s" % PKG])
print(out.strip()[-2500:])
mm = re.search(r'"submissionId"\s*:\s*"([0-9a-fA-F]+)"', out)
if not mm:
    print("!! 没解析到 submissionId —— 先查台账尾行，不要盲目重试（可能是 WinError 10060）。")
    sys.exit(4)
sid = mm.group(1)
print("SID =", sid)

# ---- 5. 记账 ----
stamp = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
with LEDGER.open("a", encoding="utf-8", newline="\n") as f:
    f.write("%s\t%s\t\t%s\n" % (PKG, sid, stamp))
print("已记账: %s\t%s\t\t%s  (间隔 %.2f 分钟)" % (PKG, sid, stamp, gap))
