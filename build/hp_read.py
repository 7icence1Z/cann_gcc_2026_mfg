import io, sys
p = r'D:\cann_gcc_2026_mfg\build\_qt4_out.txt'
b = open(p, 'rb').read()
if b[:2] == b'\xff\xfe':
    t = b.decode('utf-16-le')
else:
    t = b.decode('utf-8')
t = t.replace('\r\n', '\n').replace('\r', '\n')
sys.stdout.write(t)
