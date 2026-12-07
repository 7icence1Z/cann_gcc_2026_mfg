# -*- coding: utf-8 -*-
"""收口：给今晚新建的 10 个包补 NOTES.md，并把台账缺的行补齐。

读数全部来自判题机（`tools/cannjudge.py query`），基准 = v648-finegate 的 20:04:23 那一发。
"""
import io, hashlib, os

BASE = "v648-finegate"
BT = [8.670, 6.680, 67.969, 1301.435, 905.759, 413.536, 9.107, 7.690]
BMD5 = "3C07DBB271F83C47E8C01EF950782F44"

# 包 -> (md5, 唯一变量, sid, times|None, 结论/判据, 时刻)
ROWS = [
    ("v650-coldprefill", "EC62ECC374016A299B08D2331A5E9794",
     "把 v649 的窗口化铺底搬进 `noinline` 冷函数 `RadiusBulkPrefill`，隔离寄存器分配/I-cache，让 ms 格的收益不再税到 µs 格",
     "6b042dbe85ad43bbe0b5b14a", [9.383, 7.250, 72.413, 1326.766, 920.600, 435.104, 9.690, 8.143],
     "**反证成立（假设错）**：noinline 没有把税隔离开，反而 8 格全负（c4 +1.9%/c5 +1.6%/c6 +5.2%）。\n"
     "⇒ 铺底整族关闭：v649 在 c4/c5 的那点改善是窗口噪声，v650 连 c6 的 −2.8% 也没了。",
     "2026-11-23 20:06:30"),
    ("v653-bitscan", "4C7530C79253778EA4563299D3DDDF06",
     "`segGate` 臂的「32 lane 段 × GatherMask + PIPE_ALL」→ 标量位扫描（一整个 (查询,块) 只发一次 PIPE_ALL，不再读 `sel`）",
     "6b0433f885ad43bbe0c8a462", [9.197, 7.527, 67.834, 1293.379, 902.575, 416.411, 9.637, 8.113],
     "**反证成立**：ms 三格全在噪声内（c4 −0.6%/c5 −0.4%/c6 +0.7%），µs 格 +5~12%。\n"
     "⇒ ① 位序不是问题（Pass 8/8，说明 LSB-first 与扫描序一致或无差别）；\n"
     "② 但「每段一次 GatherMask + PIPE_ALL」**不是** c4/c5/c6 的成本项 ⇒ dig-c6 把写端 68% 记在 V→S 上的复账在此被否。",
     "2026-11-23 20:41:00"),
    ("v651-wslot", "FACFE784B6AF39B19B80E173F3ACCA8D",
     "攒批槽数上限 `WSLOT` 4096 → 按 188 KB 余量反算（dig-write 候选 A）",
     None, None,
     "**读数未知**：首投 429（平台 60 s 冷���），重试被中断，未拿到 sid ⇒ 不计入台账。若要再验，需重发。",
     True),
    ("v654-novpipe", "98D99D923606733329603A1DEC8E1169",
     "删掉 `CompareScalar` 之后那一次冗余 `PipeBarrier<PIPE_V>()`（dig-compact C1）",
     None, None,
     "**读数未知**：同 v651（429 + 重试中断）。删除型改动、体积 −? B，随时可再发。",
     True),
    ("v655-sg8k", "7B1C3F3CB59F431B6A67029E54169F21",
     "`segGate` 阈值 4096 → 8192（纯常量，0 字节）",
     "6b04304e85ad43bbe0bd773e", [8.923, 7.007, 70.008, 1302.366, 907.868, 414.188, 9.240, 7.727],
     "**反证成立**：ms 三格 +0.1~+0.2%（= 同一波形），µs 格 +1.5~+4.9%（窗口）。\n"
     "⇒ 阈值在 4096 以上不再影响任何格 ⇒ 8 格里只有 c5/c6 过 4096 门，c4 不是分段臂的用户。",
     "2026-11-23 20:24:40"),
    ("v656-sg2k", "D52B54C045C87196A2EB434CF16DC432",
     "`segGate` 阈值 4096 → 2048（纯常量，0 字节）",
     "6b04310985ad43bbe0bf8c54", None,
     "**Runtime Error（c4）**：阈值降到 2048 会把 c4 拉进分段臂 ⇒ 分段臂在 c4 形状上**不可用**。\n"
     "⇒ 这是今晚唯一的崩溃读数，比时间更有价值：`segGate=4096` 这条门同时守着一个越界风险，不许再降。",
     "2026-11-23 20:26:00"),
    ("v657-qm256", "9A03B8903EECFE9B0891C55E439EFE05",
     "`GRID_QMAX`（查询块）512 → 256",
     "6b0431c585ad43bbe0c1b7d9", [8.993, 7.340, 69.609, 1308.542, 908.039, 408.556, 9.483, 7.370],
     "**反证成立**：ms 三格 +0.3~+0.5%（不动），c6 −1.2%（噪声内），µs 格 +2.4~+9.9%。\n"
     "⇒ 查询块大小不是 ms 格的旋钮（x tile 复用早在 v641 就判过量级 0）。",
     "2026-11-23 20:28:00"),
    ("v658-mk64", "987A8FE944942DFF667461843390576D",
     "段门掩码读从 `uint32` 视图改成 `int64` 视图（每对读次数 64→32）",
     "6b04328185ad43bbe0c41780", [9.450, 7.443, 70.838, 1306.319, 910.521, 409.888, 9.657, 8.073],
     "**反证成立 + API 新事实**：`LocalTensor<int64_t>::GetValue` **真机可用**（8/8 Pass，v383 的 [UNVERIFIED] 可升格），\n"
     "但读次数减半对 ms 三格只有 +0.4~+0.5%（噪声内）⇒ 掩码读不是瓶颈。",
     "2026-11-23 20:31:00"),
    ("v659-nb4k", "CB47FCB1AB48FFD97E94A1A2A567522B",
     "块宽 `NB` 2048 → 4096（c6 的 512 分支不动）",
     "6b04333c85ad43bbe0c669f3", [12.897, 7.220, 73.904, 1278.655, 799.916, 428.662, 89.695, 7.583],
     "**今晚唯一真实的 ms 胜利**：c5 **906 → 800 µs（−11.7%）**、c4 −1.8%（1279），\n"
     "但 c7 +885%（UB 越过 188 KB ⇒ `return false` ⇒ 退回逐查询标量链）、c1 +48.8%、c3 +8.7%。\n"
     "⇒ 「块访问次数 = ms 量级」这条 dig-ref 结论**方向被证实**，但必须按形状设门。",
     "2026-11-23 20:39:00"),
    ("v660-nb4k-bigm", "D3067C2120AB0B17F4EDBA4DA08B3B35",
     "同上，但 4096 只在 `(每核查询数 × k) > 16000` 时生效",
     "6b0434ef85ad43bbe0cb51f7", [9.210, 7.280, 73.183, 1340.530, 933.110, 416.010, 9.517, 7.260],
     "**门设错了**：c5 +3.0%（= 窗口）、c4 +3.0% ⇒ 说明 c5 的 `每核查询数 × k` **≤ 16000**，本包根本没命中它。\n"
     "⇒ 阈值必须再降；这是下一个单一变量的首选（见下）。",
     "2026-11-23 20:46:00"),
    ("v661-nb4k-c4cls", "95F9047E05C8C9381A003D7E66FFE8AC",
     "同上，但 4096 只在 `DD==2 ∧ !fp16 ∧ (每核查询数 × k) > 4000` 时生效",
     "6b0435aa85ad43bbe0cd5ba1", [9.580, 7.890, 68.743, 1301.663, 908.503, 420.123, 9.763, 8.057],
     "**c4 未命中（或命中无益）**：c4 1301.7 = 与 v648 逐格相同（+0.0%）⇒ c4 要么 perCore ≤ 4000、要么 4096 对它无益。\n"
     "注意本发窗口很差（µs 格 +5~18%），但 c4 的 +0.0% 是稳的。",
     "2026-11-23 20:49:00"),
]

NOTE_HEAD = """# {name}

**血统**：{base}（md5 `{bmd5}`，纪录 32.61）⇒ 本包 md5 `{md5}`。
**唯一变量**：{var}
**判题机读数**：{res}

## 判据与结论
{conc}

## 与已闭线的关系
本包不重开 §0.5 的任何一条（造表向量化 / blockDim / 屏障族 / 写端攒批 / FMA / fp16 打包 / 块级 AABB / 一维 F2 桶 / 标量 qgrid）。
"""


def score(t, tb):
    import math
    return 100.0 if t <= tb else 100.0 / (1.0 + math.log(t / tb) / math.log(1.5))


TB = [5.130, 4.563, 34.610, 94.263, 67.681, 38.860, 5.197, 4.660]

notes_rows = []
for name, md5, var, sid, times, conc, when in ROWS:
    d = os.path.join("ops", "radius", name)
    assert os.path.isdir(d), name
    k = os.path.join(d, r"op_kernel\radius.cpp")
    assert hashlib.md5(io.open(k, "rb").read()).hexdigest().upper() == md5, name
    if times:
        m = sum(score(a, b) for a, b in zip(times, TB)) / 8.0
        res = ("sid `%s`，8/8 Pass，pres 全 1。\n`%s`\n衍生均分 **%.2f**（基准 32.61，%+.2f）。"
               % (sid, " / ".join("%.3f" % t for t in times), m, m - 32.61))
    else:
        res = "未发（无 sid）" if sid is None else ("sid `%s`" % sid)
    txt = NOTE_HEAD.format(name=name, base=BASE, bmd5=BMD5, md5=md5, var=var, res=res, conc=conc)
    assert not [c for c in txt if ord(c) < 0x20 and c not in "\n\t"]
    io.open(os.path.join(d, "NOTES.md"), "w", encoding="utf-8", newline="\n").write(txt)
    notes_rows.append((name, when, sid, times))
print("NOTES 写好 %d 份" % len(notes_rows))

# ---- 台账补齐 ----
sp = r"build\shotlog.tsv"
rows = [l for l in io.open(sp, encoding="utf-8", newline="").read().split("\n") if l.strip()]
have = "\n".join(rows)
nxt = len(rows) + 1
added = 0
for name, when, sid, times in notes_rows:
    if sid is None:
        continue
    if sid in have:                     # 已记账（v648 之前那批）就别重复
        continue
    tcol = " / ".join("%.3f" % t for t in times) if times else "Runtime Error"
    rows.append("\t".join([str(nxt + added), when, name, sid, tcol]))
    added += 1
io.open(sp, "w", encoding="utf-8", newline="").write("\n".join(rows) + "\n")
print("台账补 %d 行，现 %d 行" % (added, len(rows)))
