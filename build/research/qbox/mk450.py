import io, os, shutil

src = r'ops/radius/v449-aicnodef'
dst = r'ops/radius/v450-aicuserws'
if os.path.isdir(dst):
    shutil.rmtree(dst)
shutil.copytree(src, dst)

k = os.path.join(dst, 'op_kernel', 'radius.cpp')
s = io.open(k, encoding='utf-8', errors='surrogateescape', newline='').read()

old = '        radprobe::AicBody(workspace);        // [v441] AIC arm\n'
new = ('        // [v450] AIC arm: the raw `workspace` kernel argument is the SYSTEM/KFC base;\n'
       '        //        user data must start at GetUserWorkspace(workspace) == kfc_base + RESERVED_WORKSPACE.\n'
       '        //        v441..v449 all passed the raw base => MTE invalid GM address (errcode 0x800000).\n'
       '        radprobe::AicBody(GetUserWorkspace(workspace));\n')
if s.count(old) != 1:
    print('MARKER NOT FOUND exactly once:', s.count(old))
    raise SystemExit(1)
s = s.replace(old, new)
io.open(k, 'w', encoding='utf-8', errors='surrogateescape', newline='\n').write(s)

t = io.open(k, encoding='utf-8', errors='surrogateescape', newline='').read()
print('GetUserWorkspace calls:', t.count('GetUserWorkspace'))
print('brace balance:', t.count('{') - t.count('}'))
print('--- MIX arm ---')
L = t.split('\n')
for x in L[1762:1778]:
    print('  ', x)
