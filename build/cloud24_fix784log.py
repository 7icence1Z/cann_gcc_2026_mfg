# -*- coding: utf-8 -*-
"""修 v784 台账行：丢掉被 PowerShell 反引号毁掉的续行，按表头 7 列重写一行。

教训（AGENTS §7 第 1c 条）：含反引号的 Markdown 一律用 .py 脚本写，不许塞进 PowerShell 双引号串。
"""
import pathlib

p = pathlib.Path("build/shotlog.tsv")
lines = p.read_text(encoding="utf-8", newline="").splitlines()

# 丢掉所有不再以时间戳开头的续行（被反引号/mangling 弄断的碎片）
head_ok = [l for l in lines if l[:2] == "20" or l.startswith("#")]
dropped = len(lines) - len(head_ok)

row = "\t".join([
    "2026-11-24 17:22:00",
    "v784-utable32",
    "6b0556f285ad43bbe04c5975",
    "9.043 / 7.180 / 75.544 / 631.932 / 302.276 / 387.474 / 9.317 / 7.707",
    "**8/8 Pass，precision 全 1，衍生 32.51**；唯一变量 = fp32 grid 臂 1024 项块内字节偏移表 "
    "1024 次标量 SetValue -> 8 次种子写 + 7 次 int32 Adds 倍增 + 1 次 Muls（表内容逐项相同）",
    "v780-noheading",
    "前置 v781-probe-{muls32,adds32,cast32} 三发真机 mismatches=0/768000 ⇒ int32 向量算术可用，"
    "AGENTS 0.5 那条「造表向量化 4/4 RE」是 driver27 假读数；读数 c1 9.043(v780 8.860) / c2 7.180(7.423) / "
    "c7 9.317(9.050，fp16 臂未改却慢 2.9% ⇒ 纯窗口) / c8 7.707(7.567) ⇒ 改动量级 < 窗口 3%，判不出；"
    "ms 三格 631.932/302.276/387.474 与 v780/v776 同噪声内",
])

out = head_ok + [row]
p.write_bytes((chr(10).join(out) + chr(10)).encode("utf-8"))
print("dropped fragments:", dropped, "rows now:", len(out))
