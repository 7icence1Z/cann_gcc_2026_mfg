"""Skip setup only when the v501 dense scan would return all -1."""
import hashlib,sys
from pathlib import Path
PIN='147880f1feb4d3c161d941279cbca2f816b72702'
def build(raw):
    assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()==PIN
    s=raw.decode()
    i=s.index('__aicore__ inline bool RadiusGridScan(')
    j=s.index('__aicore__ inline void RadiusRunRange(',i)
    h,fn,t=s[:i],s[i:j],s[j:]
    def edit(a,b):
        nonlocal fn
        assert fn.count(a)==1,a
        fn=fn.replace(a,b)
    edit('    const bool canScan = (a.r > 0.0f) || (a.r2 > 0.0f);',
         '    const bool canScan = (a.r > 0.0f) || (a.r2 > 0.0f);\n    const bool zeroRadius = (a.r == 0.0f) && (a.r2 == 0.0f);')
    edit('    {\n        const uint32_t st = (uint32_t)(DD * 4);',
         '    if (!zeroRadius) {\n        const uint32_t st = (uint32_t)(DD * 4);')
    edit('    PipeBarrier<PIPE_ALL>();\n    // ===== [v427',
         '    if (!zeroRadius) { PipeBarrier<PIPE_ALL>(); }\n    // ===== [v427')
    a=fn.index('        for (int64_t q = 0; q < nq; ++q) {')
    b=fn.index('\n\n        for (int64_t nbase',a)
    fn=fn[:a] + '        if (!zeroRadius) {\n' + ''.join('    '+line if line.strip() else line for line in fn[a:b].splitlines(keepends=True))+'\n        }'+fn[b:]
    edit('const int64_t cs = (int64_t)qct.GetValue((uint32_t)q);',
         'const int64_t cs = zeroRadius ? 0 : (int64_t)qct.GetValue((uint32_t)q);')
    return (h+fn+t).encode()
if __name__=='__main__':
    a,b=map(Path,sys.argv[1:]); b.write_bytes(build(a.read_bytes()))
