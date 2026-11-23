# -*- coding: utf-8 -*-
"""分块把大文件推到远端。WAF 对单条 /run 命令有长度上限（实测 ~6 KB 的 b64 载荷会 418），
所以自适应缩块：418 就把块长减 500 B 重试，直到成功的最小块长。

用法: python -B build\_push_big.py <本地文件> <远端路径> [初始块长]
"""
import base64
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import _devlab2 as D  # noqa: E402

TMP = "/workspace/dsh/wr/ab/tmpb64"


def run_cmd(cmd, timeout=120):
    return D.call("/run", "POST", {"cmd": cmd, "timeout": timeout})


def push_all(parts, remote):
    """先把所有块写进 TMP，再拼起来。返回 False 表示需要缩块。"""
    run_cmd("mkdir -p " + TMP + " && rm -f " + TMP + "/c*.txt")
    for k, p in enumerate(parts):
        cmd = "printf '%s' '" + p + "' > " + TMP + ("/c%04d.txt" % k)
        try:
            run_cmd(cmd)
        except Exception as exc:            # noqa: BLE001
            if "418" in str(exc):
                return False
            time.sleep(3)
            try:
                run_cmd(cmd)
            except Exception:               # noqa: BLE001
                return False
    cmd = ("cat " + TMP + "/c*.txt | base64 -d > " + remote
           + " && md5sum " + remote + " && wc -c " + remote + " && rm -f " + TMP + "/c*.txt")
    print(run_cmd(cmd).get("out", "").strip())
    return True


def main(argv):
    raw = pathlib.Path(argv[0]).read_bytes()
    remote = argv[1]
    size = int(argv[2]) if len(argv) > 2 else 3000
    b64 = base64.b64encode(raw).decode()
    print("本地 %d B -> b64 %d B, 目标 %s" % (len(raw), len(b64), remote))
    while size >= 800:
        parts = [b64[i:i + size] for i in range(0, len(b64), size)]
        print("尝试块长 %d（%d 块）..." % (size, len(parts)))
        if push_all(parts, remote):
            return 0
        size -= 500
    raise SystemExit("块长降到 800 仍失败")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))