// 自动生成，勿手改（build/research/entry3/mock_compile.py）
#include <cstdint>
#define __gm__
#define __aicore__
#define GM_ADDR void *
struct RadiusTilingData {
    uint32_t n;         // x 的点数
    uint32_t m;         // y 的查询数
    uint32_t d;         // 坐标维度，2 或 3
    uint32_t k;         // max_num_neighbors（每查询槽位数）
    uint32_t bx;        // x 的 batch 数（Rx - 1）
    uint32_t by;        // y 的 batch 数（Ry - 1）
    uint32_t isFp16;    // 1 = x/y 为 float16，0 = float32
    uint32_t ignoreSame;// 1 = 剔除 x 全局序号 == 查询全局序号 的配对
    float r2;           // r * r（float32）
    float r;            // 原始 r（r <= 0 时整段 -1，见题面维度约束）
    // [v319] 计时尺子权重：host 按 shape 门控算出 2^bit 之和（0 = 不烧时间）。
    //   放在末尾 = 只追加不重排，ABI 与 v318 的前缀逐字节一致。
    uint32_t spin;
    // [v325] 查询分块（一次读点、QB 条查询复用的倒置扫描）：
    //   0 = 保持 v324 的逐查询扫描；1/2/4/8 = 每条点服务多少条查询。
    //   只对 !seg（单批）路径生效，且**只改读侧复用与循环次序**，不改每查询的 j 升序
    //   ⇒ 输出与 v324 逐字节相同（本地 A/B 已证）。
    uint32_t qblk;
};
void entry(void *tiling) {
    __gm__ RadiusTilingData *td_g = reinterpret_cast<__gm__ RadiusTilingData *>(tiling);
    RadiusTilingData tiling_data;
    tiling_data.n = td_g->n;
    tiling_data.m = td_g->m;
    tiling_data.d = td_g->d;
    tiling_data.k = td_g->k;
    tiling_data.bx = td_g->bx;
    tiling_data.by = td_g->by;
    tiling_data.isFp16 = td_g->isFp16;
    tiling_data.ignoreSame = td_g->ignoreSame;
    tiling_data.r2 = td_g->r2;
    tiling_data.r = td_g->r;
    tiling_data.spin = td_g->spin;
    tiling_data.qblk = td_g->qblk;
    (void)tiling_data;
}
