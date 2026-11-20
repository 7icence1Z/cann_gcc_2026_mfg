# -*- coding: utf-8 -*-
"""收尾：删生成物，把一次性脚本挪进 _throwaway/（先校验绝对路径在 vecseg 目录内）"""
import glob
import os
import shutil

HERE = os.path.abspath(os.path.dirname(os.path.abspath(__file__)))
assert HERE.replace('\\', '/').endswith('build/research/vecseg'), HERE

removed = 0
for pat in ('_out.txt*', '_case.txt', '*.exe', '*_tu.cpp', '_xcheck.log'):
    for p in glob.glob(os.path.join(HERE, pat)):
        ap = os.path.abspath(p)
        if not ap.startswith(HERE + os.sep):
            raise SystemExit('拒绝删除目录外文件: ' + ap)
        os.remove(ap)
        removed += 1

slot = os.path.join(HERE, '_throwaway')
os.makedirs(slot, exist_ok=True)
moved = 0
for pat in ('_patch*.py', '_diag*.py'):
    for p in glob.glob(os.path.join(HERE, pat)):
        ap = os.path.abspath(p)
        if not ap.startswith(HERE + os.sep):
            raise SystemExit('拒绝移动目录外文件: ' + ap)
        shutil.move(ap, os.path.join(slot, os.path.basename(ap)))
        moved += 1

readme = (
    '# 非交付物\n\n'
    '`_patch*.py` = 编辑 `xcheck.py` 用的一次性改写脚本（改完即弃，留档只为可复现改写过程）。\n'
    '`_diag*.py` = 三次定位假失败的临时诊断（`_diag_xc.py` 找出"单批窗给成 (0,n)"，\n'
    '`_diag_f16.py` 找出"参考的命中表被 k 截断"，`_diag_ref*.py` 用来反证参考里\n'
    '`wrap-nextstart` 格的框架不是"从 px[b+1] 起"）。\n\n'
    '**这些文件不参与任何设计结论，也不要提交。** 真正的交付物在上一级目录：\n'
    '`DESIGN.md` / `SHIM.md` / `vecseg_core.h` / `vecseg_sim_driver.cpp` / `xcheck.py` / `plan_report.py`。\n'
)
with open(os.path.join(slot, 'README.md'), 'w', encoding='utf-8', newline='\n') as f:
    f.write(readme)

print('删除 %d 个生成物，移动 %d 个一次性脚本到 _throwaway/' % (removed, moved))
print('剩余文件:')
for f in sorted(os.listdir(HERE)):
    print('   ', f, '(dir)' if os.path.isdir(os.path.join(HERE, f)) else '')
