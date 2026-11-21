"""CPU-only mechanism test: repair per-bucket accumulation on exact v504."""
from pathlib import Path
import hashlib,sys
p,out = map(Path,sys.argv[1:])
b=p.read_bytes()
assert hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()=='3755c0048b887bcf53baedcd5658409fb25f3052'
s=b.decode()
def edit(a,b,count=1):
    global s
    assert s.count(a)==count,a
    s=s.replace(a,b)
edit('(2 * F2_NCMAX + 2)', '(3 * F2_NCMAX + 2)',2)
edit('pos.SetValue((uint32_t)c, (int32_t)stx);','''pos.SetValue((uint32_t)c, (int32_t)stx);
            pos.SetValue((uint32_t)(2 * F2_NCMAX + c), 0);''')
edit('const uint32_t stx = (uint32_t)pos.GetValue((uint32_t)c);','''const uint32_t row = (uint32_t)(2 * F2_NCMAX + c);
            const uint32_t used = (uint32_t)pos.GetValue(row);
            if (used == (uint32_t)ln) { continue; }
            const uint32_t stx = (uint32_t)pos.GetValue((uint32_t)c) + used;''')
edit('if ((int64_t)q0 != ln || (int64_t)q1 != ln || (int64_t)q2 != ln) { return false; }','''if (q0 != q1 || q0 != q2 || (uint64_t)used + q0 > (uint64_t)ln) { return false; }
            pos.SetValue(row, (int32_t)((uint64_t)used + q0));''')
edit('    // ================= ④ 查询','''    for (int64_t c = 0; c < ns; ++c) {
        if (pos.GetValue((uint32_t)(2 * F2_NCMAX + c)) != pos.GetValue((uint32_t)(F2_NCMAX + c))) {
            return false;
        }
    }
    // ================= ④ 查询''')
out.write_bytes(s.encode())
