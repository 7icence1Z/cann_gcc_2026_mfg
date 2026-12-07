import io, shutil, os
src='build/us4fast/verify_us4.py'
dst='build/v2605/verify_us4.py'
s=io.open(src,encoding='utf-8',newline='').read()
assert 'PKG = "v2596-us4fast"' in s
s=s.replace('PKG = "v2596-us4fast"','PKG = "v2605-us4-break5"')
io.open(dst,'w',encoding='utf-8',newline='\n').write(s)
shutil.copyfile('build/us4fast/sort_stub.h','build/v2605/sort_stub.h')
print('ok')
