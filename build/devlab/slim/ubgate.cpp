// 逐字复刻 v379-slim 里 RadiusGridScan 的 UB 静态布局算式（L808-827），
// 只为回答一个问题：**那条 `if (ubEnd > 188u*1024u) return false;` 到底能不能成立**。
// 若能成立 ⇒ 两条门控臂可达，不许删；恒不成立 ⇒ 门控臂是死代码，删掉只减体积不改语义。
//
// 对齐口径：把 `uint32_t cur` 那几行原样搬过来，只把 `a.n`/`a.k` 那种运行时量去掉
// （它们根本不进 ubEnd 的算式），其余一个字符不改。
#include <cstdint>
#include <cstdio>

constexpr int64_t GRID_QMAX = 512;
constexpr int64_t GRID_NB   = 2048;
#define NRC_GM_PLANE 0

template <int DD>
struct GrdChunk { enum { NB = (int)GRID_NB }; };

template <int DD, bool FP16>
constexpr uint32_t ub_need() {
    const int64_t NB = (int64_t)GrdChunk<DD>::NB;
    const int64_t QM = GRID_QMAX;
    uint32_t cur = 0u;
    const uint32_t LV_MK = (uint32_t)((((NB / 8) + 32) + 31) / 32 * 32);
    cur = ((cur + LV_MK + 63u) & ~63u);
    cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    cur = ((cur + (uint32_t)((DD == 3 ? NB : 1) * 4) + 63u) & ~63u);
    cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    cur = ((cur + (uint32_t)(NRC_GM_PLANE ? 0 : (NB * 4)) + 63u) & ~63u);
    cur = ((cur + (uint32_t)(NRC_GM_PLANE ? 0 : (NB * DD * 4)) + 63u) & ~63u);
    cur = ((cur + (uint32_t)((FP16 && !NRC_GM_PLANE) ? (NB * DD * 2) : 0) + 63u) & ~63u);
    cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    cur = ((cur + (uint32_t)((DD == 3 ? QM : 1) * 4) + 63u) & ~63u);
    cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    return cur;
}

static_assert(ub_need<2, false>() <= 188u * 1024u, "DD=2 fp32 exceeds 188KB");
static_assert(ub_need<3, false>() <= 188u * 1024u, "DD=3 fp32 exceeds 188KB");
static_assert(ub_need<2, true>()  <= 188u * 1024u, "DD=2 fp16 exceeds 188KB");
static_assert(ub_need<3, true>()  <= 188u * 1024u, "DD=3 fp16 exceeds 188KB");

int main() {
    const uint32_t L = 188u * 1024u;
    printf("预算 188 KB = %u B\n", L);
    printf("  DD=2 fp32 ubEnd=%6u B  %6.1f%%  余量 %u B\n", ub_need<2,false>(), 100.0*ub_need<2,false>()/L, L-ub_need<2,false>());
    printf("  DD=3 fp32 ubEnd=%6u B  %6.1f%%  余量 %u B\n", ub_need<3,false>(), 100.0*ub_need<3,false>()/L, L-ub_need<3,false>());
    printf("  DD=2 fp16 ubEnd=%6u B  %6.1f%%  余量 %u B\n", ub_need<2,true>(),  100.0*ub_need<2,true>()/L,  L-ub_need<2,true>());
    printf("  DD=3 fp16 ubEnd=%6u B  %6.1f%%  余量 %u B\n", ub_need<3,true>(),  100.0*ub_need<3,true>()/L,  L-ub_need<3,true>());
    putchar('\n');
    if (ub_need<2,false>() > L || ub_need<3,false>() > L ||
        ub_need<2,true>()  > L || ub_need<3,true>()  > L) {
        printf("VERDICT: 闸门可能成立 ⇒ 门控臂可达，NOT DEAD\n");
        return 1;
    }
    printf("VERDICT: 四个实例的 ubEnd 全部远低于 188 KB ⇒ `return false` 恒不成立\n");
    printf("         ⇒ RadiusVecGateScan / RadiusVecGateScanHalf 不可达（死代码）\n");
    return 0;
}
