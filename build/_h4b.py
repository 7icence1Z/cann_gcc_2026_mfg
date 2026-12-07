import io, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT,'build','v2202_suite'))
import run_suite as rs
for i in range(len(rs.DRVFIX)):
    k,v = rs.DRVFIX[i]
    if 'RadiusRunRange<DD, FP16>(' in v:
        rs.DRVFIX[i] = (k, v.replace('RadiusRunRange<DD, FP16>(','RadiusRunRange<DD, FP16, true, false>('))
kp = os.path.join(ROOT,'ops','radius','v2222-us4-break','op_kernel','radius.cpp')
s = io.open(kp,'r',encoding='utf-8',newline='').read()
frm = 'scXb  = a.px[scB];'
assert s.count(frm)==1, s.count(frm)
io.open(kp,'w',encoding='utf-8',newline='\n').write(s.replace(frm,'scXb  = 0;',1))
try:
    rc = rs.main(['run_suite.py','v2222-us4-break','--keep'])
finally:
    io.open(kp,'w',encoding='utf-8',newline='\n').write(s)
print('restored')
