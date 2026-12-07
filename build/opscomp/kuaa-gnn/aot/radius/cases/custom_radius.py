import numpy as np

def radius_golden(x, y, r, max_num_neighbors):
    """Golden for AscendOpTest radius wrapper (4-input form).
    x[N,F] float32, y[M,F] float32, r[1] float32, max_num_neighbors[1] int32.
    Output edge_index[2, M*K] int64 with -1 sentinel padding.
    Semantics: first K x[i] per y[q] with ||x-y||^2 < r^2 in scan order.
    """
    n = x.shape[0]
    m = y.shape[0]
    if x.ndim == 1:
        f = 1
        x = x.reshape(n, 1)
        y = y.reshape(m, 1)
    else:
        f = x.shape[1]
    k = int(max_num_neighbors.reshape(-1)[0]) if max_num_neighbors.size > 0 else 32
    rr = float(r.reshape(-1)[0]) if r.size > 0 else 1.0
    r2 = rr * rr
    out = np.full((2, m * k), -1, dtype=np.int64)
    for q in range(m):
        kept = 0
        for i in range(n):
            if kept >= k:
                break
            diff = x[i].astype(np.float64) - y[q].astype(np.float64)
            d2 = float(np.sum(diff * diff))
            if d2 < r2:
                out[0, q * k + kept] = q
                out[1, q * k + kept] = i
                kept += 1
    return [out]
