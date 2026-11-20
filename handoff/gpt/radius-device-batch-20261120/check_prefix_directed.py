"""Radius prefix: instrumented CPU harness only. Call with path to original 04_sandbox."""
import os
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np

if len(sys.argv) != 3:
    raise SystemExit("usage: python3 -B check_directed.py <04_sandbox> <candidate radius.cpp>")

sandbox = Path(sys.argv[1]).resolve()
base = sandbox / "work" / "radius.cpp"
candidate = Path(sys.argv[2]).resolve(strict=True)
original_argv = sys.argv[:]
sys.argv[:] = sys.argv[:1]
with tempfile.TemporaryDirectory(prefix="dense-prefix-test-") as tmp:
    tmp = Path(tmp)
    shutil.copytree(sandbox, tmp / "sandbox", ignore=shutil.ignore_patterns("_out", "__pycache__"))
    suite = tmp / "sandbox" / "suite.py"
    scope = {"__file__": str(suite)}
    suite_py = suite.read_text(encoding="utf-8")
    assert suite_py.count("sys.exit(main())") == 1
    exec(compile(suite_py.replace("sys.exit(main())", ""), str(suite), "exec"), scope)
    ab = scope["ab"]
    scope["KERNEL"] = str(base.resolve())
    a = scope["compose"](True, "base")
    src = candidate.read_text()
    marker = "                    if (finish) { break; }"
    assert src.count(marker) == 1
    traced = src.replace(marker,
        '                    fprintf(stderr, "PREFIX finish=%d raw=%llu need=%lld q=%lld b=%lld\\n",\n'
        '                            (int)finish, (unsigned long long)selv,\n'
        '                            (long long)need, (long long)(qbase + q), (long long)nbase);\n' + marker)
    scope["KERNEL"] = str(tmp / "directed_radius.cpp")
    Path(scope["KERNEL"]).write_text(traced)
    b = scope["compose"](True, "variant")
    calls = [
        # name, n, d, dtype, k, ign, raw prefix points, additional points, (finished, raw, need, base)
        ("dense-f32", 2048, 2, "f32", 64, False, 128, [], (1,128,64,0)),
        ("dense-f16", 2049, 3, "f16", 64, True, 65, [], (1,65,64,0)),
        ("exact-limit-no-self", 512, 2, "f32", 64, False, 64, [], (1,64,64,0)),
        ("exact-self-falls-back", 512, 2, "f32", 64, True, 64, [128], (0,64,64,0)),
        ("prefix-short-suffix", 2048, 3, "f16", 64, False, 63, [129], (0,63,64,0)),
        ("multi-block-residual", 2560, 2, "f32", 128, False, 64, list(range(2048,2112)), (1,64,64,2048)),
        ("gate-small-tail", 2559, 2, "f32", 128, False, 64, list(range(2048,2112)), None),
        ("padded-tail", 2577, 3, "f16", 128, False, 64, list(range(2048,2112)), (1,64,64,2048)),
        ("nan-in-prefix", 2049, 3, "f32", 64, False, 64, [129], (0,63,64,0)),
    ]
    for name,n,d,dtype,k,ign,u,extra,expected in calls:
        x = np.full((n,d), np.float32(20.0))
        y = np.zeros((1,d), dtype=np.float32)
        x[:u,:] = 0.0
        x[extra,:] = 0.0
        if name == "nan-in-prefix":
            x[0,0] = np.nan
        case = ab.REF._mk_case(x,y,1.0,k,[0,n],[0,1],ignore_same=ign,dtype=dtype)
        ra, ea = ab.run(a,case,str(tmp/"a.txt"))
        rb, eb = ab.run(b,case,str(tmp/"b.txt"))
        assert ra is not None and rb is not None, (name,ea,eb)
        assert ra == rb, (name,ab.cmp_bytes(ra,rb))
        found = [line for line in eb.splitlines() if line.startswith("PREFIX ")]
        if expected is not None:
            f,c,need,i = expected
            assert f"PREFIX finish={f} raw={c} need={need} q=0 b={i}" in found, (name,found)
        else:
            assert not found, (name,found)
        print(f"PASS {name}: {', '.join(found) or 'gate bypass'}")
    print(f"PASS {len(calls)} vector-vs-vector directed cases and expected branch traces.")
