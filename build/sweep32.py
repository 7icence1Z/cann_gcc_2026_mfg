import io
for p, rng in [("docs/research/shape_recon.md", (1, 40)), ("docs/research/robustness_matrix.md", (70, 95))]:
    L = io.open(p, encoding="utf-8").read().splitlines()
    print("="*20, p)
    for n in range(rng[0], min(rng[1], len(L)) + 1):
        print(f"{n}: {L[n-1][:160]}")
