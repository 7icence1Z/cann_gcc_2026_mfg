"""Generate chunked upload scripts for the radius op package (WAF caps body ~20 KB/script).

Emits build/devlab/research/c6/r6_10aN.sh .. and r6_11_build.sh
Each chunk appends <=15000 chars (<20 KB utf8) to the target file.
"""
import hashlib
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[4]
PKG = ROOT / "ops" / "radius" / "v374-vecidx"
OUT = pathlib.Path(__file__).resolve().parent

FILES = [
    "CMakeLists.txt",
    "op_host/CMakeLists.txt",
    "op_host/radius.cpp",
    "op_kernel/CMakeLists.txt",
    "op_kernel/radius.cpp",
    "op_kernel/radius_tiling.h",
    "op_kernel/tiling_key_radius.h",
]

CHUNK = 15000
NAME = "r6_10"


def main(argv):
    pkg = pathlib.Path(argv[0]) if argv else PKG
    scripts = []
    idx = 0
    manifest = []
    for rel in FILES:
        raw = (pkg / rel).read_bytes().replace(b"\r\n", b"\n")
        text = raw.decode("utf-8")
        if not text.endswith("\n"):
            text += "\n"
        manifest.append("%s %d %s" % (rel, len(raw), hashlib.md5(raw).hexdigest()))
        first = True
        pos = 0
        while pos < len(text):
            end = min(pos + CHUNK, len(text))
            # do not split a surrogate pair / cut mid-line: extend to next newline if close
            if end < len(text):
                nl = text.find("\n", end)
                if nl != -1 and nl - end < 2000:
                    end = nl + 1
            chunk = text[pos:end]
            assert "\nEEOF_" not in chunk
            pos = end
            idx += 1
            name = "%s%02d" % (NAME, idx)
            tag = "EEOF_%s" % name
            redir = ">" if first else ">>"
            body = (
                "#!/bin/bash\n"
                "# %s — upload chunk %d (%s)\n"
                "set +e\n"
                'P=/workspace/dsh/c6/proj\n'
                "mkdir -p $P/op_host $P/op_kernel\n"
                "cat %s $P/%s <<'%s'\n%s%s\n"
                "wc -c $P/%s\n"
            ) % (name, idx, rel, redir, rel, tag, chunk, tag, rel)
            (OUT / (name + ".sh")).write_text(body, encoding="utf-8", newline="\n")
            scripts.append(name)
            first = False

    (OUT / "r6_manifest.txt").write_text("\n".join(manifest) + "\n", encoding="utf-8", newline="\n")
    build = """#!/bin/bash
# r6_11 — 校验 + cmake 构建 + 安装
set +e
P=/workspace/dsh/c6/proj
echo "===== uploaded files ====="
cd $P && md5sum %s
echo
echo "===== 期望 md5 ====="
cat /workspace/dsh/c6/manifest.txt
echo
echo "===== cmake configure ====="
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
rm -rf $P/build
cmake -S $P -B $P/build -DCANNJUDGE_COMPILE_JOBS=8 > /tmp/r6_cmake.log 2>&1
echo "configure rc=$?"
tail -6 /tmp/r6_cmake.log
echo
echo "===== build ====="
cmake --build $P/build --parallel 8 --target binary package > /tmp/r6_build.log 2>&1
echo "build rc=$?"
grep -nE '\\berror\\b' /tmp/r6_build.log | head -20
tail -20 /tmp/r6_build.log
echo
echo "===== artifacts ====="
find $P/build -name '*.run' 2>/dev/null
echo "----- rc=0 -----"
""" % " ".join(FILES)
    (OUT / "r6_11_build.sh").write_text(build, encoding="utf-8", newline="\n")
    (OUT / "r6_upload.sh").write_text(
        "#!/bin/bash\nset +e\nmkdir -p /workspace/dsh/c6\ncat > /workspace/dsh/c6/manifest.txt <<'MEOF'\n"
        + "\n".join(manifest) + "\nMEOF\ncat /workspace/dsh/c6/manifest.txt\n",
        encoding="utf-8", newline="\n")
    print("chunks:", len(scripts), "->", " ".join(scripts))
    for m in manifest:
        print("  ", m)


if __name__ == "__main__":
    main(sys.argv[1:])
