import io
p = r"build\v414_faith\gen_kernel.py"
s = io.open(p, encoding="utf-8", newline="").read()

# --- 1. tiling: add bx/by ---
old = """    uint32_t ignSame;   // ignore_same_index
    float    r;         // original radius (CORE gate uses r>0)"""
new = """    uint32_t ignSame;   // ignore_same_index
    uint32_t bx;        // x batches   (1 = single batch, ptr_x unused)
    uint32_t by;        // y batches   (1 = single batch, ptr_y unused)
    float    r;         // original radius (CORE gate uses r>0)"""
assert s.count(old) == 1
s = s.replace(old, new)

# --- 2. shell signature + args: px/py/bx/by/seg + probe/bhead exactly as v373 SetTiling ---
old = """template <int DD, bool FP16>
__aicore__ inline void RadiusFaithRun(const RadiusFaithTilingData &td,
                                      GM_ADDR x, GM_ADDR y, GM_ADDR out)
{"""
new = """template <int DD, bool FP16>
__aicore__ inline void RadiusFaithRun(const RadiusFaithTilingData &td,
                                      GM_ADDR x, GM_ADDR y, GM_ADDR px, GM_ADDR py,
                                      GM_ADDR out)
{"""
assert s.count(old) == 1
s = s.replace(old, new)

old = """    a.by = 1;
    a.bx = 1;"""
new = """    a.by = static_cast<int64_t>(td.by);
    a.bx = static_cast<int64_t>(td.bx);"""
assert s.count(old) == 1
s = s.replace(old, new)

old = """    a.px = nullptr;   // seg == false: never dereferenced
    a.py = nullptr;
    a.seg = false;
    a.probe = false;
    a.bhead = false;"""
new = """    a.px = reinterpret_cast<__gm__ int64_t *>(px);   // only read when seg
    a.py = reinterpret_cast<__gm__ int64_t *>(py);
    // v373 SetTiling(), copied verbatim (CORE L1386-L1417) so the multi-batch
    // cells take the *same* scan path the judge takes.
    a.seg = (td.bx > 1u) || (td.by > 1u);
    const bool gate322 = ((td.bx > 1u || td.by > 1u) &&
                          (td.isFp16 != 0u || td.k >= 64u || td.d >= 3u) &&
                          td.n < 131072u);
    a.probe = !(td.bx <= 1u && td.by <= 1u && td.m * td.k == 2400u) && !gate322;
    a.bhead = gate322;"""
assert s.count(old) == 1
s = s.replace(old, new)

# --- 3. entry: 7 GM_ADDRs, forward px/py ---
old = """extern "C" __global__ __aicore__ void {fn}(GM_ADDR x, GM_ADDR y, GM_ADDR out,
                                           GM_ADDR workspace, GM_ADDR tiling)"""
new = """extern "C" __global__ __aicore__ void {fn}(GM_ADDR x, GM_ADDR y,
                                           GM_ADDR ptr_x, GM_ADDR ptr_y,
                                           GM_ADDR out, GM_ADDR workspace,
                                           GM_ADDR tiling)"""
assert s.count(old) == 1
s = s.replace(old, new)
s = s.replace("RadiusFaithRun<3, true>(td, x, y, out)", "RadiusFaithRun<3, true>(td, x, y, ptr_x, ptr_y, out)")
s = s.replace("RadiusFaithRun<2, true>(td, x, y, out)", "RadiusFaithRun<2, true>(td, x, y, ptr_x, ptr_y, out)")
s = s.replace("RadiusFaithRun<3, false>(td, x, y, out)", "RadiusFaithRun<3, false>(td, x, y, ptr_x, ptr_y, out)")
s = s.replace("RadiusFaithRun<2, false>(td, x, y, out)", "RadiusFaithRun<2, false>(td, x, y, ptr_x, ptr_y, out)")

io.open(p, "w", encoding="utf-8", newline="").write(s)
print("kernel template patched")
