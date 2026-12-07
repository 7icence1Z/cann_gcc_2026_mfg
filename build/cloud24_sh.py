# -*- coding: utf-8 -*-
"""千域云多命令执行：把要跑的命令放进一个文本文件（每行一条），逐条执行并打印。

    python -u -X utf8 -B build\cloud24_sh.py build\_cmds.txt

存在的理由：PowerShell 会把含 `;` `$` `|` 的长命令行拆成多个 argv，`cloud24_ssh.py` 只接受单条命令。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path("build").resolve()))
from cloud24_ssh import run  # noqa: E402


def main():
    lines = [ln.rstrip("\n") for ln in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()]
    timeout = int(sys.argv[2]) if len(sys.argv) > 2 else 600
    for cmd in lines:
        cmd = cmd.strip()
        if not cmd or cmd.startswith("#"):
            continue
        print(f"\n$ {cmd}", flush=True)
        rc, out, err = run(cmd, timeout)
        if out.strip():
            print(out.rstrip()[:4000], flush=True)
        if err.strip():
            print("--- stderr ---", flush=True)
            print(err.rstrip()[:2000], flush=True)
        print(f"----- rc={rc} -----", flush=True)


if __name__ == "__main__":
    main()
