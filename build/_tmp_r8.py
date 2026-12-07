import io,sys,re
sys.stdout.reconfigure(encoding="utf-8")
L=io.open("ops/radius/v2163-us4-clean/op_kernel/radius.cpp",encoding="utf-8").read().split("\n")
def dump(a,b,tag):
    print("==== %s L%d-%d"%(tag,a,b))
    for i in range(a-1,b):
        t=L[i]; st=t.strip()
        if not st or st.startswith("//"): continue
        print("%5d|%s"%(i+1,t.rstrip()[:114]))
dump(2489,2508,"刀3b 上移")
dump(2570,2582,"缓存变量")
dump(2662,2695,"刀2a 预填合并 + 刀4")
dump(2725,2745,"刀2c 窗号缓存")
dump(2778,2805,"刀2b alOK 发布")
dump(2852,2872,"收尾：应为 float 六 op 链")
