# -*- coding: utf-8 -*-
"""[v2265] 生成器：c5 `postS` 与 `ignSame` / `qn` 解耦

血统：`ops/radius/v2258-c5-combo`（D=3 `wcap=2560` + `postS qn<=8`）整目录复制。
唯一变量（单行）：
  旧：const bool postS = spOK && (!useHalo) && (!a.ignSame) && (qn <= 8);
  新：const bool postS = spOK && (!useHalo) && (((DD) == 3) ? (qn <= 16) : (qn <= 8));
为什么 `(!a.ignSame)` 可以去掉（不是放松，是**证明它多余**）：
  1. `spOK && a.ignSame` 支（L5160）在 `postS == true` 时走的是 **L5200 的 6-op 向量屏蔽链**：
     `Adds(ppj-qi) → Mul → Mins(1) → Adds(-1) → Muls(-1e30) → Add(dB)`，
     净效果 = 「`ppj[lane] == qi` 的 lane 上 dB += 1e30」；
     该链**逐 lane 计算，不依赖 `u.ppj` 的任何顺序** ⇒ 排序被跳过也不影响它。
  2. 依赖 `ppj` 升序的**二分腿**本来就被 `(!postS)` 门挡住（L5179），所以排序缺失不影响它。
  3. 因此 `ignSame=1` 时 postS 的命中集**与排序前逐位相同**（自配对已被 1e30 挤出掩码），
     `(!a.ignSame)` 只是一道"我怕我读错"的保险，代价是把 c5 全部收益关掉（M1 实测 poolG 7 → 1388）。
`qn <= 16`：`TbB = wcap/as = 3`（c5），`qn` 上限与 `nb` 无关；放宽只影响"格内查询数多的格"进 postS，
  单批 `nb` 由 `TbB` 钳死，故标量排序的每查询成本不变。
"""
import io
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2258-c5-combo')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2265-c5-postS-ign')
OLD = '            const bool postS = spOK && (!useHalo) && (!a.ignSame) && (qn <= 8);'
NEW = ('            // [v2265] 与 `ignSame` 解耦（6-op 向量屏蔽链不依赖顺序，见 NOTES.md §1）\n'
       '            const bool postS = spOK && (!useHalo) && (((DD) == 3) ? (qn <= 16) : (qn <= 8));')

def main():
    assert os.path.isdir(SRC), SRC
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    t = io.open(kp, encoding='utf-8', newline='').read()
    assert t.count(OLD) == 1, 'postS 锚点命中 %d 次' % t.count(OLD)
    t = t.replace(OLD, NEW, 1)
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)

    t2 = io.open(kp, 'rb').read()
    assert b'\r\n' not in t2, 'CRLF 残留'
    print('[v2265] 生成完成：%s  %d B  CRLF=0  postS 新门已写入' % (os.path.basename(DST), len(t2)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
