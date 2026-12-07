# -*- coding: utf-8 -*-
# 一次性补丁 5：回到**整份 kernel 文本 include**（真入口 radius<> / GM_ADDR 都在文件头），
#   但 **不定义 FPGATE_LAND** —— kernel_operator.h 已经提供 Cast(int64<-int32) 与 Cast(int32<-float)，
#   再让 kernel 自己那段 FPGATE_LAND 补丁编进去就是重定义；而 kernel 的 FPGATE 块若编进去，
#   它会落进本 TU 的匿名命名空间 ⇒ 造出 {anon}::AscendC ⇒ `AscendC::SyncAll()` 歧义。
#   `Cast(float<-int32)` 由 SORT_STUB 里的 _CAST2 补（shim2dt.h 只有 half<->float）。
import io

P = r'D:\cann_gcc_2026_mfg\build\v2036_c6_ubxband\test_ubxband40.py'
s = io.open(P, encoding='utf-8', newline='').read()

old = ("# [v2036] 只取 kernel 的 CORE 段（与 _suite_vec.py / ab2dt.py 同一形态）" + chr(10) +
       "ksrc = ab.SIM.extract_core(KERNEL).replace('HardEvent::MTE2_S', 'HardEvent::MTE2_V')")
new = ("# [v2036] 整份 kernel（真入口 radius<> / GM_ADDR 在文件头，CORE 段里没有）" + chr(10) +
       "with io.open(KERNEL, encoding='utf-8', newline='') as _fk:" + chr(10) +
       "    ksrc = _fk.read().replace('HardEvent::MTE2_S', 'HardEvent::MTE2_V')")
assert s.count(old) == 1, s.count(old)
s = s.replace(old, new, 1)

old_fl = ("         '#ifndef FPGATE_LAND" + chr(92) + "n#define FPGATE_LAND 8" +
          chr(92) + "n#endif',")
assert s.count(old_fl) == 1, s.count(old_fl)
s = s.replace(old_fl, "         '// [v2036 test-only] 不定义 FPGATE_LAND（理由见上）',", 1)

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('patched')
