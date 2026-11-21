"""Extract and refine only the C++ driver from pinned h70; never execute the shell."""
import hashlib
import sys
from pathlib import Path
# Hash of C++ payload, not of shell (line ending transport is normalized).
PIN = "d1eed342b9980dde58db724ff1cbb881543c788ce7e285e095c674007bd7fc5c"
def transform(shell):
    anchor="cat > $S/driver2.cpp <<'EOF'\n"
    assert shell.count(anchor)==1
    s=shell.split(anchor)[1].split('\nEOF\n',1)[0]+'\n'
    if hashlib.sha256(s.encode()).hexdigest()!=PIN:
        raise ValueError("h70 C++ source does not match pin")
    def rep(a,b):
        nonlocal s
        assert s.count(a)==1,a
        s=s.replace(a,b)
    rep('#include <cstdio>','#include <cstdio>\n#include <cmath>\n#include <limits>\n#include <string>')
    rep('    fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET);',
        '    if (fseek(f, 0, SEEK_END)) exit(9);\n    long n = ftell(f);\n    if (n <= 0 || n > 245760 || fseek(f, 0, SEEK_SET)) exit(9);')
    rep('    aclDataType adt = h16 ? ACL_FLOAT16 : ACL_FLOAT;',
        '''    if (!h16 || m!=240 || K!=64 || n!=5800 || D!=2 || r!=0.25 || reps<0 || reps>20000) {
        fprintf(stderr,"only the pinned FP16 D2 fixture is accepted; reps 0=validation only\\n"); return 2;
    }
    aclDataType adt = ACL_FLOAT16;''')
    start=s.index('    char p[512];')
    end=s.index('    int rc',start)
    s=s[:start]+'''    const std::string root=bindir;
    const auto read=[&](const char* name) { return slurp((root+"/"+name).c_str()); };
    auto bx=read("x.bin"), by=read("y.bin"), bpx=read("ptrx.bin"), bpy=read("ptry.bin"), bref=read("ref.bin");
    const int64_t xp[2]={0,n}, yp[2]={0,m};
    if (bx.size()!=23200 || by.size()!=960 || bpx.size()!=16 || bpy.size()!=16 || bref.size()!=245760 ||
        memcmp(bpx.data(),xp,16) || memcmp(bpy.data(),yp,16)) {
        fprintf(stderr,"wrong fixture size or pointers\\n"); return 9;
    }

'''+s[end:]
    start=s.index('    int call_rc = rc;')
    end=s.index('    if (to) aclDestroyTensor',start)
    s=s[:start]+'''    int call_rc=rc;
    for (int i=0; i<5 && call_rc==0; ++i) call_rc=(int)aclnnRadius(ws,wsSize,exec,stream);
    if (call_rc==0) call_rc=(int)aclrtSynchronizeStream(stream);
    std::vector<int64_t> poison(bref.size()/8,std::numeric_limits<int64_t>::min());
    if (call_rc==0) call_rc=(int)aclrtMemcpy(dout,bref.size(),poison.data(),bref.size(),ACL_MEMCPY_HOST_TO_DEVICE);
    if (call_rc==0) call_rc=(int)aclnnRadius(ws,wsSize,exec,stream);
    if (call_rc==0) call_rc=(int)aclrtSynchronizeStream(stream);
    std::vector<char> got(bref.size());
    if (call_rc==0) call_rc=(int)aclrtMemcpy(got.data(),got.size(),dout,got.size(),ACL_MEMCPY_DEVICE_TO_HOST);
    bool verified=(call_rc==0 && got==bref);
    if (verified) {
        const char* path=getenv("OUTBIN"); if (!path) path="verified_out.bin";
        FILE* f=fopen(path,"wb");
        if (!f) verified=false;
        else { const bool full=fwrite(got.data(),1,got.size(),f)==got.size();
               const bool closed=fclose(f)==0; verified=full && closed; }
    }
    std::vector<float> ms_list;
    if (verified && reps>0) {
        aclrtEvent e0=nullptr, e1=nullptr;
        call_rc=(int)aclrtCreateEvent(&e0);
        if (call_rc==0) call_rc=(int)aclrtCreateEvent(&e1);
        for (int i=0; i<reps && call_rc==0; ++i) {
            call_rc=(int)aclrtRecordEvent(e0,stream);
            if (call_rc==0) call_rc=(int)aclnnRadius(ws,wsSize,exec,stream);
            if (call_rc==0) call_rc=(int)aclrtRecordEvent(e1,stream);
            if (call_rc==0) call_rc=(int)aclrtSynchronizeEvent(e1);
            float ms=0.0f;
            if (call_rc==0) call_rc=(int)aclrtEventElapsedTime(&ms,e0,e1);
            if (call_rc==0 && (!std::isfinite(ms) || ms<=0)) call_rc=-3;
            if (call_rc==0) ms_list.push_back(ms);
        }
        if (e0) aclrtDestroyEvent(e0);
        if (e1) aclrtDestroyEvent(e1);
    }
    printf("FRESH_WRITE bytes=%zu verify=%s rc=%d\\n",got.size(),verified?"PASS":"FAIL",call_rc);
    if (verified && call_rc==0 && ms_list.size()==(size_t)reps)
        for (size_t i=0;i<ms_list.size();++i) printf("SAMPLE index=%zu stream_event_us=%.6f\\n",i,ms_list[i]*1000.0);
'''+s[end:]
    rep('    return (call_rc == 0 && bad == 0) ? 0 : 1;',
        '    return (verified && call_rc == 0 && ms_list.size()==(size_t)reps) ? 0 : 1;')
    return s
if __name__=='__main__':
    src=Path(sys.argv[1]).read_text()
    with Path(sys.argv[2]).open('x') as f:
        f.write(transform(src))
