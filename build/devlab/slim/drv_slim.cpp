// slim census driver: 强制实例化真机 Process() 会实例化的全部 4 条 (DD,FP16) 组合。
// 真机 Process()（在 [CORE-END] 之后）就是 `if (d3) RadiusRunSegs<3,T>(...) else <2,T>(...)`，
// 覆盖 (DD,FP16) ∈ {2,3}×{true,false} = 4 条；这里用等价的最小调用把它逼出来。
void slim_drv(RadiusCoreArgs &a, bool d3) {
    RadiusRunRange<2, true>(a);
    RadiusRunRange<3, true>(a);
    RadiusRunRange<2, false>(a);
    RadiusRunRange<3, false>(a);
    (void)d3;
}
