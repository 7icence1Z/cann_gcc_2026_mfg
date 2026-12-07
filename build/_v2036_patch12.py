# -*- coding: utf-8 -*-
# [v2036 patch12] 修 patch11 的漏：R 列表从未被应用（只跑了 8.1/9/14 三段 splice）。
#   ① 先还原 NOTES 到 patch11 之前的备份；② 给 patch11 补上 for old,new in R 的循环；③ 重跑。
import io
import shutil

BK = 'build/v2036_c6_ubxband/NOTES_v2036_backup.md'
DST = 'ops/radius/v2036-c6-ubxband/NOTES.md'
shutil.copyfile(BK, DST)
n = len(io.open(DST, encoding='utf-8', newline='').read())
print('restored NOTES bytes', n)
assert 'R.append' in io.open('build/_v2036_patch11.py', encoding='utf-8').read()

P11 = 'build/_v2036_patch11.py'
s = io.open(P11, encoding='utf-8').read()
ANCH = '# ---- 8.1 \u8868\u6574\u5757\u66ff\u6362 ----'
assert s.count(ANCH) == 1, s.count(ANCH)
LOOP = ('# ---- \u9010\u6761\u5e94\u7528\uff08\u6bcf\u6761\u5fc5\u987b\u547d\u4e2d\u6070\u597d\u4e00\u6b21\uff09----\n'
        'for old, new in R:\n'
        "    _c = s.count(old)\n"
        "    assert _c == 1, ('NOTES \u547d\u4e2d %d \u6b21: %r' % (_c, old[:70]))\n"
        '    s = s.replace(old, new)\n\n')
s = s.replace(ANCH, LOOP + ANCH)
io.open(P11, 'w', encoding='utf-8', newline='\n').write(s)
print('patch11 patched; has loop:', 'for old, new in R:' in s)
print('RESULT(patch12): OK')
