# -*- coding: utf-8 -*-
"""通用点火器：先跑入口段门禁 + 34 用例门禁 -> 按台账末条算硬间隔 -> 复验 -> 提交 -> 记账。
用法: python -X utf8 -B build/fire_pkg.py <包名>
纪律：间隔只从台账末条算；睡眠后再复验一次 gap。

⚠️ 2026-12-03 23:30 用户纠正：**平台硬性间隔就是 30 min**，不许改。
   「利用率」指的是**每个 30 min 窗口都必须发、且不许浪费在给不出结论的包上**——
   发炮前 30 分钟就必须有下一个包过完门禁排队，任何空窗口都是资源浪费。
"""
import subprocess, sys, re, time, pathlib, datetime

ROOT = pathlib.Path(r"D:\cann_gcc_2026_mfg")
LEDGER = ROOT / "build" / "shots_pending.tsv"
GAP_MIN = 30.0
SLACK = 20.0

def sh(args):
    p = subprocess.run(args, cwd=str(ROOT), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "") + (p.stderr or "")

if len(sys.argv) < 2:
    print("用法: fire_pkg.py <包名>"); sys.exit(1)
FORCE_NOW = "--now" in sys.argv
args = [a for a in sys.argv[1:] if not a.startswith("--")]
PKG = args[0]
d = ROOT / "ops" / "radius" / PKG
if not d.is_dir():
    print("!! 包不存在:", d); sys.exit(1)

print("=" * 72)

#   第 0 道：**入口段**编译 + 执行。run_suite.py 只编 [CORE-BEGIN]..[CORE-END] 之间的正文，
#   入口段（radius() 全局函数，CORE-END 之后）它一个字都不编 ⇒ 放在那里面的唯一变量
#   （注入段 / if constexpr 作用域 / 路由 / SyncAll）永远是零覆盖。
#   代价实证：v980（unsigned↔float 强转）五门全绿却判题机全 8 格 Compile Error；
#             v2347-lat4 第一发 34/34 PASS 却 `use of undeclared identifier 'vcAcc'`，8 格 Skipped。
#   ⇒ 这一道**阻断式**，不过就不许发。
print("[0/3] 入口段门禁 gate_kentry.py", PKG)
rc, out = sh([sys.executable, "-X", "utf8", "-B", r"build\gate_kentry.py", PKG])
print("\n".join(out.strip().splitlines()[-8:]))
ok0 = bool(re.search(r"RESULT:\s*PASS", out, re.I))
print("GATE0 => ok=%s" % ok0)
if not ok0:
    print("!! 入口段编译/执行未过（判题机会是 Compile Error），拒绝发炮。")
    sys.exit(2)

print("[1/3] 门禁 run_suite.py", PKG)
rc, out = sh([sys.executable, "-X", "utf8", "-B",
              r"build\v2202_suite\run_suite.py", PKG])
print("\n".join(out.strip().splitlines()[-10:]))
m = re.search(r"用例\s*(\d+)\s*/\s*(\d+)\s*PASS", out)
passn, totn = (int(m.group(1)), int(m.group(2))) if m else (-1, -1)
ok = (passn == totn and totn > 0) or bool(re.search(r"RESULT:\s*PASS", out, re.I))
print("GATE => %d/%d ok=%s" % (passn, totn, ok))
if not ok:
    print("!! 门禁未过，拒绝发炮。"); sys.exit(2)

# 也跑一遍 µs 键门禁（v2325_us_tu），仅供参考，不阻断
rc2, out2 = sh([sys.executable, "-X", "utf8", "-B", r"build\v2325_us_tu.py", PKG])
last = [l for l in out2.strip().splitlines() if l.strip()][-2:]
print("[参考] µs键门禁:", " | ".join(x.strip()[:100] for x in last))

#   第 1b 道（**阻断式**）：µs 路径（`RadiusSmallDirect<DD,FP16>`）的对拍。
#   为什么必须有这一道：`build/research/2dtile/drv.cpp` L91 是
#       RadiusRunRange<DD, FP16>(a);          // 模板默认 SMALL_US = false
#   ⇒ 上面那道 run_suite.py 的 34 例**从未实例化过 `RadiusSmallDirect`**，
#   且存量 bn ∈ {1,20,40} ⇒ nq ≤ 4 / ≤ 2 / 75(被 nq>16 闸拒) ⇒ **nq ∈ [5,16] 整段零覆盖**。
#   代价实证：v2356-b8probe 把 c1 的 nq 从 4 推到 10 后判题机 WA（precision_ratio 0.879），
#             而本地 34/34 全绿 —— 那道门禁对这条路径没有任何分辨力。
#   自检（2026-12-04）：往 v2335 的 L2665 注入 `a.r2 -> a.r2 * 0.5f`（半径减半，语义必错、
#   不越界不崩），本探针报出 **16 个 (用例,bn) 与 golden 不符** ⇒ 它确实覆盖，可以当门。
#   它 --full 也覆盖 n ∈ {1024,2048} × D ∈ {2,3} × f32/f16 × k ∈ {8,32,64} × r=0 × ignSame。
print("[1b/3] µs 路径门禁 nqbug_probe.py --full", PKG)
rc3, out3 = sh([sys.executable, "-X", "utf8", "-B",
                r"build\nqbug_probe.py", PKG, "--full"])
print("\n".join(out3.strip().splitlines()[-6:]))
#   "RESULT: 全绿" 是**探针自己的通过语**（不是失败）；只有它报"不符"或编译/执行失败才算挂。
ok_us = bool(re.search(r"RESULT:\s*全绿", out3)) and not re.search(
    r"与 golden 不符|编译失败|Traceback", out3)
print("GATE1b => ok=%s" % ok_us)
if not ok_us:
    print("!! µs 路径对拍未过（判题机大概率 WA），拒绝发炮。"); sys.exit(2)

lines = [l for l in LEDGER.read_text(encoding="utf-8", errors="replace").splitlines() if l.strip()]
cols = lines[-1].split("\t")
lastpkg, lastsid, lastT = cols[0], cols[1], cols[-1].strip()
t_last = datetime.datetime.fromisoformat(lastT)
nxt = t_last + datetime.timedelta(minutes=GAP_MIN, seconds=SLACK)
now = datetime.datetime.now()
print("[2/3] 台账末条 %s @ %s | now %s | 可发 %s | 需等 %.1f 分"
      % (lastpkg, lastT, now.strftime("%H:%M:%S"), nxt.strftime("%H:%M:%S"),
         max(0.0, (nxt - now).total_seconds()) / 60.0))
if now < nxt and not FORCE_NOW:
    time.sleep((nxt - now).total_seconds())

now = datetime.datetime.now()
gap = (now - t_last).total_seconds() / 60.0
print("[3/3] 复验 gap = %.2f 分 (硬门 %.1f)" % (gap, GAP_MIN))
if gap < GAP_MIN:
    if FORCE_NOW:
        print("!! 间隔不足 %.2f 分，但用户明令 --now ⇒ 放行（本次为显式覆盖，非默认行为）" % gap)
    else:
        print("!! 间隔不足，拒绝发炮。"); sys.exit(3)

rc, out = sh([sys.executable, "-X", "utf8", "-B", r"tools\cannjudge.py",
              "submit", "--problem", "radius", "--dir", r"ops\radius\%s" % PKG])
print(out.strip()[-1800:])
mm = re.search(r'"submissionId"\s*:\s*"([0-9a-fA-F]+)"', out)
if not mm:
    print("!! 未解析到 submissionId —— 先看台账尾行，别盲目重试（可能 WinError 10060）。"); sys.exit(4)
sid = mm.group(1)
stamp = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
# 🔴 2026-12-03 修复「每次发炮台账双写」（已发生 6 次）：
#   根因不是本文件写两次，而是 **两条路径写同一个台账** ——
#   tools/cannjudge.py submit 内部已经调用过 tools/shots.py add，
#   而 shots.py cmd_add（第 257 行）自带 `if a.sid not in old` 去重；
#   本文件在它之后再无条件追加一次 ⇒ 必然双写。
#   修法：追加前先查 sid 是否已在台账里，已在就跳过（幂等）。
_txt = LEDGER.read_text(encoding="utf-8") if LEDGER.exists() else ""
if sid in _txt:
    print("[ledger] sid 已在台账（cannjudge -> shots.py add 已登记），跳过本次追加")
else:
    with LEDGER.open("a", encoding="utf-8", newline="\n") as f:
        f.write("%s\t%s\t\t%s\n" % (PKG, sid, stamp))
print("FIRE OK  %s  sid=%s  %s  gap=%.2f" % (PKG, sid, stamp, gap))
