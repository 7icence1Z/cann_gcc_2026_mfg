
import re
for pkg in ["v2564-nettabcap","v2523-c4dbl"]:
    p=r"ops/radius/%s/op_kernel/radius.cpp"%pkg
    txt=open(p,encoding="utf-8",newline="").read()
    lines=txt.split("\n")
    print("=====",pkg,"lines",len(lines))
    for i,l in enumerate(lines):
        if re.search(r"\b(bool|void)\s+Radius(QueryCells|GlobalCSR|GridScan|Tile4Scan|UbDirect|VecGateScan|SmallDirect|RunSegVec|RunRangeBlocked|ScanQuery|SortPoolG|CsrCidInt)\b", l):
            print(i+1, l.strip()[:120])
