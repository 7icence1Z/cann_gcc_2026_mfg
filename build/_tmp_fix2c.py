import io
p=r"build\v2158_fix2b.py"
s=io.open(p,encoding="utf-8").read()
# 预填改成「本 tile 的行」：起址 q0*kk8，长度 rem*kk8（两者都恒为 8 的倍数）
old="""        Duplicate(o1i, (int32_t)-1, (uint32_t)tot8i);"""
new="""        Duplicate(o1i[(uint32_t)(q0 * kk8)], (int32_t)-1, (uint32_t)(rem * kk8i));"""
assert old in s; s=s.replace(old,new)
old2=u"""        //   本包改成进循环前**一次**覆盖 `[0, nq*kk8)`："""
new2=u"""        //   本包改成**每 tile 一次**覆盖本 tile 负责的那几行 `[q0*kk8, (q0+rem)*kk8)`："""
assert old2 in s; s=s.replace(old2,new2)
old3=u"""        //     ① 起址 = 0、长度 = `tot8i = nq*kk8`（`kk8 = ceil8(kk)` 恒为 8 的倍数）"""
new3=u"""        //     ① 起址 = `q0*kk8`、长度 = `rem*kk8`（`kk8 = ceil8(kk)` 恒为 8 的倍数）"""
assert old3 in s; s=s.replace(old3,new3)
old4=u"""        //     ② `nq` 条向量指令降成 1 条；"""
new4=u"""        //     ② `rem` 条逐查询向量指令降成 **1** 条（`rem` 可达 `nq`）；
        //        注意**不能**提到 tile 循环外做一次整段：`q0` 是 tile 基址，外面一次预填会在
        //        第二个 tile 把**上一个 tile 已发布的行**重新刷成 `-1`（本包第一稿的真 bug）。"""
assert old4 in s; s=s.replace(old4,new4)
io.open(p,"w",encoding="utf-8",newline="\n").write(s)
print("patched generator")
