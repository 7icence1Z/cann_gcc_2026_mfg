import io, os, hashlib
P = r"ops/radius/v2098-us4-break6"
C = r"ops/radius/v2103-c6-csr-k8plus"
def rd(p):
    with open(p, 'rb') as f: return f.read()
tot = 0
for root, dirs, files in os.walk(C):
    for fn in sorted(files):
        p = os.path.join(root, fn); b = rd(p); tot += len(b)
        rel = os.path.relpath(p, C).replace('\\','/')
        print('%-28s %7d B  CRLF=%d  md5=%s' % (rel, len(b), b.count(b'\r\n'), hashlib.md5(b).hexdigest()[:16]))
print('TOTAL upload size = %d B (%.1f KB), limit 390 KB' % (tot, tot/1024.0))
print('--- 未改动文件 vs parent ---')
for rel in ('op_kernel/radius_tiling.h','op_kernel/tiling_key_radius.h'):
    a = rd(os.path.join(P, rel)); b = rd(os.path.join(C, rel))
    print('%-28s same=%s' % (rel, a==b))
print('--- 行数 / 差分 ---')
import difflib
for rel in ('op_kernel/radius.cpp','op_host/radius.cpp'):
    a = rd(os.path.join(P, rel)).decode('utf-8').split('\n')
    b = rd(os.path.join(C, rel)).decode('utf-8').split('\n')
    add = sum(1 for l in difflib.unified_diff(a,b,n=0) if l.startswith('+') and not l.startswith('+++'))
    rem = sum(1 for l in difflib.unified_diff(a,b,n=0) if l.startswith('-') and not l.startswith('---'))
    print('%-22s lines %d -> %d   +%d / -%d' % (rel, len(a), len(b), add, rem))
print('--- 红线扫描 ---')
kb = rd(os.path.join(C,'op_kernel/radius.cpp')).decode('utf-8')
for pat in ('Muls<int32', 'Duplicate<int64_t>', '(float)(uint', 'RadiusDupI64'):
    print('  %-22s count=%d' % (pat, kb.count(pat)))
import re
u2f = re.findall(r'\(float\)\([^)\n]*\)', kb)
bad = [s for s in u2f if re.search(r'(uint|Cnt|Off|Slots|tot|Tot)\w*', s)]
print('  (float)(...) 可疑项:', bad if bad else 'none')
