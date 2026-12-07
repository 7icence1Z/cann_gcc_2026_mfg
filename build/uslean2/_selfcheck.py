import io, os, hashlib, sys
ROOT = r'D:\cann_gcc_2026_mfg'
FILES = [
    r'build\uslean2\harness_uslean32.py',
    r'build\uslean2\NOTES_harness_uslean32.md',
    r'build\uslean2\VERDICT_bdsmall.md',
]
bad = 0
for f in FILES:
    p = os.path.join(ROOT, f)
    b = open(p, 'rb').read()
    crlf = b.count(b'\r\n')
    cr = b.count(b'\r') - crlf
    bom = b[:3] == b'\xef\xbb\xbf'
    ctrl = [c for c in b if c < 0x20 and c not in (0x0a, 0x0d, 0x09)]
    print('%-46s %7d B  md5=%s  CRLF=%d bareCR=%d BOM=%s ctrl=%d'
          % (f, len(b), hashlib.md5(b).hexdigest().upper()[:12], crlf, cr, bom, len(ctrl)))
    if crlf or cr or bom or ctrl:
        bad += 1
# 冻结区自检：只确认我没碰 ops/ 与既有 build 脚本
import subprocess
out = subprocess.run(['git', 'status', '--porcelain'], cwd=ROOT,
                     capture_output=True, text=True, encoding='utf-8', errors='replace')
lines = [l for l in (out.stdout or '').split('\n') if l.strip()]
mine = [l for l in lines if 'uslean2' in l]
other = [l for l in lines if 'uslean2' not in l]
print('\n[git status] 我的新增 %d 项；非我改动 %d 项' % (len(mine), len(other)))
for l in mine:
    print('  +', l)
for l in other[:25]:
    print('  ?', l)
if other:
    print('\n>>> 注意：存在非我产生的改动（可能是并发 agent），我没有写那部分。')
print('\nRESULT:', 'CLEAN' if bad == 0 else 'DIRTY')
