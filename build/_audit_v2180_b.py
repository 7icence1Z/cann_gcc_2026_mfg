import re, os, hashlib

NEW = r'ops/radius/v2180-c4-g40'
OLD = r'ops/radius/v2136-c2-thin-unlock'
FILES = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']

print('--- A. 4 uploaded files: size / md5 / CRLF / BOM / >0x7f ---')
for rel in FILES:
    for pkg, tag in ((NEW, 'NEW'), (OLD, 'OLD')):
        p = os.path.join(pkg, rel)
        b = open(p, 'rb').read()
        md5 = hashlib.md5(b).hexdigest().upper()
        crlf = b.count(b'\r\n')
        bom = b[:3] == b'\xef\xbb\xbf'
        print('%-4s %-36s %8d B  md5=%s  CRLF=%d  BOM=%s  <390K=%s'
              % (tag, rel, len(b), md5, crlf, bom, len(b) < 390 * 1024))
    print()

print('--- B. workspace==0 ---')
for pkg, tag in ((NEW, 'NEW'), (OLD, 'OLD')):
    t = open(os.path.join(pkg, 'op_host/radius.cpp'), encoding='utf-8').read()
    for m in re.finditer(r'GetWorkspaceSizes[^\n]*|workspaceSize[^\n;]*;|currentWorkspace[^\n;]*;', t):
        ln = t[:m.start()].count('\n') + 1
        print('  %s L%d: %s' % (tag, ln, m.group(0).strip()[:120]))

print()
print('--- C. RADIUS_PROBE definition / probe hook decl ---')
t = open(os.path.join(NEW, 'op_kernel/radius.cpp'), encoding='utf-8').read()
for m in re.finditer(r'^.*RADIUS_PROBE.*$', t, re.M):
    ln = t[:m.start()].count('\n') + 1
    print('  L%-5d %s' % (ln, m.group(0).strip()[:150]))
print()
for m in re.finditer(r'RadiusProbeHook', t):
    pass
print('  RadiusProbeHook occurrences:', t.count('RadiusProbeHook'))
print('  #define RADIUS_PROBE :', '#define RADIUS_PROBE' in t)
print('  #include lines:')
for m in re.finditer(r'^#include.*$', t, re.M):
    ln = t[:m.start()].count('\n') + 1
    print('    L%-5d %s' % (ln, m.group(0).strip()))
