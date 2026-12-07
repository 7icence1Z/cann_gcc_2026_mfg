# -*- coding: utf-8 -*-
# 生成 build/v2098_us4/shim2098.h = build/research/2dtile/shim2dt.h **逐字** + HardEvent 补一个 MTE2_S。
# 理由：本包把 c8 / y 各一处 `PipeBarrier<PIPE_ALL>` 换成精确 `MTE2_S`，而本地桩的 `HardEvent`
# 枚举**缺**这一项（`build/research/2dtile/shim2dt.h:65`，冻结区不许改）。
# 真机侧 `HardEvent::MTE2_S` 有 254 处真实提交物先例（`refs/others/1_submission_1060506pinv/code/
# op_kernel/pinv_compact.h:24`、`pinv_dsl_common.h:444` 等），因此这不是"自造 API"，只是补齐桩。
import io

SRC = 'build/research/2dtile/shim2dt.h'
DST = 'build/v2098_us4/shim2098.h'
old = ("enum class HardEvent { MTE2_V = 0, V_MTE2 = 1, MTE3_V = 2, V_MTE3 = 3, V_S = 4, S_V = 5, "
       "MTE2_MTE3 = 6, S_MTE3 = 7, MTE3_S = 8 };")
new = ("enum class HardEvent { MTE2_V = 0, V_MTE2 = 1, MTE3_V = 2, V_MTE3 = 3, V_S = 4, S_V = 5, "
       "MTE2_MTE3 = 6, S_MTE3 = 7, MTE3_S = 8, MTE2_S = 9, S_MTE2 = 10, MTE3_MTE2 = 11 };"
       "   // [v2098] 补 MTE2_S/S_MTE2/MTE3_MTE2（真机枚举有；本文件其余与 shim2dt.h 逐字相同）")

s = io.open(SRC, encoding='utf-8', newline='').read()
assert old in s, 'anchor not found'
s = s.replace(old, new, 1)
io.open(DST, 'w', encoding='utf-8', newline='\n').write(s)
print('wrote %s (%d bytes, +%d)' % (DST, len(s), len(s) - len(io.open(SRC, encoding='utf-8', newline='').read())))
