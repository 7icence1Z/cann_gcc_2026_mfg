# -*- coding: utf-8 -*-
"""造 `driver3`：与 `driver2` 唯一差别 = ptr_x/ptry 张量长度按文件实际条目数（支持 bx>1 / seg）。

为什么必须有：`driver2.cpp` 里 `int64_t pd[1] = {2};` 硬编码 2 个端点 ⇒ **永远只能跑单批**，
而 `a.seg`（多批）会切到逐查询标量链 `RadiusScanQuery` —— 这是唯一还没在真机上排掉的 25× 差距候选
（判题机 c4 632 µs vs 真机同形状 24 µs；m/n/k/D/密度/k 尺全部已排）。

用法: python -X utf8 -B build/cloud24_mkdriver3.py
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path("build").resolve()))
import cloud24_ssh as ssh  # noqa: E402

PATCH = r'''
import pathlib
src = pathlib.Path("/root/rb/bin/driver2.cpp").read_text()
old = "int64_t pd[1] = {2}, ps[1] = {1};"
if old not in src:
    old = "int64_t pd[1] = {2}; int64_t ps[1] = {1};"
assert old in src, [l for l in src.splitlines() if "pd[1]" in l or "ps[1]" in l]
new = ("int64_t pd[1] = {(int64_t)(bpx.size() / 8)};   /* [driver3] ptr 长度按文件实际条目数 */\n"
       "    int64_t ps[1] = {1};")
src = src.replace(old, new, 1)
assert "driver3" in src
pathlib.Path("/root/rb/bin/driver3.cpp").write_text(src)
print("patched", "pd[1]" in src, len(src))
'''

BUILD = """set +e
export AH=/usr/local/Ascend/cann-9.0.0/aarch64-linux
export LINKLIB=/root/rb/inst/v744-celltail/install/vendors/customize/op_api/lib
source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
g++ -O2 -std=c++17 /root/rb/bin/driver3.cpp -o /root/rb/bin/driver3 \\
    -I$AH/include -I$LINKLIB/../include \\
    -L$LINKLIB -L$AH/lib64 \\
    -lcust_opapi -lnnopbase -lascendcl -ldl 2>&1 | head -20
echo BUILD_RC=$?
ls -la /root/rb/bin/driver3
"""

rc, out, err = ssh.run("cat > /root/rb/bin/patch3.py <<'EOP'\n" + PATCH + "\nEOP\npython3 /root/rb/bin/patch3.py", 240)
print("patch:", rc, out.strip()[:200], err.strip()[:200], flush=True)

rc, out, err = ssh.run("cat > /root/rb/mkdriver3.sh <<'EOS'\n" + BUILD + "\nEOS\nbash /root/rb/mkdriver3.sh", 900)
print(out.strip()[-800:])
if err.strip():
    print("[stderr]", err.strip()[:400])
