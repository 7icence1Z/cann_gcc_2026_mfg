# -*- coding: utf-8 -*-
"""v2258-c5-combo: 把已过审的 `v2249-c5-postsort-ins` 的三处改动**机械合并**到 `v2252-c5-wcap3` 上。

做法：对 `v2221 -> v2249` 做行级 diff，取每段非 equal 块，逐块在 `v2252` 的文本里按唯一匹配替换。
两项改动落在不同代码区（v2249: `postS` 门 L5081 / 标量后排序 L5170 区 / L5156 防御；
v2252: UB 布局 L3593-3699 + `TbB`/`laneB`/`nhv`/`pLane`）⇒ 预期零冲突；脚本对每块都断言唯一命中。
"""
import difflib
import io
import os
import shutil

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
OP = os.path.join(ROOT, 'ops', 'radius')
BASE = os.path.join(OP, 'v2221-s4pack-c4dma', 'op_kernel', 'radius.cpp')
V2249 = os.path.join(OP, 'v2249-c5-postsort-ins', 'op_kernel', 'radius.cpp')
V2252 = os.path.join(OP, 'v2252-c5-wcap3')
DST = os.path.join(OP, 'v2258-c5-combo')


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST, ignore_errors=True)
    shutil.copytree(V2252, DST)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    t = io.open(kp, encoding='utf-8', newline='').read()
    a = io.open(BASE, encoding='utf-8', newline='').read().split('\n')
    b = io.open(V2249, encoding='utf-8', newline='').read().split('\n')
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    n = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            continue
        old = '\n'.join(a[i1:i2])
        new = '\n'.join(b[j1:j2])
        if not old.strip():
            # 纯插入：把 new 插到 v2221 的锚点行 a[i1] 之前（该行在目标里必须唯一）
            if i1 >= len(a):
                t = t + '\n' + new
                n += 1
                print('  merged insert   v2221 tail -> %d 行' % (j2 - j1))
                continue
            anchor = None
            for w in range(1, 9):
                if i1 + w > len(a):
                    break
                cand = '\n'.join(a[i1:i1 + w])
                if t.count(cand) == 1:
                    anchor = cand
                    break
            assert anchor is not None, 'insert anchor L%d not unique' % (i1 + 1)
            t = t.replace(anchor, new + '\n' + anchor, 1)
            n += 1
            print('  merged insert   before v2221 L%d -> %d 行' % (i1 + 1, j2 - j1))
            continue
        c = t.count(old)
        assert c == 1, ('block %s L%d-%d uniq=%d' % (tag, i1 + 1, i2, c))
        t = t.replace(old, new, 1)
        n += 1
        print('  merged %-8s v2221 L%d-%d -> %d 行' % (tag, i1 + 1, i2, j2 - j1))
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)
    print('[v2258] %d 块合并, %d B / %d 行  CRLF=%d'
          % (n, len(t.encode()), t.count('\n'), t.count('\r')))
    nb = io.open(os.path.join(V2252, 'NOTES.md'), encoding='utf-8').read()
    io.open(os.path.join(DST, 'NOTES.md'), 'w', encoding='utf-8', newline='\n').write(
        NOTES_HEAD + '\n\n---\n\n## 继承自 `v2252-c5-wcap3` 的原文\n\n' + nb)
    shutil.rmtree(os.path.join(DST, 'build'), ignore_errors=True)


NOTES_HEAD = '''# v2258-c5-combo —— `v2249`(post-sort) + `v2252`(D=3 wcap3) **正交合包**，只服务 c5

血统：`v2221-s4pack-c4dma`（md5 `3a9117f4cbec71b55c9dc38203abcd38`）。**未提交平台。**

## 合成方式
以 `v2252-c5-wcap3` 为骨架，把 `v2221 -> v2249` 的 **行级 diff 逐块机械合入**（脚本
`build/v2230_s4/make_v2258.py`，每块断言在 `v2252` 中**唯一命中**）。两块改动落在不同函数区：
- `v2249`：`postS` 门（L5081）、纯标量后排序（L5170 区，含一次 `SetFlag/WaitFlag<HardEvent::S_V>`）、
  L5156 `(!postS)` 防御；
- `v2252`：UB 布局（`wcap=2560`/`cidIOff=oSA`/`ubEnd`）、`laneB/TbB=32`、`nhv[32]/pLane[32]`。

## 正交性核对（两项合入后的交互点）
| 交互点 | 结论 |
|---|---|
| `wcap=2560` vs `postS` 的 `tq*as` 槽位 | `postS` 只在**标量数组**上工作（`pLane[]/nhv[]`，长度 32 ≥ `nb=3`），不碰 `u.dd` 槽位 ⇒ 无冲突 |
| `TbB=32` / `nhv[32]` / `pLane[32]` | `postS` 只用 `nhv[tq]`，`tq < nb ≤ 32` ✓ |
| `cidIOff=oSA` | 只影响 S2/S4 的 cid 平面，`postS` 在 S5 之后 ⇒ 无冲突 |
| `ubEnd 185 376` | `postS` 不新增 UB 缓冲（纯标量）⇒ 不动 UB 账 |

## 预期（`[MODEL]`）
c5 `194.153 µs`：`v2252` 的 2 轮 → 1 轮（批体 −50%）+ `v2249` 的整池排序跳过（每核 41 格 × `SortPoolG`）
⇒ 目标 **135–145 µs（−25–30%）**。

## 预登记判据（反证条件）
1. `34/34` + `gate_v2249.py` 密度扫 9/9 + `p8-c4-n24k-m25600`（容量/布局回归）三者全绿；
2. `CompareScalar/格`（c5）应从 **1.66** 掉到 **~1.0**；仍 ≈1.66 ⇒ `TbB` 闸未生效 ⇒ 回滚；
3. `RadiusSortPoolG>0` 的用例数应从 **11** 降到 **~3**（post-sort 生效签名）；
4. 真机 c5 未进 `< 160 µs` ⇒ 判负。
'''


if __name__ == '__main__':
    main()
