# [v2609] 生成 devlab 消融包（全部是 bench-only，永不许进交付）
#   python -X utf8 -B build/v2609_mkvar.py csr128 gnf nochain
# 源 = build/v2609_bench/base（= v2597-c3vec 整目录复制 + host 的 bn=40 判题拓扑补丁）
import io
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent
BASE = ROOT / "v2609_bench" / "base"


def rep(t, old, new, tag, cnt=1):
    n = t.count(old)
    if n != cnt:
        raise SystemExit("[%s] expected %d hit(s), got %d for %r" % (tag, cnt, n, old[:80]))
    return t.replace(old, new)


def kernel_only(t, tag):
    # ---- csr128: 把 CSR 两道 m 门从 512 放到 128（判题 c3 的 m=346 才能进）----
    if tag == "csr128":
        t = rep(t,
                "    if (a.m < (kW ? (int64_t)1024 : (int64_t)512)) { return false; }",
                "    if (a.m < (kW ? (int64_t)1024 : (int64_t)128)) { return false; }",
                tag)
    # ---- gnf: 去掉 vecOK 快速路的 V→S 显式栅栏 + 把 !segGate 的 PIPE_ALL 降成 PIPE_V ----
    elif tag == "gnf":
        t = rep(t,
                "                        SetFlag<HardEvent::V_S>(0);      // V(GatherMask) 写完 → 标量读 sel/selv\n"
                "                        WaitFlag<HardEvent::V_S>(0);\n",
                "", tag)
        t = rep(t,
                "                    PipeBarrier<PIPE_ALL>();   // V(GatherMask) 写完 → 标量读 sel（与 v355 同位同形态）",
                "                    PipeBarrier<PIPE_V>();", tag)
    # ---- nochain: 删掉每 (查询,块) 的 6 条距离链（A 桶实测价）----
    elif tag == "nochain":
        t = rep(t,
                "                Adds(d2, c0, -yy0, al);\n"
                "                Mul(d2, d2, d2, al);\n"
                "                Adds(tt, c1, -yy1, al);\n"
                "                Mul(tt, tt, tt, al);\n"
                "                Add(d2, d2, tt, al);\n",
                "                (void)yy0; (void)yy1;\n", tag)
        t = rep(t,
                "                CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);\n"
                "                PipeBarrier<PIPE_V>();\n",
                "                PipeBarrier<PIPE_V>();\n", tag)
    else:
        raise SystemExit("unknown tag %r" % tag)
    return t


def host_only(t, tag):
    if tag == "csr128":
        t = rep(t,
                "(m >= (kW_h ? 1024 : 512)) && (m <= 131072) &&",
                "(m >= (kW_h ? 1024 : 128)) && (m <= 131072) &&", tag)
    else:
        # 其它变体不动 host（bn=40 补丁已在 base 里）
        pass
    return t


def main(argv):
    tags = argv or ["csr128", "gnf", "nochain"]
    for tag in tags:
        dst = ROOT / "v2609_bench" / tag
        dst.mkdir(parents=True, exist_ok=True)
        (dst / "op_kernel").mkdir(exist_ok=True)
        (dst / "op_host").mkdir(exist_ok=True)
        k = io.open(BASE / "op_kernel" / "radius.cpp", encoding="utf-8", newline="").read()
        h = io.open(BASE / "op_host" / "radius.cpp", encoding="utf-8", newline="").read()
        kb = kernel_only(k, tag)
        hb = host_only(h, tag)
        io.open(dst / "op_kernel" / "radius.cpp", "w", encoding="utf-8", newline="\n").write(kb)
        io.open(dst / "op_host" / "radius.cpp", "w", encoding="utf-8", newline="\n").write(hb)
        for f in ("radius_tiling.h", "tiling_key_radius.h"):
            io.open(dst / "op_kernel" / f, "w", encoding="utf-8", newline="\n").write(
                io.open(BASE / "op_kernel" / f, encoding="utf-8", newline="").read())
        nb = io.open(BASE / "NOTES.md", encoding="utf-8", newline="").read()
        head = ("# [BENCH-ONLY v2609-%s] 消融包 —— 不许进交付\n\n"
                "从 `build/v2609_bench/base`（= `v2597-c3vec` + host 判题拓扑补丁）派生，唯一改动：`%s`。\n\n"
                "---\n\n" % (tag, tag))
        io.open(dst / "NOTES.md", "w", encoding="utf-8", newline="\n").write(head + nb)
        print("MK %-8s kernel=%d host=%d" % (tag, len(kb.encode()), len(hb.encode())))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
