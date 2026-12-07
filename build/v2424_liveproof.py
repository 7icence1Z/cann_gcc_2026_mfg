# -*- coding: utf-8 -*-
"""Prove the v2424 phase self-check is a LIVE gate in the real kernel TU.

Deliberately swaps the seed phase (p -> -p), runs the 34-case suite, and requires a
COMPILE FAILURE mentioning the phase assert. Restores the original bytes in a finally
block and re-verifies md5, so the package can never be left mutated.
"""
import hashlib
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
P = ROOT / "ops" / "radius" / "v2424-uspipe-fix" / "op_kernel" / "radius.cpp"
GOOD_MD5 = "66eeafe3930662fa9fdcbf1842bf406f"
OLD = "mwWord(uint32_t k, uint32_t p) { return mwBank((k + p) % 3u); }"
BAD = "mwWord(uint32_t k, uint32_t p) { return mwBank((k + 3u - p) % 3u); }"


def md5():
    return hashlib.md5(P.read_bytes()).hexdigest()


def main():
    orig = P.read_bytes()
    if hashlib.md5(orig).hexdigest() != GOOD_MD5:
        print(f"ABORT: unexpected md5 {md5()}")
        return 2
    text = orig.decode("utf-8")
    if text.count(OLD) != 1:
        print("ABORT: anchor not unique")
        return 3
    ok = True
    try:
        P.write_bytes(text.replace(OLD, BAD, 1).encode("utf-8"))
        print(f"mutated md5 = {md5()} (phase swapped)")
        r = subprocess.run([sys.executable, "-X", "utf8", "-B",
                            str(ROOT / "build" / "v2202_suite" / "run_suite.py"),
                            "v2424-uspipe-fix"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        out = (r.stdout or "") + (r.stderr or "")
        fired = "v2424" in out and ("相位自证失败" in out or "static assertion failed" in out)
        passed = "RESULT: PASS" in out and "34/34 PASS" in out
        print(f"  suite exit = {r.returncode}")
        print(f"  still '34/34 PASS' : {passed}   (必须为 False)")
        print(f"  phase assert fired: {fired}   (必须为 True)")
        for line in out.splitlines():
            if "v2424" in line or "static assertion" in line or "error:" in line:
                print("  | " + line.strip()[:180])
        ok = (not passed) and fired
    finally:
        P.write_bytes(orig)
        restored = md5()
        print(f"restored md5 = {restored}")
        if restored != GOOD_MD5:
            print("FATAL: restore failed")
            ok = False
    print(f"\nRESULT: {'PASS' if ok else 'FAIL'} —— 相位自证是活门")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
