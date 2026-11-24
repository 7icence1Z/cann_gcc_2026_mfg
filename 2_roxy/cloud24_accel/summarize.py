"""Summarize only successful device comparisons. An unsuccessful job can contain successful cells."""
from pathlib import Path
from collections import defaultdict
import re
import statistics
import csv

root=Path(__file__).parent
def summarize(path):
    results=defaultdict(list)
    key=None
    valid=False
    for line in path.read_text('utf8').splitlines():
        match=re.fullmatch(r'(\w+) ([\d.]+) (v\S+)',line)
        if match:
            key=match.groups()
            valid=False
        if line.startswith('RUN '):
            valid=bool(re.fullmatch(r'RUN rc=0 verify=PASS mismatches=0/[1-9]\d*',line))
        if key and valid:
            t=re.match(r'TIMING n=40 kernel_us median=([0-9.]+)',line)
            if t:
                results[key].append(float(t[1]))
                valid=False
    return results
if __name__=='__main__':
    with (root/'cloud-medians.tsv').open('w',encoding='utf8',newline='') as f:
        out=csv.writer(f,delimiter='\t',lineterminator='\n')
        out.writerow(['source','fixture','radius','variant','median_runs','mean_of_medians_us','individual_medians_us'])
        for p in sorted((root/'evidence').glob('v*-*.txt')):
            for (tag,r,name),vals in summarize(p).items():
                out.writerow([p.name,tag,r,name,len(vals),round(statistics.mean(vals),3),','.join(map(str,vals))])
