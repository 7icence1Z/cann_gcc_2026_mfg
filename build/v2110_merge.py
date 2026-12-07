import hashlib
import pathlib
import shutil

src = pathlib.Path("ops/radius/v2104-combo-c3c6-csr")
dst = pathlib.Path("ops/radius/v2110-combo-us4-c6-runmerge")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)

# 1) op_host/radius.cpp = v2107 host (thinOK / TbH=8) + v2108 kS_h with L113 fixed
host_txt = pathlib.Path("ops/radius/v2107-us4-d3mask-tb8/op_host/radius.cpp").read_text(encoding="utf-8")
old_host_csr = """        const bool csr_shaped = (SMALL_US == 0u) && (bx <= 1u) && (by <= 1u) &&
                                ((d == 2) || (d == 3)) && (num_cores_aiv == 40) &&
                                (n >= 1024) && (n <= 16777216) &&
                                (m >= (kW_h ? 1024 : 512)) && (m <= 131072) &&
                                ((((n >= 4096) && ((f16d2 && (k >= 16)) || (k >= 32))) &&
                                  (k <= 2048) && ((k & 7) == 0)) ||
                                 ((dtype_x == ge::DT_FLOAT) && (d == 2) && (n <= 8192) &&
                                  (k >= 5) && (k <= 31))) &&
                                (r > 0.0f) && (r * r <= 3.402823466e38f);"""

new_host_csr = """        //   [v2108/v2110] kS_h 档：放行 c6 真身 n in [640,8192], k in {8,16,24}, D=2, fp32, m <= 163840
        //   修复 v2108 外层 n>=1024 漏改：改为 (n >= (kS_h ? 640 : 1024))，与 kernel kS 闸一致。
        const bool kS_h = (!kW_h) && (dtype_x == ge::DT_FLOAT) && (d == 2) && (k >= 8) && (k <= 31);
        const bool csr_shaped = (SMALL_US == 0u) && (bx <= 1u) && (by <= 1u) &&
                                ((d == 2) || (d == 3)) && (num_cores_aiv == 40) &&
                                (n >= (kS_h ? 640 : 1024)) && (n <= 16777216) &&
                                (m >= (kW_h ? 1024 : 512)) && (m <= 163840) &&
                                ((((n >= 4096) && ((f16d2 && (k >= 16)) || (k >= 32))) &&
                                  (k <= 2048) && ((k & 7) == 0)) ||
                                 (kS_h && (n >= 640) && (n <= 8192) && (k >= 8) && (k <= 31)) ||
                                 ((dtype_x == ge::DT_FLOAT) && (d == 2) && (n <= 8192) &&
                                  (k >= 5) && (k <= 31))) &&
                                (r > 0.0f) && (r * r <= 3.402823466e38f);"""

assert host_txt.count(old_host_csr) == 1, "old_host_csr not found uniquely"
host_txt = host_txt.replace(old_host_csr, new_host_csr, 1)
(dst / "op_host/radius.cpp").write_text(host_txt, encoding="utf-8", newline="\n")

# 2) op_kernel/radius.cpp = v2107 kernel + v2108 kS hunk + v2106 runmerge+firstk hunk
k_base = pathlib.Path("ops/radius/v2104-combo-c3c6-csr/op_kernel/radius.cpp").read_text(encoding="utf-8")
k_2107 = pathlib.Path("ops/radius/v2107-us4-d3mask-tb8/op_kernel/radius.cpp").read_text(encoding="utf-8")
k_2108 = pathlib.Path("ops/radius/v2108-c6-csr-unlock/op_kernel/radius.cpp").read_text(encoding="utf-8")
k_2106 = pathlib.Path("ops/radius/v2106-csr-runmerge-firstk/op_kernel/radius.cpp").read_text(encoding="utf-8")

def get_between(txt: str, start_m: str, end_m: str) -> str:
    i = txt.index(start_m)
    j = txt.index(end_m, i + len(start_m))
    return txt[i:j]

# Hunk 1: v2108 kS gate
old_k8 = get_between(k_base, "    const bool kW = ((a.k & 7) != 0);", "    if (kW) {")
new_k8 = get_between(k_2108, "    const bool kW = ((a.k & 7) != 0);", "    if (kW) {")
assert k_2107.count(old_k8) == 1, "old_k8 not unique in v2107"
k_merged = k_2107.replace(old_k8, new_k8, 1)

# Hunk 2: v2106 runmerge + first-k
m6_end_marker = "                    } else {\n"
idx_b_s = k_base.index("    int32_t sCell[27]; int32_t sCnt[27];")
idx_n_s = k_2106.index("    // [v2106 · C5-A]")
# Find the exact closing '} else {' after 'pCN[(uint32_t)qi] = (float)(int32_t)cnt;'
p_b = k_base.index("pCN[(uint32_t)qi] = (float)(int32_t)cnt;", idx_b_s)
idx_b_e = k_base.index("                    } else {", p_b)
p_n = k_2106.index("pCN[(uint32_t)qi] = (float)(int32_t)cnt;", idx_n_s)
idx_n_e = k_2106.index("                    } else {", p_n)

old_k6 = k_base[idx_b_s:idx_b_e]
new_k6 = k_2106[idx_n_s:idx_n_e]
assert k_merged.count(old_k6) == 1, "old_k6 not unique in k_merged"
k_merged = k_merged.replace(old_k6, new_k6, 1)

(dst / "op_kernel/radius.cpp").write_text(k_merged, encoding="utf-8", newline="\n")

# Verify sizes & CR count
tot = 0
for rel in [
    "op_host/radius.cpp",
    "op_kernel/radius_tiling.h",
    "op_kernel/radius.cpp",
    "op_kernel/tiling_key_radius.h",
]:
    p = dst / rel
    b = p.read_bytes()
    cr = b.count(b"\r")
    tot += len(b)
    print(f"{rel}: {len(b)} B, CR={cr}, md5={hashlib.md5(b).hexdigest()[:12]}")
print(f"TOTAL 4 files: {tot} B (limit 399360)")
