# -*- coding: utf-8 -*-
"""看框架给 v561-bare 生成的 kernel 胶水（radius_0_tilingkey 的调用点），并与 v373-ntab 的同名文件对比。"""
import sys

sys.path.insert(0, r"build\route_v552")
import lock

Q = r"""
set +e
V=/workspace/dsh/variants/%s
echo "== newest generated kernel cpp =="
F=$(ls -t $V/proj/build_out/op_kernel/Radius_ascend910b/kernel_0/kernel_meta_*/*_kernel.cpp 2>/dev/null | head -1)
echo "FILE=$F"
sed -n '1,45p' "$F"
echo
echo "== 同名文件里的关键行 =="
grep -n -E 'tilingkey|GET_TILING|REGISTER|radius' "$F" | head -20
echo
echo "== 我提交的核文件尾部（register 段）=="
grep -n -E 'REGISTER_TILING|KERNEL_TASK_TYPE|GET_TILING' $V/proj/op_kernel/radius.cpp
echo
echo "== v373 的生成文件（若有）=="
VOL=/workspace/dsh/variants/v373-ntab
G=$(ls -t $VOL/proj/build_out/op_kernel/Radius_ascend910b/kernel_0/kernel_meta_*/*_kernel.cpp 2>/dev/null | head -1)
echo "FILE_OLD=$G"
[ -n "$G" ] && sed -n '1,45p' "$G"
""" % ("v561-bare",)

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    with lock.held("v561-glue"):
        lock.run_script_text(Q, "v561_glue.sh", timeout=300)
