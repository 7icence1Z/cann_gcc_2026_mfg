#!/usr/bin/env python
# -*- coding: utf-8 -*-
r"""devlab.py —— 连华为 DevLab（hidevlab）Web IDE 开发环境，在上面跑命令/传文件。

为什么是 SSH 而不是模拟浏览器
------------------------------
Web IDE 的终端是 WebSocket 协议 + 登录态 cookie，用 requests 打不通；
而 DevLab 开发环境本身给的是标准 SSH（`ssh -p <port> root@<ip>`），
本机已自带 OpenSSH（C:\Windows\System32\OpenSSH\ssh.exe），零新依赖。
⇒ 用密钥登录，一切自动化都变成"发一条命令、收一段 stdout"。

一次配置，永久可用
------------------
1) python -B tools/devlab.py keys
   —— 生成 .secret/devlab_key{,.pub}，并打印一段要粘到 Web IDE 终端里的话。
2) 在 Web IDE 终端粘那一段（把公钥装进 authorized_keys）。
3) python -B tools/devlab.py set --host <IP> --port <PORT>
4) python -B tools/devlab.py boot
   —— 自动 source CANN 环境、定位头文件、出 API 普查表。

配置文件：.secret/devlab.json（已在 .gitignore 里，永不入库）

子命令
------
  keys                     生成本地密钥对并打印装公钥的命令
  set --host --port --user 写配置
  show                     打印当前配置（不含密文）
  run "<cmd>"              远端执行一条命令（bash -lc）
  script <本地.sh>          上传后执行（避免引号地狱，推荐）
  put <本地> <远端>         上传单文件
  get <远端> <本地>         下载单文件
  sync <ops/radius/包名>    上传该包的 4 个上传文件到 ~/work/<包名>/
  boot                     环境自检 + API 普查（本工具的第一个必跑命令）

注意
----
* 远端命令一律 `bash -lc`：登录 shell，CANN 的 set_env.sh 才会生效。
* 所有远端路径默认相对 ~（家目录），Web IDE 里就是 /root。
* 本文件是 UTF-8 + LF；不要在 PowerShell 里改写它（会把 UTF-8 按 GBK 解）。
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SECRET = ROOT / ".secret"
CONF = SECRET / "devlab.json"
KEY = SECRET / "devlab_key"

SSH = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "OpenSSH", "ssh.exe")
SCP = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "OpenSSH", "scp.exe")
SSHGEN = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "OpenSSH", "ssh-keygen.exe")

# 远端环境自检脚本。要点：
#  - `find -L`：/usr/local/Ascend/ascend-toolkit/latest 是符号链接，不加 -L 找不到任何东西；
#  - 找到头文件目录后所有 grep 都明确带路径，避免 grep 退化成读 stdin 把整个循环卡死。
BOOT_SH = r"""#!/bin/bash
# 由 tools/devlab.py 生成，勿手改
echo "== 主机 =="; hostname; uname -m; echo
echo "== CANN 环境 =="
ok=0
for s in /usr/local/Ascend/ascend-toolkit/set_env.sh \
         /usr/local/Ascend/cann/set_env.sh \
         /usr/local/Ascend/ascend-toolkit/latest/set_env.sh ; do
  if [ -f "$s" ]; then . "$s" 2>/dev/null && echo "sourced: $s" && ok=1 && break; fi
done
[ "$ok" = 0 ] && echo "!! 没找到 set_env.sh，下面全是裸环境"
echo
H=$(readlink -f /usr/local/Ascend/ascend-toolkit/latest 2>/dev/null)
echo "ASCEND_HOME=$H"
for f in "$H/compiler/version.info" "$H/version.info" /usr/local/Ascend/cann/compiler/version.info ; do
  [ -f "$f" ] && echo "--- $f ---" && head -4 "$f"
done
echo
KF=$(find -L "$H" -name kernel_operator.h 2>/dev/null | head -1)
D=$(dirname "$KF" 2>/dev/null)
echo "kernel_operator.h = $KF"
if [ -z "$KF" ]; then
  echo "!! 头文件没找到，列出 $H/compiler 供排查："
  ls "$H/compiler" 2>/dev/null | head -20
  ls -d /usr/local/Ascend/* 2>/dev/null
else
  echo "INC=$D"
  echo
  echo "== AscendC API 存在性（在 INC 下递归 grep 文件名数）=="
  for n in ArithProgression GatherMask Gather CompareScalar CreateVecIndex \
           WholeReduceMax WholeReduceSum ReduceSum CumSum Select \
           DataCopyPad DataCopy MulAddDst Muls Adds Cast Duplicate ; do
    c=$(grep -rl "$n" "$D" 2>/dev/null | wc -l)
    if [ "$c" = 0 ]; then printf "  %-18s files=%-4s  <<< 不存在\n" "$n" "$c"
    else                    printf "  %-18s files=%s\n" "$n" "$c"; fi
  done
fi
echo
echo "== CMPMODE 枚举 =="
grep -rn "enum class CMPMODE" -A12 "${D:-$H}" 2>/dev/null | head -16
echo
echo "== 工具链 =="
for t in bisheng ccec cce msopgen ascendc npu-smi python3 gcc g++ cmake ; do
  p=$(command -v "$t" 2>/dev/null) && printf "  %-10s %s\n" "$t" "$p"
done
echo
echo "== 设备 =="
npu-smi info 2>/dev/null | head -12 || echo "  npu-smi 不可用"
echo
echo "== 资源 =="
nproc; free -g 2>/dev/null | head -2; df -h / 2>/dev/null | tail -1
"""


def die(msg: str, code: int = 2):
    print(f"devlab: {msg}", file=sys.stderr)
    sys.exit(code)


def load_conf() -> dict:
    if CONF.exists():
        try:
            return json.loads(CONF.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            die(f"配置读不动 {CONF}: {exc}")
    return {}


def save_conf(c: dict):
    SECRET.mkdir(parents=True, exist_ok=True)
    CONF.write_text(json.dumps(c, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8", newline="\n")
    print(f"已写 {CONF}")


def need_target(c: dict) -> tuple[str, str, str]:
    host = c.get("host")
    port = str(c.get("port") or "22")
    user = c.get("user") or "root"
    if not host:
        die("还没配置主机。先跑：python -B tools/devlab.py set --host <IP> --port <PORT>")
    if not KEY.exists():
        die("本地没有私钥。先跑：python -B tools/devlab.py keys")
    return host, port, user


DEVNULL = "NUL" if os.name == "nt" else "/dev/null"
COMMON_OPTS = ["-o", "StrictHostKeyChecking=no",
               "-o", f"UserKnownHostsFile={DEVNULL}",
               "-o", "LogLevel=ERROR",
               "-o", "ConnectTimeout=15"]


def ssh_base(c: dict) -> list[str]:
    host, port, user = need_target(c)
    return [SSH, "-i", str(KEY), "-p", port, *COMMON_OPTS, f"{user}@{host}"]


def scp_base(c: dict) -> list[str]:
    host, port, user = need_target(c)
    return [SCP, "-i", str(KEY), "-P", port, *COMMON_OPTS]


def sh_quote(s: str) -> str:
    return "'" + s.replace("'", "'\\''") + "'"


def run(argv: list[str], dry: bool = False, stdin_text: str | None = None) -> int:
    if dry:
        print("+ " + " ".join(argv))
        return 0
    p = subprocess.run(argv, input=stdin_text.encode() if stdin_text else None,
                       capture_output=True)
    out = p.stdout.decode("utf-8", "replace")
    err = p.stderr.decode("utf-8", "replace")
    if out:
        sys.stdout.write(out if out.endswith("\n") else out + "\n")
    if err.strip():
        sys.stderr.write(err if err.endswith("\n") else err + "\n")
    return p.returncode


# ---------------------------------------------------------------- 子命令

def cmd_keys(a):
    SECRET.mkdir(parents=True, exist_ok=True)
    if KEY.exists() and not a.force:
        print(f"私钥已存在：{KEY}（要重造加 --force）")
    else:
        if KEY.exists():
            for p in (KEY, Path(str(KEY) + ".pub")):
                p.unlink(missing_ok=True)
        rc = run([SSHGEN, "-t", "ed25519", "-f", str(KEY), "-N", "", "-C", "dsh-devlab"])
        if rc != 0:
            die("ssh-keygen 失败")
        print(f"已生成 {KEY}")
    pub = Path(str(KEY) + ".pub").read_text(encoding="utf-8").strip()
    print()
    print("=" * 72)
    print("把下面这一整段粘到 Web IDE 的终端里（只需一次）：")
    print("=" * 72)
    print(f"mkdir -p ~/.ssh && chmod 700 ~/.ssh && echo {sh_quote(pub)} >> ~/.ssh/authorized_keys "
          f"&& chmod 600 ~/.ssh/authorized_keys && echo OK-已装公钥")
    print("=" * 72)
    print("然后在本机配主机： python -B tools/devlab.py set --host <IP> --port <PORT>")


def cmd_set(a):
    c = load_conf()
    for k in ("host", "port", "user"):
        v = getattr(a, k, None)
        if v:
            c[k] = v
    save_conf(c)


def cmd_show(a):
    c = load_conf()
    print(f"配置 {CONF}")
    print(f"  host = {c.get('host')}")
    print(f"  port = {c.get('port')}")
    print(f"  user = {c.get('user') or 'root'}")
    print(f"  key  = {KEY}  (存在={KEY.exists()})")
    rc = run(ssh_base(c) + ["true"], dry=a.dry_run)
    print(f"  连通性自检 rc={rc}")


def cmd_run(a):
    c = load_conf()
    argv = ssh_base(c) + ["bash -lc " + sh_quote(a.cmd)]
    sys.exit(run(argv, dry=a.dry_run))


def cmd_script(a):
    src = Path(a.path)
    if not src.exists():
        die(f"没有这个文件：{src}")
    text = src.read_text(encoding="utf-8").replace("\r\n", "\n")
    name = src.name
    c = load_conf()
    tmp = SECRET / "upload.sh"
    SECRET.mkdir(parents=True, exist_ok=True)
    tmp.write_bytes(text.encode("utf-8"))
    if run(scp_base(c) + [str(tmp), f"{need_target(c)[2]}@{need_target(c)[0]}:~/{name}"],
           dry=a.dry_run) != 0:
        die("上传失败")
    sys.exit(run(ssh_base(c) + [f"bash ~/{name}"], dry=a.dry_run))


def cmd_put(a):
    c = load_conf()
    host, _, user = need_target(c)
    sys.exit(run(scp_base(c) + [a.local, f"{user}@{host}:{a.remote}"], dry=a.dry_run))


def cmd_get(a):
    c = load_conf()
    host, _, user = need_target(c)
    sys.exit(run(scp_base(c) + [f"{user}@{host}:{a.remote}", a.local], dry=a.dry_run))


def cmd_sync(a):
    pkg = Path(a.pkg)
    if not pkg.is_absolute():
        pkg = ROOT / pkg
    if not pkg.is_dir():
        die(f"没有这个包目录：{pkg}")
    name = pkg.name
    files = list(pkg.rglob("*.cpp")) + list(pkg.rglob("*.h"))
    files = [f for f in files if f.is_file()]
    if not files:
        die(f"{pkg} 里没有 .cpp/.h")
    c = load_conf()
    host, _, user = need_target(c)
    base = f"{user}@{host}"
    ssh_cmd = ssh_base(c)
    if run(ssh_cmd + [f"mkdir -p ~/work/{name}"], dry=a.dry_run) != 0:
        die("建远端目录失败")
    for f in files:
        rel = f.relative_to(pkg).as_posix()
        # 远端保留同样相对路径，保证 #include "xxx_tiling.h" 能找到
        d = rel.rsplit("/", 1)[0] if "/" in rel else ""
        if d:
            run(ssh_cmd + [f"mkdir -p ~/work/{name}/{d}"], dry=a.dry_run)
        dst = f"{base}:~/work/{name}/{rel}"
        if run(scp_base(c) + [str(f), dst], dry=a.dry_run) != 0:
            die(f"上传失败 {rel}")
        print(f"  up  {rel}  ({f.stat().st_size} B)")
    print(f"\n已同步 {len(files)} 个文件到 ~/work/{name}/")
    run(ssh_cmd + [f"ls -la ~/work/{name}/"], dry=a.dry_run)


def cmd_boot(a):
    c = load_conf()
    name = "devlab_boot.sh"
    SECRET.mkdir(parents=True, exist_ok=True)
    tmp = SECRET / name
    tmp.write_bytes(BOOT_SH.encode("utf-8"))
    host, _, user = need_target(c)
    if run(scp_base(c) + [str(tmp), f"{user}@{host}:~/{name}"], dry=a.dry_run) != 0:
        die("上传自检脚本失败")
    sys.exit(run(ssh_base(c) + [f"bash ~/{name}"], dry=a.dry_run))


def main():
    ap = argparse.ArgumentParser(description="DevLab（hidevlab）开发环境自动化")
    ap.add_argument("--dry-run", action="store_true", help="只打印将执行的命令")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("keys", help="生成本地密钥并打印装公钥的命令"); p.add_argument("--force", action="store_true"); p.set_defaults(fn=cmd_keys)
    p = sub.add_parser("set", help="写配置")
    p.add_argument("--host"); p.add_argument("--port"); p.add_argument("--user"); p.set_defaults(fn=cmd_set)
    p = sub.add_parser("show", help="打印配置并测连通"); p.set_defaults(fn=cmd_show)
    p = sub.add_parser("run", help="远端执行一条命令"); p.add_argument("cmd"); p.set_defaults(fn=cmd_run)
    p = sub.add_parser("script", help="上传后执行一个本地 .sh"); p.add_argument("path"); p.set_defaults(fn=cmd_script)
    p = sub.add_parser("put", help="上传文件"); p.add_argument("local"); p.add_argument("remote"); p.set_defaults(fn=cmd_put)
    p = sub.add_parser("get", help="下载文件"); p.add_argument("remote"); p.add_argument("local"); p.set_defaults(fn=cmd_get)
    p = sub.add_parser("sync", help="上传一个算子的全部源码"); p.add_argument("pkg"); p.set_defaults(fn=cmd_sync)
    p = sub.add_parser("boot", help="环境自检 + AscendC API 普查"); p.set_defaults(fn=cmd_boot)

    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
