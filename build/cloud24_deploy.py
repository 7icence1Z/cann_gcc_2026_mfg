# -*- coding: utf-8 -*-
"""[v787-segvec] 在千域云上重建 v787（拷 v784 的工程树 + 换内核 + 重编 + 装 + 跑 driver3 计时）。

用法: python -X utf8 -B build/cloud24_mk787_deploy.py [缺省就全做]
  step cp     : cp -r inst/v784-utable32 inst/v787-segvec（保留 install 以省一次 install）
  step put    : sftp 换 proj/op_kernel/radius.cpp 与 src/op_kernel/radius.cpp
  step build  : bash proj/build.sh（source CANN）→ build_out/*.run
  step install: 装到 inst/v787-segvec/install
"""
import os
import pathlib
import subprocess
import sys

PKG = os.environ.get("PKG", "v788-segfix")
BASE = os.environ.get("BASE", "v784-utable32")
LOCAL_KERNEL = pathlib.Path(f"ops/radius/{PKG}/op_kernel/radius.cpp")
NP = str(pathlib.Path("2_roxy/qianyucloud/np.py").resolve())
sys.path.insert(0, str(pathlib.Path("build").resolve()))
import cloud24_ssh as ssh  # noqa: E402

ENV = ("export LD_LIBRARY_PATH=/usr/local/Ascend/driver/lib64:/usr/local/Ascend/driver/lib64/common:"
       "/usr/local/Ascend/driver/lib64/driver; source /usr/local/Ascend/ascend-toolkit/set_env.sh "
       ">/dev/null 2>&1; ")


def put(local, remote):
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", NP, "put", str(local), remote],
                       capture_output=True, text=True)
    print("put", remote, "rc=", r.returncode, (r.stdout or "").strip()[-120:], (r.stderr or "").strip()[-160:])
    return r.returncode == 0


def main():
    steps = sys.argv[1:] or ["cp", "put", "build", "install"]
    V = f"/root/rb/inst/{PKG}"
    if "cp" in steps:
        rc, out, err = ssh.run(f"rm -rf {V}; cp -r /root/rb/inst/{BASE} {V}; ls {V}", 900)
        print("cp:", out.strip()[:300])
    if "put" in steps:
        assert put(LOCAL_KERNEL, f"{V}/proj/op_kernel/radius.cpp"), "put proj kernel failed"
        assert put(LOCAL_KERNEL, f"{V}/src/op_kernel/radius.cpp"), "put src kernel failed"
    if "build" in steps:
        cmd = (ENV + f"rm -rf {V}/proj/build; cd {V}/proj && (bash build.sh > {V}/compile.out 2>&1; echo BUILD_RC=$?) ; "
                     f"tail -6 {V}/compile.out; ls -l {V}/proj/build_out/*.run 2>/dev/null")
        rc, out, err = ssh.run(cmd, 1800)
        print(out.rstrip()[-1500:])
    if "install" in steps:
        cmd = (ENV + f"V={V}; run=$(find $V/proj/build_out -maxdepth 1 -name '*.run' -print -quit); "
                     f"echo RUN=$run; rm -rf $V/install; "
                     f"bash $run --quiet --nox11 --install-path=$V/install > $V/install.log 2>&1; "
                     f"echo INSTALL_RC=$?; ls $V/install/vendors/customize/op_api/lib | head -3")
        rc, out, err = ssh.run(cmd, 900)
        print(out.rstrip()[-800:])


if __name__ == "__main__":
    main()
