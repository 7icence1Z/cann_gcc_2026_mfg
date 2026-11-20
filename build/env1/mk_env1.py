# -*- coding: utf-8 -*-
"""装配 build/env1/radius_env1.tar.gz（上机第一棒）。

内容：两个变体的 8 个上传文件 + remote_run.sh + harness/env_dump.sh + RUN.md + MANIFEST.txt
断言：源文件逐字节拷贝、只有 LF、tar 里没有绝对路径/反斜杠、md5 与仓库一致。
"""

import hashlib
import io
import tarfile
from pathlib import Path

ROOT = Path(r"D:\cann_gcc_2026_mfg")
ENV1 = ROOT / "build/env1"
PKG = ENV1 / "radius_env1"
UNIT_FILES = ["CMakeLists.txt", "README.md",
              "op_host/CMakeLists.txt", "op_host/radius.cpp",
              "op_kernel/CMakeLists.txt", "op_kernel/radius.cpp",
              "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"]
VARIANTS = ["v218-wrapscan", "v278-portfolio"]


def md5(b):
    return hashlib.md5(b).hexdigest()


def main():
    if PKG.exists():
        import shutil
        shutil.rmtree(PKG)
    (PKG / "code").mkdir(parents=True)
    (PKG / "harness").mkdir(parents=True)

    lines = ["# radius_env1 MANIFEST", ""]
    n = 0
    crlf = []
    for v in VARIANTS:
        src_root = ROOT / "ops/radius" / v
        for rel in UNIT_FILES:
            src = src_root / rel
            raw = src.read_bytes()
            # 只有 .sh 必须纯 LF；CMakeLists/README 的 CRLF 是平台原样，逐字节保真更重要
            if rel.endswith(".sh"):
                assert b"\r" not in raw, "%s/%s 有 CR" % (v, rel)
            if b"\r" in raw:
                crlf.append("%s/%s (%d)" % (v, rel, raw.count(b"\r")))
            dst = PKG / "code" / v / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(raw)
            assert md5(dst.read_bytes()) == md5(raw)
            lines.append("%s  %8d  %s/%s" % (md5(raw), len(raw), v, rel))
            n += 1

    for rel in ("remote_run.sh", "harness/env_dump.sh", "RUN.md"):
        src = ENV1 / rel
        raw = src.read_bytes()
        assert b"\r" not in raw, rel
        dst = PKG / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(raw)
        lines.append("%s  %8d  %s" % (md5(raw), len(raw), rel))
        n += 1

    # 探针包必须是 v277 派生的那版（防串味）
    assert md5((PKG / "code/v278-portfolio/op_kernel/radius.cpp").read_bytes()) == \
        "4528d663374e13ccbf2b908c1fe7e39f", "v278 kernel md5 变了，先确认 mk_v278.py 跑过"
    assert md5((PKG / "code/v218-wrapscan/op_kernel/radius.cpp").read_bytes()) == \
        "b2b1d4f8aa337bfdfd45e0f6627f824a", "v218 kernel md5 变了"

    lines += ["", "总计 %d 个文件" % n]
    if crlf:
        lines += ["", "注意：下列文件是平台原样 CRLF（逐字节保真，cmake 不受影响）："]
        lines += ["  " + x for x in crlf]
    (PKG / "MANIFEST.txt").write_bytes("\n".join(lines).encode("utf-8") + b"\n")

    tar_path = ENV1 / "radius_env1.tar.gz"
    if tar_path.exists():
        tar_path.unlink()
    with tarfile.open(tar_path, "w:gz") as tf:
        for p in sorted(PKG.rglob("*")):
            if p.is_file():
                arc = str(p.relative_to(ENV1)).replace("\\", "/")
                assert ":" not in arc and not arc.startswith("/")
                ti = tf.gettarinfo(str(p), arcname=arc)
                ti.mode = 0o755 if p.suffix == ".sh" else 0o644
                ti.uid = ti.gid = 0
                ti.uname = ti.gname = ""
                with p.open("rb") as f:
                    tf.addfile(ti, f)

    size = tar_path.stat().st_size
    print("tar:", tar_path.name, size, "B")
    print("sha256:", hashlib.sha256(tar_path.read_bytes()).hexdigest())
    with tarfile.open(tar_path) as tf:
        names = tf.getnames()
    print("entries:", len(names))
    for nm in names[:6]:
        print("  ", nm)
    bad = [nm for nm in names if "\\" in nm or nm.startswith("/") or ".." in nm]
    assert not bad, bad
    print("TAR OK")


if __name__ == "__main__":
    main()
