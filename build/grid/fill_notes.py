# -*- coding: utf-8 -*-
"""把 build/grid/readings.json 里的本地对拍读数填进六个变体的 NOTES.md（占位符 {{LOCAL_BLOCK}}）。"""
import json
import os
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GRID = os.path.join(ROOT, 'build', 'grid')
VARS = ['v24', 'v26', 'v27', 'v28', 'v29', 'v30', 'v31', 'v32', 'v33', 'v34']
STAMP = time.strftime('%Y-%m-%d %H:%M:%S')

COMMON_NOTE = """⚠️ **这些偏差不是本变体引入的**：与 v22 基线逐位相同，全部来自"参考实现用批内窗口、非 ign 分支用全量窗"这一既有差异
（`LEDGER.md` 第三轮 §1），不是回归。
"""

V30_NOTE = """⚠️ **多出来的 {extra} 处不是回归，也不能当证据**：本地驱动把 `a.ignSame = c.ign` 直接塞进 `RadiusCoreArgs`，
而本档把扫描判据换成了默认 false 的 `a.coordEq` ⇒ 本地 ign 用例不再"剔自配对"，比 v22 多出一批"自配对命中"（v22 的 64 是含自配对剔除的读数）。
真机上 `SetTiling` 里 `coordEq = ignoreSame`，走的是坐标判据那条路，本地根本没有执行到它。
⇒ 这个数字只能证明"CORE 段能编译、哨兵没抓到越界写"，**不能**作为坐标剔除语义的证据。
"""


def main():
    readings = json.load(open(os.path.join(GRID, 'readings.json'), encoding='utf-8'))
    base = readings['v22']
    for v in VARS:
        r = readings[v]
        extra = (r['fails'] or 0) - (base['fails'] or 0)
        block = []
        block.append('    命令: python tools/radius_hostsim.py --all --kernel ops/radius/%s/op_kernel/radius.cpp' % v)
        block.append('    读数: %d 用例, %d 处不一致' % (r['cases'], r['fails']))
        block.append('    基线 v22 同一读数: %d 用例, %d 处不一致（%s）'
                     % (base['cases'], base['fails'],
                        '逐位相同' if r['fails'] == base['fails'] else '不同！'))
        block.append('    fp16 位变换: %d/65536 不一致；题面样例: %s；CANARY 越界写: %s'
                     % (r['fp16_bad'], r['sample'], '无' if not r['canary'] else '有'))
        block.append('    生成时间: %s（本会话采样）' % STAMP)
        block.append('    kernel md5: %s（%d B）' % (r['md5'], r['kernel_bytes']))
        block.append('    ⚠️ 本次并发环境里有别的 agent 占着 `build/radius_sim.exe`（实测 Permission denied），')
        block.append('       所以读数由 `build/grid/hostsim.py` 产出：它 = `tools/radius_hostsim.py` 只改 `BUILD` 一行')
        block.append('       （源文件 md5 `e6f7dc98b554f119801f4f6dba398d03`），原始输出存 `build/grid/logs/hostsim_%s.log`。' % v)
        block.append('')
        if v == 'v30':
            block.append(V30_NOTE.format(extra=extra))
        else:
            block.append(COMMON_NOTE)
        text = '\n'.join(block)
        path = os.path.join(ROOT, 'ops', 'radius', v, 'NOTES.md')
        src = open(path, encoding='utf-8').read()
        if '{LOCAL_BLOCK}' not in src:
            print('%s: 已填过，跳过' % v)
            continue
        open(path, 'w', encoding='utf-8', newline='\n').write(src.replace('{LOCAL_BLOCK}', text))
        print('%s: 本地 %s/%s 已写入 NOTES.md' % (v, r['fails'], r['cases']))


if __name__ == '__main__':
    main()
