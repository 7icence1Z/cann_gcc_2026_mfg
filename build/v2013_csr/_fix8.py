# -*- coding: utf-8 -*-
"""打开 D=3（判题 c5）路由：c5 容量账 16n+16m+320 KB ≈ 1.49 MB < out0 = 8mk ≈ 2.61 MB。"""
import io

P = 'ops/radius/v2013-global-csr/op_kernel/radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()

old = """        // ---- [v2013 · 唯一机制变量] 40 核全局 CSR 单遍邻域臂：D=2 先手，不吃就原路返回 ----
        //   门在 CORE 段内（`RadiusGlobalCSR` 开头的标量检查），40 核同值 ⇒ 要么全进、要么全退。
        if (td_.d == 2u) {
            if (td_.isFp16 != 0u) {
                if (RadiusGlobalCSR<2, true>(args_, DevSyncAll{})) { return; }
            } else {
                if (RadiusGlobalCSR<2, false>(args_, DevSyncAll{})) { return; }
            }
        }
"""
new = """        // ---- [v2013 · 唯一机制变量] 40 核全局 CSR 单遍邻域臂：D=2 / D=3 各一条，不吃就原路返回 ----
        //   门在 CORE 段内（`RadiusGlobalCSR` 开头的标量检查 + 两道"封口"屏障后的数据门），
        //   判据只读 40 核同值量 ⇒ 要么全进、要么全退。
        //   D=3 的容量账（判题 c5：n≈60000, m≈5100, k=64）：碎片 16n+16m+320 KB ≈ 1.36 MB，
        //   而 out0 = 8mk ≈ 2.61 MB ⇒ 放得下（本机 n=16000/m=2048 档已过 40 线程逐字节门）。
        if (td_.d == 2u) {
            if (td_.isFp16 != 0u) {
                if (RadiusGlobalCSR<2, true>(args_, DevSyncAll{})) { return; }
            } else {
                if (RadiusGlobalCSR<2, false>(args_, DevSyncAll{})) { return; }
            }
        } else if (td_.d == 3u) {
            if (td_.isFp16 != 0u) {
                if (RadiusGlobalCSR<3, true>(args_, DevSyncAll{})) { return; }
            } else {
                if (RadiusGlobalCSR<3, false>(args_, DevSyncAll{})) { return; }
            }
        }
"""
assert s.count(old) == 1
s = s.replace(old, new)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('D=3 routed')
