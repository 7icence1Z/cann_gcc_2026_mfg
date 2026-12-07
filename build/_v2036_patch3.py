# -*- coding: utf-8 -*-
# 一次性补丁 3：把 TU 组装改成 **走 ab.SIM.extract_core** 的已验证形态
#   （与 build/_suite_vec.py / build/research/2dtile/ab2dt.py 逐字同构）：
#     顺序 = PRELUDE, HELPER, HALF_REF, FPGATE_LAND 定义, shim, `using namespace AscendC;`,
#            `#define RADIUS_HAVE_VEC 1`, 计数器, core, DRV, COUNTERS
#   整份 include 会把 kernel_operator.h 拉进来（与 kernel 自带的 FPGATE_LAND Cast 补丁重定义，
#   且 kernel 会落进匿名命名空间 ⇒ `AscendC::SyncAll()` 歧义），所以必须只取 CORE 段。
import io

P = r'D:\cann_gcc_2026_mfg\build\v2036_c6_ubxband\test_ubxband40.py'
s = io.open(P, encoding='utf-8', newline='').read()

old_read = ("with io.open(KERNEL, encoding='utf-8', newline='') as f:" + chr(10) +
            "    ksrc = f.read().replace('HardEvent::MTE2_S', 'HardEvent::MTE2_V')")
new_read = ("# [v2036] 只取 kernel 的 CORE 段（与 _suite_vec.py / ab2dt.py 同一形态）" + chr(10) +
            "ksrc = ab.SIM.extract_core(KERNEL).replace('HardEvent::MTE2_S', 'HardEvent::MTE2_V')")
assert s.count(old_read) == 1, s.count(old_read)
s = s.replace(old_read, new_read, 1)

old_parts = s[s.index('parts = [ab.SIM.PRELUDE'):s.index('with io.open(tu,')]
new_parts = (
    "parts = [ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF," + chr(10) +
    "         '#ifndef FPGATE_LAND" + chr(10) + "#define FPGATE_LAND 8" + chr(10) + "#endif'," + chr(10) +
    "         shim, 'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1'," + chr(10) +
    "         'static long long g_x_per[128][8];', 'static long long g_x_nb[128];'," + chr(10) +
    "         'static int g_x_len_max[128];'," + chr(10) +
    "         'static float g_x_minv[128], g_x_maxv[128], g_x_span[128], g_x_rv[128];'," + chr(10) +
    "         ksrc, drv_src, COUNTERS]" + chr(10) +
    "with io.open(tu, 'w', encoding='utf-8', newline='\\n') as f:" + chr(10) +
    "    f.write('\\n'.join(parts))" + chr(10))
s = s.replace(old_parts, new_parts, 1)

# 读驱动源码（放进 TU 文本里，不再 #include 绝对路径）
if 'drv_src' not in s.split('parts = [')[0]:
    anchor = "shim += SORT_STUB"
    add = (anchor + chr(10) + chr(10) +
           "with io.open(DRV, encoding='utf-8') as f:" + chr(10) +
           "    drv_src = f.read()" + chr(10) +
           "drv_src = '\\n'.join(l for l in drv_src.split('\\n') if 'shim_fp16.h' not in l)")
    s = s.replace(anchor, add, 1)

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('patched ok')
