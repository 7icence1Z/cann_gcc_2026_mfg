import os, sys, struct, subprocess
import numpy as np

def f32_to_bf16_u16(arr_f32):
    u32 = arr_f32.astype(np.float32).view(np.uint32)
    # Round-to-nearest-even to bf16
    rounding = ((u32 >> 16) & 1) + 0x7FFF
    return ((u32 + rounding) >> 16).astype(np.uint16)

def bf16_u16_to_f32(u16):
    return (u16.astype(np.uint32) << 16).view(np.float32)

def ref_radius(x_f32, y_f32, ptr_x, ptr_y, r, K, ign, closed_win=True):
    M = y_f32.shape[0]
    N = x_f32.shape[0]
    out = np.full((2, M * K), -1, dtype=np.int64)
    if M == 0 or K == 0 or r <= 0.0:
        return out
    r2 = np.float32(r) * np.float32(r)
    bx = len(ptr_x) - 1
    by = len(ptr_y) - 1
    seg = (bx > 1) or (by > 1)
    for i in range(M):
        if seg:
            b = int(np.searchsorted(ptr_y[1:], i, side="right"))
            if b >= by: b = by - 1
            if b < bx:
                xb = max(0, int(ptr_x[b]))
                xe = min(N, int(ptr_x[b + 1]))
            else:
                xb, xe = 0, 0
        else:
            xb, xe = 0, N
        cnt = 0
        for j in range(xb, xe):
            if ign and j == i:
                continue
            diff = x_f32[j] - y_f32[i]
            d2 = np.float32(0.0)
            for t in range(diff.shape[0]):
                d2 = np.float32(d2 + np.float32(diff[t]) * np.float32(diff[t]))
            if d2 <= r2:
                out[0, i * K + cnt] = i
                out[1, i * K + cnt] = j
                cnt += 1
                if cnt == K:
                    break
    return out

base = "/workspace/p0_v2640bf16/tests"
os.makedirs(base, exist_ok=True)
rng = np.random.default_rng(20261207)

cases = [
    ("bf16_single_d2", "bf16", 64, 128, 2, 16, 0.5, False, [0, 128], [0, 64], 0),
    ("bf16_single_d3", "bf16", 75, 200, 3, 32, 0.7, True,  [0, 200], [0, 75], 0),
    ("bf16_multi_d2",  "bf16", 40, 100, 2, 8,  0.6, False, [0, 30, 30, 70, 100], [0, 10, 20, 30, 40], 8),
    ("bf16_multi_d4",  "bf16", 32, 80,  4, 12, 1.0, True,  [0, 40, 80], [0, 16, 32], 16),
    ("bf16_r0",        "bf16", 20, 50,  3, 8,  0.0, False, [0, 50], [0, 20], 0),
    ("fp16_single_d3", "fp16", 75, 160, 3, 32, 0.6, False, [0, 160], [0, 75], 0),
    ("fp32_single_d2", "fp32", 64, 128, 2, 16, 0.5, True,  [0, 128], [0, 64], 0),
    ("fp32_multi_d3",  "fp32", 50, 120, 3, 10, 0.8, False, [0, 40, 80, 120], [0, 20, 35, 50], 24),
]

drv = "/workspace/p0_v2640bf16/driver_bf16"
fails = 0
for name, dt, M, N, D, K, r, ign, px, py, off in cases:
    d = os.path.join(base, name)
    os.makedirs(d, exist_ok=True)
    x0 = rng.uniform(-1.0, 1.0, size=(N, D)).astype(np.float32)
    y0 = rng.uniform(-1.0, 1.0, size=(M, D)).astype(np.float32)
    if dt == "bf16":
        xb = f32_to_bf16_u16(x0); yb = f32_to_bf16_u16(y0)
        xf = bf16_u16_to_f32(xb); yf = bf16_u16_to_f32(yb)
        xb.tofile(os.path.join(d, "x.bin")); yb.tofile(os.path.join(d, "y.bin"))
    elif dt == "fp16":
        xh = x0.astype(np.float16); yh = y0.astype(np.float16)
        xf = xh.astype(np.float32); yf = yh.astype(np.float32)
        xh.tofile(os.path.join(d, "x.bin")); yh.tofile(os.path.join(d, "y.bin"))
    else:
        xf = x0; yf = y0
        xf.tofile(os.path.join(d, "x.bin")); yf.tofile(os.path.join(d, "y.bin"))
    np.array(px, dtype=np.int64).tofile(os.path.join(d, "ptrx.bin"))
    np.array(py, dtype=np.int64).tofile(os.path.join(d, "ptry.bin"))
    ref = ref_radius(xf, yf, px, py, r, K, ign)
    ref.tofile(os.path.join(d, "ref.bin"))
    cmd = ["bash", "/workspace/devlab_p0_1206/run_one.sh", "p0v2640bf16",
           drv, str(M), str(K), str(N), str(D), str(r), d, dt, "1" if ign else "0", str(off)]
    p = subprocess.run(cmd, capture_output=True, text=True)
    print(p.stdout.strip())
    if p.returncode != 0 or "EXIT_CODE=0" not in p.stdout:
        print("ERR:", p.stderr.strip())
        fails += 1

print("TOTAL_FAILS=", fails)
sys.exit(1 if fails else 0)
