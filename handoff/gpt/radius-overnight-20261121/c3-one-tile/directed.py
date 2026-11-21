from pathlib import Path
import subprocess
import sys
import tempfile
import shutil
import re

def main():
    kit,base,candidate = map(lambda s: Path(s).resolve(),sys.argv[1:])
    cases = []
    for n in (255,256,257,2047,2048,2049):
        for m in (39,41):
            for r, ign, same in ((0.,False,False),(1.,True,False),(100.,True,False)):
                cases.append((f"tile-{n}-{m}-{r}",n,m,2,64,r,"f16",ign,same,4))
    for n in (257,1025,2048):
        cases.append((f"self-{n}",n,n,2,64,1.0,"f16",True,True,4))
    for d,dt in ((3,"f16"),(2,"f32")):
        cases.append((f"control-{d}-{dt}",2048,41,d,64,3.0,dt,True,False,4))
    with tempfile.TemporaryDirectory() as t:
        w=Path(t)/"suite"
        shutil.copytree(kit,w,ignore=shutil.ignore_patterns("work"))
        p=w/"suite.py"
        src,n=re.subn(r"(?ms)^CASES = \[\n.*?^\]",f"CASES = {cases!r}",p.read_text())
        assert n==1
        p.write_text(src)
        old_output=None
        for kernel in (base,candidate):
            subprocess.run([sys.executable,"-B",str(p),"--kernel",str(kernel)],check=True)
            packed={x.name:x.read_bytes() for x in (w/"work/_out").glob("*.B.txt")}
            assert len(packed)==len(cases)
            if old_output is not None:
                assert old_output==packed
            old_output=packed
    print(f"PASS {len(cases)} directed complete two-row CPU V431 vs variant outputs")

if __name__=="__main__":
    main()
