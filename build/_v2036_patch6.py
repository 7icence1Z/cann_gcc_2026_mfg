# -*- coding: utf-8 -*-
# 一次性补丁 6：在 shim 之后、kernel 之前 `#undef FPGATE_LAND`。
#   shim2dt.h 自己 `#define FPGATE_LAND 8`；kernel 的 FPGATE_LAND 补丁块若编进来会落进本 TU 的
#   匿名命名空间，造出 {anon}::AscendC，与真的 ::AscendC 在 `AscendC::SyncAll()` 处歧义。
#   那两条 Cast（int64<-int32、int32<-float）由 kernel_operator.h 提供。
import io

P = r'D:\cann_gcc_2026_mfg\build\v2036_c6_ubxband\test_ubxband40.py'
s = io.open(P, encoding='utf-8', newline='').read()

old = "         shim, 'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',"
new = ("         shim," + chr(10) +
       "         '// [v2036 test-only] 关掉 shim2dt 自带的 FPGATE_LAND（理由见本段上方注释）'," + chr(10) +
       "         '#undef FPGATE_LAND'," + chr(10) +
       "         'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',")
assert s.count(old) == 1, s.count(old)
s = s.replace(old, new, 1)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('patched')
