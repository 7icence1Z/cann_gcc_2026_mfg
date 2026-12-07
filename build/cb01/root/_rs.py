import io,re
p=r"ops/radius/v940-c2vec/op_kernel/radius.cpp"
L=io.open(p,encoding="utf-8",newline="").read().split("\n")
# 1-based slice 941..1421 (RadiusGridScan body)
for i in range(940,1421):
    s=L[i]
    if re.search(r"\breturn\b", s):
        print(f"{i+1}: {s.strip()}")
