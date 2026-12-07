# -*- coding: utf-8 -*-
"""把漏登记的 v1035-celltailvec 追加进 build/shotlog.tsv（只追加一行，不重排、不改既有行）。

台账纪律：`tools/shots_verify.py` 要求每发都有三要素（时间 / 包名 / sid），
而 `cannjudge.py submit` 只写 `build/shots_pending.tsv`、不写 `shotlog.tsv`，
所以每一发都要靠这样的脚本补一行。已存在即拒绝重跑（幂等保护）。
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent
while not (ROOT / "FACTS.md").is_file():
    ROOT = ROOT.parent

SHOTLOG = ROOT / "build" / "shotlog.tsv"
SID = "6b07068c85ad43bbe0658308"
PKG = "v1035-celltailvec"
WHEN = "2026-11-26 00:02"
# 判题读数：c1/c2/c3 有值，c4 WA（不给分），c5-c8 Skipped ⇒ 用 "-" 占位
US = "8.910 / 6.877 / 76.310 / 600.703(WA) / - / - / - / -"
STATUS = "3=P 4=WA(prec=0.998925) 5-8=Skipped"
NOTE = (
    "[cells 臂空槽 (-1,-1) 回填：逐槽标量 GM 存 -> Duplicate<int32> 铺 -1 + Cast int64 "
    "+ 2 次 DataCopyPad，内核 138 287 B = +4 224 B（>90% 注释）] "
    "**c4 Wrong Answer，prec=0.998925**，无均分。逐格 us / d_us 对 v940(8.850/7.240/69.754/584.988)："
    "c1 8.910 (+0.68%) / c2 6.877 (-5.0%，c2 是窗口计，在 ±5.4% 带内 = 噪声) / "
    "c3 76.310 (**+9.4%**，c3 结构上不进 cells 臂，纯足迹/窗口) / c4 **600.703 WA，比基线 584.988 还慢**。"
    "**两个结论**："
    "① WA 不是回填逻辑错 —— v1035 的循环与 v940 L1682-1685 语义逐字等价，"
    "`u.i32`(16384)/`u.o0row`(17408)/`u.o1row`(19456) 三块 UB 相邻不重叠 ⇒ Cast 无原地危险；"
    "失败点在 DataCopyPad 路径本身（每查询 2 次阻塞 DMA 握手，flag 0 与 RadiusCellExact 共用）。"
    "② **更值钱的是它慢**：即使算对也是负的 ⇒ **开炮前的定价预言被证实** —— "
    "88 次标量 GM 存是**非阻塞 posted 写**，换成每查询 2 次**同步等 DMA** 更贵；"
    "所以 cells 臂那 56% 的标量写回**不是**按 24 cycle/次定价的，"
    "AGENTS 0.0 那条『唯一值得动的是写回』的正确读法是**必须提到组级**，不是换 API。"
    "⇒ 下一步唯一正确形态：group 顶端**一次带 stride 的 DataCopyPad**"
    "(blockCount=nq, blockLen=k*8, srcStride=0 广播同一行 -1, dstStride=1) 把整组所有行的**全部 k 槽**先铺 -1，"
    "再让 RadiusCellExact 的 L1594 命中写覆盖 [0,kk) ⇒ 尾槽 [kk,k) 天然留 -1，一次 DMA 顶掉 512x88 ≈ 45 000 次标量存。"
    "（该形态尚未实现，[UNVERIFIED]）"
)


def main():
    raw = SHOTLOG.read_bytes()
    assert b"\r" not in raw, "shotlog.tsv 出现 CR，先修换行"
    text = raw.decode("utf-8")
    assert text.endswith("\n"), "shotlog.tsv 末行没有换行"
    lines = text.split("\n")[:-1]
    header = lines[0]
    body = lines[1:]
    assert SID not in text, "sid 已在台账里，拒绝重复追加"
    assert PKG not in text, "包名已在台账里，拒绝重复追加"
    n_fields = header.count("\t") + 1
    assert n_fields == 7, "表头字段数变了：%d" % n_fields
    # 历史行参差不齐（近几发把逐格读数合并进 case1 列，只有 6 列）⇒ 只统计告警，不拦、不改既有行
    ragged = [i + 2 for i, ln in enumerate(body) if ln.count("\t") + 1 != n_fields]
    if ragged:
        print("NOTE  既有行中字段数 != %d 的有 %d 行（历史参差，不改）：前 5 个行号 %s"
              % (n_fields, len(ragged), ragged[:5]))
    n_before = len(body)

    row = "\t".join([WHEN, PKG, SID, US,
                     "8 格合并写在 case1 列（本行无逐格两列分写）",
                     NOTE, STATUS])
    out = text + row + "\n"
    SHOTLOG.write_bytes(out.encode("utf-8"))
    print("OK  rows=%d -> %d  bytes=%d" % (n_before, n_before + 1, len(out.encode("utf-8"))))
    print("case1 =", row.split("\t")[3])
    return 0


if __name__ == "__main__":
    sys.exit(main())
