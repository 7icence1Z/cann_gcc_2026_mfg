"""Compile the emitted kernel block against an idealized host shim (not CANN)."""
import pathlib, subprocess, sys, tempfile
import gen_qbox_pack_smoke as p

PRE=r"""
#include <cstdio>
#include <cstdint>
#include <cassert>
#include <cstring>
alignas(64) uint8_t data[65536];
enum class TPosition { VECCALC };
const int PIPE_ALL=0,PIPE_V=1;
template<int> void PipeBarrier(){}
template<class T> struct LocalTensor {
    uint32_t byte,len;
    LocalTensor(TPosition,uint32_t a,uint32_t n):byte(a),len(n){
        assert(a%32==0u&&a+n*sizeof(T)<=sizeof(data));
    }
    void SetValue(uint32_t j,T v) const {
        assert(j<len);std::memcpy(data+byte+j*sizeof(T),&v,sizeof v);
    }
    T GetValue(uint32_t j) const {
        assert(j<len);T v;std::memcpy(&v,data+byte+j*sizeof(T),sizeof v);return v;
    }
    template<class U> LocalTensor<U> ReinterpretCast() const{
        return LocalTensor<U>(TPosition::VECCALC,byte,len*sizeof(T)/sizeof(U));
    }
};
struct GatherMaskParams{int a,b,c,d;};
void GatherMask(LocalTensor<int32_t> dst,LocalTensor<int32_t> src,
                LocalTensor<uint32_t> mask,bool reduce,uint32_t n,
                GatherMaskParams,uint64_t& got){
    assert(reduce && got==0 && n<=src.len);
    for(uint32_t j=0;j<n;++j)if((mask.GetValue(j/32)>>(j%32))&1)
        dst.SetValue(got++,src.GetValue(j));
}
constexpr uint32_t BUFSIZE=481*64;
int64_t p0[BUFSIZE];int32_t p1[BUFSIZE];
void kernel(){
    constexpr uint32_t oM8=0,oQPC=256,NB=2048,m=481,kk=64,mode=23;
    LocalTensor<float> c0(TPosition::VECCALC,25024,NB),c1(TPosition::VECCALC,33216,NB);
    LocalTensor<int32_t> ixb(TPosition::VECCALC,41408,NB);
"""
POST=r"""
}
int main(){
    kernel();
    for(int i=0;i<5*6148;i++) assert(p0[i]==p1[i]);
    FILE*f=fopen("out.bin","wb");size_t w=fwrite(p0,sizeof(*p0),5*6148,f);fclose(f);return w==5*6148?0:1;
}
"""
with tempfile.TemporaryDirectory() as d:
    tmp=pathlib.Path(d)
    subprocess.run([sys.executable,"-c",p.DATA,d],check=True)
    (tmp/"a.cpp").write_text(PRE+p.KERNEL+POST)
    subprocess.run(["g++","-std=c++17","-Wall","-Wextra","-Werror","-O2",
                    str(tmp/"a.cpp"),"-o",str(tmp/"a")],check=True)
    subprocess.run([str(tmp/"a")],cwd=str(tmp),check=True)
    assert (tmp/"out.bin").read_bytes()==(tmp/"qbox_ref.bin").read_bytes()
    print("BITEXACT 5 × 6148 records in BOTH diagnostic rows (CPU mock)")
