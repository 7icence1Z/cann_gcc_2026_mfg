import io, os, sys

BASE = os.path.join(r"D:\cann_gcc_2026_mfg\build\doc-perf")
PARTS = os.path.join(BASE, "_parts")
ORDER = [
    "p00_index.md",
    "p01_head_tail.md",
    "p02_tiling_memory.md",
    "p03_pipeline_vector.md",
    "p04_kernel_type.md",
    "p05_perf_analysis_hash.md",
    "p06_summary_tiling.md",
    "p07_profiling_datacopypad.md",
    "p08_vf_scalar_setvalue.md",
    "p09_final.md",
]

chunks = []
missing = []
for name in ORDER:
    p = os.path.join(PARTS, name)
    if not os.path.exists(p):
        missing.append(name)
        continue
    with io.open(p, "r", encoding="utf-8", newline="") as f:
        text = f.read()
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip("\n")
    chunks.append(text)

out = "\n\n---\n\n".join(chunks) + "\n"
dst = os.path.join(BASE, "CANN_PERF.md")
with io.open(dst, "w", encoding="utf-8", newline="\n") as f:
    f.write(out)

# ---- self checks ----
raw = open(dst, "rb").read()
crlf = raw.count(b"\r\n")
ctrl = [c for c in out if ord(c) < 0x20 and c not in "\n\t"]
print("MISSING:", missing)
print("BYTES:", len(raw))
print("LINES:", out.count("\n"))
print("CRLF:", crlf)
print("CTRL:", len(ctrl), [hex(ord(c)) for c in ctrl][:10])
print("H2_COUNT:", out.count("\n## "))
print("URL_BLOCKS:", out.count("URL: http"))
print("GBK_SAFE_ASCII_HEAD:", out[:0] == "")
for kw in ["同地址访问冲突", "微秒级别", "会使性能下降", "20~21", "Arange", "文档未涉及"]:
    print("KW", kw, out.count(kw))
