"""Run all 5 targeted verification suites (v2111..v2115) against v2116-t29-combo."""
import os, sys, subprocess, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "build" / "v2116_verify"
OUT.mkdir(parents=True, exist_ok=True)
PKG = "v2116-t29-combo"

specs = [
    ("v2111", "v2111-us4-c2c8-segrot", "v2111_verify", "v2116_s11"),
    ("v2112", "v2112-c5-qtail-g12",    "v2112_verify", "v2116_s12"),
    ("v2113", "v2113-c4-csr-fast",     "v2113_verify_out", "v2116_s13"),
    ("v2114", "v2114-c6-csr-true",     "v2114_verify", "v2116_s14"),
    ("v2115", "v2115-us4-floor-break", "v2115_verify_out", "v2116_s15"),
]

# Run suites sequentially or via subprocess
env = os.environ.copy()
env["PYTHONUTF8"] = "1"
env["PYTHONIOENCODING"] = "utf-8"

failed = []
for name, old_pkg, old_out, new_out in specs:
    src = (ROOT / "build" / f"{name}_verify.py").read_text(encoding="utf-8")
    src = src.replace(old_pkg, PKG)
    src = src.replace(old_out, new_out)
    if name == "v2113":
        src = src.replace("v2113off_verify_out", "v2116_s13off")
    # Save temp runner in build/ so HERE == build/
    tmp = ROOT / "build" / f"v2116_run_{name}.py"
    tmp.write_text(src, encoding="utf-8", newline="\n")
    print(f"\n========== [{name}] running against {PKG} ==========", flush=True)
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", str(tmp)], env=env, capture_output=True, text=True)
    lines = (r.stdout or "").splitlines()
    tail = "\n".join(lines[-25:])
    print(tail, flush=True)
    if r.stderr:
        err_tail = "\n".join(r.stderr.splitlines()[-15:])
        print("STDERR:", err_tail, flush=True)
    print(f"[{name}] exit={r.returncode}", flush=True)
    if r.returncode != 0:
        failed.append(name)

print(f"\n========== SUMMARY: failed={failed} ==========", flush=True)
sys.exit(1 if failed else 0)
