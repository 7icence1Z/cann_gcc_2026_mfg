import io

p = 'build/v2145_verify.py'
t = io.open(p, encoding='utf-8', newline='').read()
i = t.index('def part3_struct():')
j = t.index('def main():')
new = '''def part3_struct():
    print('\\n=== 3) c5 结构上界（解析，[UNVERIFIED]）：为什么 120 µs 在本架构下到不了 ===')
    print('  ① 每查询 lane 的硬构成（c5-d3-k64 实测，bn=40，128 查询/核；本包 as==al 后）：')
    print('       d² 链 3×Adds(al) + 3×Mul(al) + 2×Add(al)      = 6 912 lane（57%）')
    print('       CompareScalar(al) + GatherMask(al)             = 1 728 lane（14%）')
    print('       逐池毒化 4×Duplicate(al)/格 ÷ 3.07 查询/格      = 1 127 lane（9%）')
    print('       Stage3 直方图归约 / Stage6 行写 / 其余          = 2 069 lane（20%）')
    print('     ⇒ 只有 `al` 能压 d² 链，`al` 实测加权均值 864。')
    print('  ② 几何墙（比 UB 更硬）：3 格一维必须包住半径 r 的球，充分必要条件是 **r <= c**')
    print('       （查询可贴格边，紧的一侧只有 1·c 余量）。实测 c = max(span/G, r) = max(0.0833, 0.1) = 0.1')
    print('       ⇒ 有效分辨率只有每维 10 格（G=12/C=1728 只是容量），C_eff ≈ 1000')
    print('       ⇒ 每格 61.4 点 × 27 邻域 × 58% 非空率 ≈ 958 点 ⇒ 64 对齐后 al = 864')
    print('     ⇒ **r=0.1 时 c 不可能小于 0.1 ⇒ al 不可能低于 ~860，没有下调空间。**')
    print('  ③ 真正的差距 = 864 点 vs 查询自己球里的 258 点（(4/3)π·0.1³·61 440）= **3.35×**')
    print('       我们 11 836 lane/查询 ⇒ 2 731 cycle（实测 194.194 µs）；榜首 67.39 µs ⇒ 约 947 cycle')
    print('     "逐格球筛"能不能压到 258？**不能，闭式反证**：R = r + ½√3·c = 0.1866 ⇒ (R/r)³ = 6.5')
    print('       ⇒ 逐格级超集下界 6.5×258 = 1 677 点 > 现在的 27 格盒 958 点 ⇒ **该方向为负，已否。**')
    print('  ④ 第二道墙（UB）：即便几何允许，`G` 也过不了 UB —— `oPX = 9·ccap·4` B，`ccap >= C = G³`')
    print('       G=12 → C=1728 → 9 表 62.5 KB（现布局 ubEnd 181 280 / 188 KB）')
    print('       G=16 → C=4096 → 9 表 147.5 KB（78% UB）；G=20 → 288 KB（物理不可能）')
    print('     ⇒ C 上限 ≈ 2 000~2 500，与 ② 一起把"调网格"这条最便宜的路彻底封死。')
    print('  ⑤ 结论：c5 在本 CSR 族的地板 ≈ 150~160 µs（~2.3× tbest），**< 120 µs 本族做不到**；')
    print('     唯一到 tbest 量级的是"逐查询早退/层级化"= 换算法族（放弃 nb 批处理经济性），')
    print('     本机没有排序模型与计时 ⇒ 必须先有判题机/千域云探针才能开工。')


'''
t = t[:i] + new + t[j:]
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('patched part3_struct, bytes', len(t.encode('utf-8')))
