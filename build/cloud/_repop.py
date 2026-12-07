"""Rewrite build/cloud -> 2_roxy/qianyucloud inside the committed mirror copies.

Canonical home is 2_roxy/qianyucloud (build/ is .gitignore'd); the live working
copy stays in build/cloud and keeps its own paths. Run once before committing a
refreshed mirror.
"""
import pathlib

ROOT = pathlib.Path("2_roxy/qianyucloud")
OLD = "build/cloud"
NEW = "2_roxy/qianyucloud"

NOTE = (
    "> **仓内正式副本 = `2_roxy/qianyucloud/`**（`build/` 在 `.gitignore` 第 9 行，不入库）；\n"
    "> 本机工作副本同内容在 `build/cloud/`，命令里的路径按所在目录替换即可。\n\n"
)

targets = ["QIANYU.md", "DECOMP_1124.md", "np.py", "setup.py", "oracle_x.py",
           "m.sh", "f.sh", "step2_install.sh", "probe1.sh", "mkprobe_742_743.py"]

for name in targets:
    p = ROOT / name
    text = p.read_text(encoding="utf-8", newline="")
    n = text.count(OLD)
    if n:
        text = text.replace(OLD, NEW)
    if name == "QIANYU.md" and NOTE not in text:
        lines = text.split("\n")
        # insert right after the H1 line
        for i, line in enumerate(lines):
            if line.startswith("# "):
                lines.insert(i + 1, "\n" + NOTE.rstrip("\n"))
                break
        text = "\n".join(lines)
    assert "\r\n" not in text, name
    assert not [c for c in text if ord(c) < 0x20 and c not in "\n\t"], name
    p.write_text(text, encoding="utf-8", newline="")
    print(f"{name}: {n} path rewrites, {len(text.encode())} B")
