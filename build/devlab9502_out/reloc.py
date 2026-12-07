import numpy as np, sys, os, shutil
# reloc.py <bindir> <outdir> <m> <K> : rewrite ref.bin so x index is BATCH-LOCAL (j - ptr_x[b])
b, out, m, K = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
os.makedirs(out, exist_ok=True)
for f in os.listdir(b):
    shutil.copyfile(os.path.join(b, f), os.path.join(out, f))
px = np.fromfile(os.path.join(b, 'ptrx.bin'), dtype=np.int64)
py = np.fromfile(os.path.join(b, 'ptry.bin'), dtype=np.int64)
ref = np.fromfile(os.path.join(b, 'ref.bin'), dtype=np.int64).reshape(m, K, 2).copy()
nb = len(py) - 1
tot = int(py[-1] - py[0]) if nb > 0 else m
print('nb=%d px=%s py=%s rows_in_ref=%d' % (nb, px.tolist(), py.tolist(), tot))
for bi in range(nb):
    q = int(px[bi])
    for i in range(int(py[bi]), int(py[bi + 1])):
        sel = ref[i, :, 1] >= 0
        ref[i, sel, 1] -= q
ref.reshape(-1).tofile(os.path.join(out, 'ref.bin'))
print('wrote', out)
