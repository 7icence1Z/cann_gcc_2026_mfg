# -*- coding: utf-8 -*-
# 补丁 7（简化版）：
#   ① 补 AscendC::SyncAll() 桩：shim2dt.h 与 v1978_all8/inc/kernel_operator.h 都没有它，
#      而血统包的 DevSyncAll 壳里写着 AscendC::SyncAll()。本 TU 单进程顺序跑 40 核，屏障必须是空实现。
#   ② 本包入口是三轴模板 radius<DT_X, SMALL_US, USE_CSR>（v2030 加的轴 3），drv_tb4 还按两轴调用。
import io

P = r'D:\cann_gcc_2026_mfg\build\v2036_c6_ubxband\test_ubxband40.py'
s = io.open(P, encoding='utf-8', newline='').read()

old = "drv_src = '\\n'.join(l for l in drv_src.split('\\n') if 'shim_fp16.h' not in l)"
if 'radius<DT_X, SMALL_US, false>' not in s:
    new = (old + chr(10) +
           "# [v2036] entry is a 3-axis template: radius<DT_X, SMALL_US, USE_CSR>" + chr(10) +
           "_n = drv_src.count('radius<DT_X, SMALL_US>')" + chr(10) +
           "assert _n == 1, _n" + chr(10) +
           "drv_src = drv_src.replace('radius<DT_X, SMALL_US>', 'radius<DT_X, SMALL_US, false>')")
    assert s.count(old) == 1, s.count(old)
    s = s.replace(old, new, 1)

if 'SyncAll() {}' not in s:
    old2 = "shim += SORT_STUB"
    new2 = (old2 + chr(10) +
            "# [v2036 test-only] AscendC::SyncAll() stub" + chr(10) +
            "shim += chr(10) + 'namespace AscendC {' + chr(10) + "
            "'inline void SyncAll() {}' + chr(10) + '}' + chr(10)")
    assert s.count(old2) == 1, s.count(old2)
    s = s.replace(old2, new2, 1)

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('patched')
