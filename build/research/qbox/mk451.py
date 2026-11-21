import io, os, shutil

src = r'ops/radius/v450-aicuserws'
dst = r'ops/radius/v451-aicnoop'
if os.path.isdir(dst):
    shutil.rmtree(dst)
shutil.copytree(src, dst)

k = os.path.join(dst, 'op_kernel', 'radius.cpp')
s = io.open(k, encoding='utf-8', errors='surrogateescape', newline='').read()

old = '        radprobe::AicBody(GetUserWorkspace(workspace));\n'
new = ('        // [v451] AIC arm is now a no-op, but it still runs AFTER the prologue\n'
       '        //        (KERNEL_TASK_TYPE_DEFAULT + GET_TILING_DATA_WITH_STRUCT).\n'
       '        //        PASS => the prologue is fine on the AIC and the fault is inside AicBody.\n'
       '        //        RE at the same pc (+0x174) => the tiling DMA itself is what faults on AIC.\n'
       '        (void)workspace;\n')
if s.count(old) != 1:
    print('MARKER NOT FOUND:', s.count(old))
    raise SystemExit(1)
s = s.replace(old, new)
io.open(k, 'w', encoding='utf-8', errors='surrogateescape', newline='\n').write(s)

t = io.open(k, encoding='utf-8', errors='surrogateescape', newline='').read()
print('AicBody calls:', t.count('AicBody(GetUserWorkspace'), '| braces:', t.count('{') - t.count('}'))
L = t.split('\n')
for x in L[1762:1782]:
    print('  ', x)
