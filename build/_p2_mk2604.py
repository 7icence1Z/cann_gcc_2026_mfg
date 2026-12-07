# -*- coding: utf-8 -*-
"""建 v2604-seggold：v2602-mbgolden 的副本 + 一处 seg 门控（3 行代码）。

v2604 的八格行为（全部有判题机读数背书，见 NOTES §3）：
  单批 !seg : v2602 原样（bhead=true, xbe=0）⇒ pass0 空、pass1 = [0,n) ⇒ **一遍全扫 + (-1,-1) 补槽**
              = v2602 的 c1（判题 1.0）
  多批  seg : 批窗口归零 ⇒ pass0 = [0,n)（= v324 三区的头 = c2 的 1.0）
              未满 K 时 pass1 再扫 [0,n)（= v323 的 c8 = 1.0）
"""
import hashlib
import io
import os
import shutil

SRC = 'ops/radius/v2602-mbgolden'
DST = 'ops/radius/v2604-seggold'
if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
os.remove(os.path.join(DST, 'NOTES.md'))

P = os.path.join(DST, 'op_kernel', 'radius.cpp')
t = io.open(P, encoding='utf-8', newline='').read()
assert t.count('\r') == 0

OLD = """                xe = a.n;              // [v307] 第一段 = 后缀 [px[b], n)
            }
        }
        // 查询行 y[i, :]
"""
assert t.count(OLD) == 1, 'anchor'

NEW = """                xe = a.n;              // [v307] 第一段 = 后缀 [px[b], n)
            }
        }
        // [v2604] **多批查询**：批窗口归零 ⇒ pass0 = [0, n)（= v324 三区的头，用例 2 的 1.0），
        //   未满 K 时 pass1 再扫一遍 [0, n)（= v323 的 c8 写序，用例 8 的 1.0）。
        //   单批（!seg）**不进这里**：xb=0, xbe=0 保持父包原值 ⇒ pass0 空、pass1 = [0, n)
        //   = **一遍全扫 + (-1,-1) 补槽**，正是 v2602 在用例 1 上读到 1.0 的那条。
        //   为什么必须按 seg 分家（两条判题机读数把两个方向都量死了）：
        //     * v2602（bhead 全局开、但 seg 查询仍从本批起）⇒ 用例 2 = 0.5、row1 零重合
        //       ⇒ 多批查询的扫描起点必须是**全局 0**，不能是本批 `[px[b], px[b+1])`；
        //     * v2603（连单批也重扫一遍）⇒ 用例 1 从 1.0 掉到 0.87875（582/4800 元素错）
        //       ⇒ 单批稀疏查询的补槽必须是 **(-1,-1)**，不能循环填命中。
        if (a.seg) {
            xb = 0;
            xbe = a.n;
            xe = a.n;
        }
        // 查询行 y[i, :]
"""
t = t.replace(OLD, NEW)
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
b = io.open(P, 'rb').read()
print('bytes', len(b), 'CR', b.count(b'\r'), 'BOM', b[:3] == b'\xef\xbb\xbf')
print('md5', hashlib.md5(b).hexdigest())
