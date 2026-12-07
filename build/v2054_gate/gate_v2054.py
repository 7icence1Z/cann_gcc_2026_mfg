#!/usr/bin/env python3
"""`build/v2053_t6/gate_v2053.py` 的 **v2054-us4-ycast** 版（逐字同一套补丁，只换包名与 OUT 目录）。

三个 40 线程门禁（c3 fp16 / c6 rowI 模板 / CSR TOP-1/2）全部是本仓 §9 ⑳ 要求的**判题拓扑**门禁：
冻结区脚本一个字节不动，这里把 `PKG` 机械替换后写到 `build/v2053_t6/_run_v2054_*.py`，
OUT 落到 `build/v2054_gate/` 下（与 v2053 的读数互不覆盖，AGENTS §8.3）。
"""
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "build" / "v2054_gate"
PKG = "v2054-us4-ycast"


def run_patched(src_script, replacements, label):
    text = src_script.read_text(encoding="utf-8")
    for old, new in replacements:
        assert old in text, "Anchor not found in %s: %s" % (src_script, old)
        text = text.replace(old, new, 1)
    dst = OUT / ("_run_%s.py" % label)
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("\n================ %s (%s) ================" % (label, PKG), flush=True)
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", str(dst)], cwd=str(ROOT))
    if r.returncode != 0:
        print("FAILED: %s (rc=%d)" % (label, r.returncode), flush=True)
        sys.exit(r.returncode)


def main():
    run_patched(
        ROOT / "build/v2047_c3/test_c3_fp16.py",
        [("PKG = 'v2047-c3-fp16'", "PKG = '%s'" % PKG),
         ("OUTD = os.path.join(HERE, '_c3fp16')",
          "OUTD = os.path.join(ROOT, 'build', 'v2054_gate', '_c3fp16')")],
        "c3_fp16",
    )
    run_patched(
        ROOT / "build/v2052_c6/test_v2052.py",
        [("PKG_NEW = 'v2052-c6-tmpl'", "PKG_NEW = '%s'" % PKG),
         ("OUTD = os.path.join(HERE, '_out')",
          "OUTD = os.path.join(ROOT, 'build', 'v2054_gate', '_c6tmpl')")],
        "c6_tmpl",
    )
    run_patched(
        ROOT / "build/v2051_csr/test_v2051.py",
        [("PKG = 'v2051-csr-top12'", "PKG = '%s'" % PKG),
         ("OUTD = os.path.join(HERE, '_csr40')",
          "OUTD = os.path.join(ROOT, 'build', 'v2054_gate', '_csrtop12')")],
        "csr_top12",
    )
    print("\nALL 3 40-THREAD GATES PASSED ON %s!" % PKG, flush=True)


if __name__ == "__main__":
    main()
