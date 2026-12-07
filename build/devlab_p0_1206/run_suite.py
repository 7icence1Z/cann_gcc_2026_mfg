"""Run the full fixture suite against one built Radius package.

usage: python3 run_suite.py <tag> <driver> <out.json> [prefix]
"""
import json
import subprocess
import sys

TAG = sys.argv[1]
DRIVER = sys.argv[2]
OUTJSON = sys.argv[3]
PREFIX = sys.argv[4] if len(sys.argv) > 4 else ""
ROOT = "/workspace/devlab_p0_1206"
CASES = json.load(open(ROOT + "/suite/cases.json"))
BINS = ROOT + "/suite/bins"


def fmt_r(r):
    return "%.9g" % r


rows = []
for c in CASES:
    if PREFIX and not c["name"].startswith(PREFIX):
        continue
    bindir = BINS + "/" + c["name"]
    cmd = [DRIVER, str(c["m"]), str(c["k"]), str(c["n"]), str(c["d"]),
           fmt_r(c["r"]), "1", bindir, c["dt"],
           "1" if c["ign"] else "0", str(c["out_off"])]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        out = p.stdout + ("\n" + p.stderr if p.stderr else "")
        rc = p.returncode
    except subprocess.TimeoutExpired:
        out, rc = "TIMEOUT", -9
    verify = "?"
    mism = -1
    align = None
    ptrchk = None
    msg = ""
    for line in out.splitlines():
        if line.startswith("RUN "):
            for tok in line.split():
                if tok.startswith("verify="):
                    verify = tok.split("=", 1)[1]
                elif tok.startswith("mismatches="):
                    mism = int(tok.split("=", 1)[1].split("/")[0])
        elif line.startswith("OUT_BASE_ALIGN="):
            align = int(line.split("=", 1)[1])
        elif line.startswith("PTR_H2D_CHECK="):
            ptrchk = int(line.split("=", 1)[1])
        elif line.startswith("MSG:"):
            msg = line[4:].strip()
    row = dict(name=c["name"], n=c["n"], m=c["m"], d=c["d"], k=c["k"], r=c["r"],
               dt=c["dt"], ign=c["ign"], off=c["out_off"], verify=verify,
               mismatches=mism, rc=rc, align=align, ptrchk=ptrchk,
               fill=c["fill"], margin=c["margin"], msg=msg,
               raw=(out[-3000:] if verify != "PASS" else ""))
    rows.append(row)
    print("%-30s %-4s mm=%-5d rc=%-3d align=%-2s ptr=%s fill=%.2f"
          % (c["name"], verify, mism, rc, str(align), ptrchk, c["fill"]))
    if msg:
        print("   MSG", msg)

npass = sum(1 for r in rows if r["verify"] == "PASS")
nfail = sum(1 for r in rows if r["verify"] == "FAIL")
nskip = len(rows) - npass - nfail
summary = dict(tag=TAG, driver=DRIVER, total=len(rows), passed=npass,
               failed=nfail, skipped=nskip,
               rc_nonzero=sum(1 for r in rows if r["rc"] != 0),
               ptrchk_fail=sum(1 for r in rows if r["ptrchk"] == 0),
               fails=[r["name"] for r in rows if r["verify"] != "PASS"],
               rows=rows)
json.dump(summary, open(OUTJSON, "w"), indent=1)
print("SUMMARY tag=%s total=%d pass=%d fail=%d skip=%d ptrchk_fail=%d"
      % (TAG, len(rows), npass, nfail, nskip,
         summary["ptrchk_fail"]))
