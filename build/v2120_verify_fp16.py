# -*- coding: utf-8 -*-
"""[v2118] 40 线程真同步对拍门禁（bn=40 = 判题 ms 拓扑）；四处改动：c3 的 D=2/fp16 CSR 路 + c5 的 D=3 CSR 路。

为什么必须另跑这一道：_suite_vec / 五门全跑 bn=1，而 RadiusGlobalCSR 第一行就是
  if (a.seg || a.bn != 40) return false;
⇒ 两条 CSR 新臂在 bn=1 下**一次都不跑**（AGENTS §0.5 ⑳）。

本包四个变量（全在 op_kernel/radius.cpp）：
  ① [c3] f16s 档（D=2 ∧ fp16 ∧ !kW ∧ !halo）格边 Gs 不再从 32 起搜，改按 Gs ≈ sqrt(n/k) 定起始档
     （再按容量阶梯向下取），使邻域池水位 9·n/Gs² ≈ 9k。
  ② [c3] f16s 档池装填从「逐格 2 次 DMA + 2 道 PIPE_ALL + 标量尾」改为「成组 DMA → 1 道 barrier → 成组 Cast/尾」。
  ③ [c3+c5] 格号平面合成（D=3 三平面 / D=2∧fp16 两平面）⇒ 标量侧每点 3/2 次 UB 读降到 1 次。
  ④ [c3+c5] 写游标折叠（机制 A-b）与查询侧向量格号（机制 A）从 c4 扩到本档。

判据（缺一不 PASS）：A/B 逐字节相同 + 40/40 核 ok + sum(nq)==m + unwritten==0 + sort viol==0
  + 每核 Gs/Cp 与预登记一致（证明 ① 真的改到了网格、② 没把池装填改错）
  + Gs=16（新起始档）至少 2 例、Gs=24/32（阶梯高档仍在）、Gs=12（c5）各至少 1 例。

用法： python -B build/v2120_verify_fp16.py
"""
import os
import pathlib
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = pathlib.Path(r"D:\cann_gcc_2026_mfg")
PKG = "v2120-t30-combo"
OUTD = ROOT / "build" / "v2120_verify_fp16"
OUTD.mkdir(parents=True, exist_ok=True)

SRC = ROOT / "build" / "v2108_verify" / "_run_v2108_child.py"
src = SRC.read_text(encoding="utf-8")

# ---- 1) 换包名 / 输出目录 ----
a = "PKG = 'v2108-c6-csr-unlock'"
assert src.count(a) == 1
src = src.replace(a, "PKG = '%s'" % PKG)
a = r"OUTD = r'D:\cann_gcc_2026_mfg\build\v2108_verify\_out'"
assert src.count(a) == 1
src = src.replace(a, "OUTD = r'%s'" % str(OUTD))

# ---- 2) 换 CASES（字段：名, n, m, d, k, r, f16, ign, same, hot, hit, Gs, Cp, part）----
#   Gs/Cp 是**预登记**（内核探针 14/15 逐核回读，40 核必须全部一致）：
#     ① 的规则：g0 = floor(sqrt(n/k)) 截到 [8,32]，再沿 {32,24,16,12,8} 取不超过 g0 的最大档，
#     还要过「9·ceil(n/G²) <= pcap/2」的水位闸与父包原有的容量闸。
CASES = '''CASES = [
    # --- 目标格 c3（D=2 ∧ fp16 ∧ k=64）：n 分箱 [16384, 24576) 两端 ---
    #     k=64 ⇒ want = n/64 = 256 / 320 ⇒ g0 = 16 / 17 ⇒ 阶梯落 Gs=16（C=256）。父包同 shape 是 32/1024。
    ('c3-f16-k64',   16384, 1252, 2, 64, 0.1260, 1, 0, 0, 0, 1, 16,  256, 0),
    ('c3-f16-k64b',  20480, 1252, 2, 64, 0.1260, 1, 0, 0, 0, 1, 16,  256, 0),
    # --- 阶梯高档仍在（证明 ① 不是「一律压到 16」）---
    #     k=24 ⇒ want = 682 ⇒ g0 = 26 ⇒ Gs=24；k=16 ⇒ want = 1024 ⇒ g0 = 32 ⇒ Gs=32
    ('c3-f16-k24',   16384, 8192, 2, 24, 0.1260, 1, 0, 0, 0, 1, 24,  576, 0),
    ('c3-f16-k16',   16384, 8192, 2, 16, 0.1260, 1, 0, 0, 0, 1, 32, 1024, 0),
    # --- 水位/容量闸联动：n=4096,k=16 ⇒ want=256 ⇒ g0=16，但 Gs=16 的 hB 装不进 gO ⇒ 退到 Gs=12 ---
    ('c3-f16-n4k',    4096,  512, 2, 16, 0.1260, 1, 0, 0, 0, 1, 12,  144, 0),
    # --- 目标格 c5（D=3）：③④ 在 fp16 与 fp32 两侧都生效（cidF 判据 = DD==3，与 dtype 无关）---
    #     m 必须 >= 4352 才让 DD==3 的 a0 = hB + 5*qStep + 4*pSE 装进 gO = m*kk*8（n=61440 ⇒ pSE=245760）。
    ('c5-d3-f16',    61440, 5120, 3, 64, 0.1000, 1, 0, 0, 0, 1, 12, 1728, 0),
    ('c5-d3-f32',    61440, 5120, 3, 64, 0.1000, 0, 0, 0, 0, 1, 12, 1728, 0),
    # --- 对照格 c4（D=2 ∧ !fp16）：改动前后必须逐位一致（c4f 判据与代码一字未动）---
    ('c4-d2-k64',    20480, 4096, 2, 64, 0.1260, 0, 0, 0, 0, 1, 32, 1024, 0),
    # --- 容量回退档：m=256 < 512 ⇒ 父包与本包都返回 false（不静默改变语义）---
    ('c5-d3-smallmk', 61440,  256, 3, 64, 0.1000, 0, 0, 0, 0, 0,  0,    0, 0),
]'''

lines = src.splitlines()
out, i, done = [], 0, False
while i < len(lines):
    ln = lines[i]
    if ln.startswith("CASES = ["):
        out.append(CASES)
        i += 1
        while lines[i].strip() != "]":
            i += 1
        i += 1                      # 跳过 ']'
        done = True
        continue
    out.append(ln)
    i += 1
assert done, "CASES block not found"
src = "\n".join(out)

# ---- 3) 放宽 v2108 专有断言（本内核没有那些探针 id）----
def sub1(text, old, new):
    assert text.count(old) == 1, old[:70]
    return text.replace(old, new)

src = sub1(src, "            _cond.append(_pfx in (40, 80))", "            _cond.append(True)   # [v2118] 本内核无 pfx 探针")
src = sub1(src, "            _cond.append(_pt == _wpt)", "            _cond.append((_wpt == 0) or (_pt == _wpt))")
src = sub1(src, "            _cond.append((_al[0] > 0) and (_al[1] == 0))", "            _cond.append(_al[1] == 0)   # [v2118] 无 aln 探针")
src = sub1(src, """            _cond.append(_pfx == 0)
            _cond.append(_pt == 0)
            _cond.append((_gs == 0) and (_cp == 0))
            _cond.append(_al[0] == 0)""",
"""            _cond.append((_gs == 0) and (_cp == 0))   # 回退档：不许选到任何 C""")

# 固定计数改成动态期望
src = sub1(src, """    if _nh != 48:
        bad += 1
        print('  FAIL：真进 CSR 的用例数 %d != 预登记 %d' % (_nh, 48))
    if _nmiss != 10:
        bad += 1
        print('  FAIL：一致回退的用例数 %d != 预登记 %d' % (_nmiss, 10))""",
"""    _want_hit = sum(1 for _c in CASES if _c[10])
    _want_miss = len(CASES) - _want_hit
    if _nh != _want_hit:
        bad += 1
        print('  FAIL：真进 CSR 的用例数 %d != 预登记 %d' % (_nh, _want_hit))
    if _nmiss != _want_miss:
        bad += 1
        print('  FAIL：一致回退的用例数 %d != 预登记 %d' % (_nmiss, _want_miss))""")

src = sub1(src, """    if _aln_bad != 0:
        bad += 1
        print('  FAIL：32 B 对齐自检报 %d 次非对齐访问' % _aln_bad)
    if _aln_n <= 0:
        bad += 1
        print('  FAIL：32 B 对齐自检一次都没跑（探针没编进去？）')""",
"""    if _aln_bad != 0:
        bad += 1
        print('  FAIL：32 B 对齐自检报 %d 次非对齐访问' % _aln_bad)""")

src = sub1(src, """    for _need in (32, 24, 16, 12, 8):
        if _need not in _gsh:
            bad += 1
            print('  FAIL：Gs=%d 档没有用例覆盖' % _need)""",
"""    # [v2118] 预登记覆盖：Gs=16（新起始档）>= 2 例；Gs=24 / 32 / 12 各 >= 1 例
    if _gsh.get(16, 0) < 2:
        bad += 1
        print('  FAIL：Gs=16（新起始档）只有 %d 例覆盖（要求 >= 2）' % _gsh.get(16, 0))
    for _need in (24, 32, 12):
        if _gsh.get(_need, 0) < 1:
            bad += 1
            print('  FAIL：Gs=%d 档 0 例覆盖' % _need)""")

src = sub1(src, "'v2108_child.json'", "'v2120_child.json'")
src = sub1(src, "================ [v2108] c6 解锁逐用例账（B 列 = %s）================",
                 "================ [v2118] c3/c5 fp16 快档逐用例账（B 列 = %s）================")

child = OUTD / "_run_v2120_child.py"
child.write_text(src, encoding="utf-8", newline="\n")
print("child =", child, len(src), "B")
p = subprocess.run([sys.executable, "-X", "utf8", "-B", str(child)], capture_output=True,
                   text=True, encoding="utf-8")
print(p.stdout)
if p.stderr:
    print("STDERR:", p.stderr[-3000:])
print("EXIT", p.returncode)
sys.exit(0 if p.returncode == 0 else 1)
