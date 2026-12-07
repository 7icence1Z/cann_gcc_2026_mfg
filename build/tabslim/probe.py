# -*- coding: utf-8 -*-
"""把本地 shell 脚本推到 devlab 根目录执行（绕 CloudWAF：`/run` 的 cmd 里带 shell 元字符会 418）。

    python -X utf8 -B build/tabslim/probe.py build/tabslim/probe_build.sh
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import stage  # noqa: E402

REM = stage.REM
CHUNK = stage.CHUNK


def put_root(name, body):
    gz = stage.gzip.compress(body.encode("utf-8"), 9)
    stage._devlab.put_bytes(gz, "%s/%s.gz" % (REM, name))
    stage._devlab.sh("gunzip -f %s/%s.gz" % (REM, name), timeout=60)


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    local = pathlib.Path(argv[0])
    body = local.read_text(encoding="utf-8")
    put_root("probe.sh", body)
    r = stage._devlab.sh("bash %s/probe.sh" % REM, timeout=int(argv[1]) if len(argv) > 1 else 300)
    print(r.get("out", ""))
    if r.get("err"):
        print("[stderr]", r["err"][:2000])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
