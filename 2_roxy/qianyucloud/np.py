"""云端 910B 的 SSH 小工具（paramiko）。凭据只放 .secret/，不进仓。

用法：
  python -X utf8 -B 2_roxy/qianyucloud/np.py run "<命令>" [超时秒]
  python -X utf8 -B 2_roxy/qianyucloud/np.py put <本地文件> <远端路径>
  python -X utf8 -B 2_roxy/qianyucloud/np.py get <远端路径> <本地文件>
"""
import sys
import pathlib

import paramiko

SEC = pathlib.Path(".secret/cloud_910b.txt")


def creds():
    d = {}
    for line in SEC.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        d[k.strip()] = v.strip()
    return d


def open_ssh():
    c = creds()
    cli = paramiko.SSHClient()
    cli.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    cli.connect(c["host"], port=int(c["port"]), username=c["user"], password=c["password"],
                timeout=30, banner_timeout=60, auth_timeout=60)
    return cli


def run(cmd, timeout=180, stdin_text=None):
    cli = open_ssh()
    try:
        stdin, stdout, stderr = cli.exec_command(cmd, timeout=timeout, get_pty=False)
        if stdin_text is not None:
            stdin.write(stdin_text)
            stdin.flush()
            stdin.channel.shutdown_write()
        out = stdout.read().decode("utf-8", "replace")
        err = stderr.read().decode("utf-8", "replace")
        rc = stdout.channel.recv_exit_status()
    finally:
        cli.close()
    return rc, out, err


def main():
    act = sys.argv[1] if len(sys.argv) > 1 else "run"
    if act == "run":
        cmd = sys.argv[2]
        to = int(sys.argv[3]) if len(sys.argv) > 3 else 180
        rc, out, err = run(cmd, to)
        print(out.rstrip())
        if err.strip():
            print("--- stderr ---")
            print(err.rstrip())
        print("----- rc=%d -----" % rc)
    elif act == "sh":
        # 把本地脚本整体喂给远端 bash -s，彻底绕开 PowerShell 的引号问题
        path = pathlib.Path(sys.argv[2])
        to = int(sys.argv[3]) if len(sys.argv) > 3 else 600
        rc, out, err = run("bash -s", to, stdin_text=path.read_text(encoding="utf-8"))
        print(out.rstrip())
        if err.strip():
            print("--- stderr ---")
            print(err.rstrip())
        print("----- rc=%d -----" % rc)
    elif act == "put":
        cli = open_ssh()
        sftp = cli.open_sftp()
        sftp.put(sys.argv[2], sys.argv[3])
        st = sftp.stat(sys.argv[3])
        sftp.close()
        cli.close()
        print("put ok %s -> %s (%d B)" % (sys.argv[2], sys.argv[3], st.st_size))
    elif act == "get":
        cli = open_ssh()
        sftp = cli.open_sftp()
        sftp.get(sys.argv[2], sys.argv[3])
        sftp.close()
        cli.close()
        print("get ok %s -> %s" % (sys.argv[2], sys.argv[3]))
    else:
        raise SystemExit("unknown action " + act)


if __name__ == "__main__":
    main()
