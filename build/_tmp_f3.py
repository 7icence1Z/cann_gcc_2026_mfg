
import re
f=r"ops/radius/v2486-c4qtile/op_kernel/radius.cpp"
t=open(f,encoding="utf-8",newline="").read(); L=t.split("\n")
print("lines",len(L))
for i,l in enumerate(L):
    if re.search(r"\b(bool|void)\s+Radius(QueryCells|GlobalCSR|GridScan|Tile4Scan|UbDirect|VecGateScan|SmallDirect|RunSegVec|ScanQuery|SortPoolG|CellRows|CellGroup|CellExact)\b", l):
        print(i+1, l.strip()[:110])
