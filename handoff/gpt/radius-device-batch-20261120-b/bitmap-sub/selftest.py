#!/usr/bin/env python3
"""Compile generated kernel fragment against idealized CPU-only primitives."""
import ast
import pathlib
import subprocess
import sys
import tempfile

from gen_sub_probe import DATA, KERNEL

shared = pathlib.Path(__file__).resolve().parent.parent / "bitmap_candidate" / "selftest.py"
parts = {n.targets[0].id: ast.literal_eval(n.value)
         for n in ast.parse(shared.read_text()).body if isinstance(n, ast.Assign)
         and isinstance(n.targets[0], ast.Name) and n.targets[0].id in ("PREAMBLE", "POSTAMBLE")}
part = parts["PREAMBLE"].replace("static void test()", "static void test(uint32_t mode)").replace("mode = 23, m", "m")
# oBMP now contains three disjoint 2048-byte tensors before d2.
for old in (43008, 34816, 26624, 18432, 10240):
    part = part.replace(str(old), str(old + 4096))
part = part.replace("static int64_t p0[12160];", r"""
void Sub(LocalTensor<int32_t> d, LocalTensor<int32_t> h, LocalTensor<int32_t> l, int32_t n) {
    for (int32_t i = 0; i < n; ++i) {
        const int64_t hi = h.GetValue(i), lo = l.GetValue(i);
        const int64_t diff = hi-lo;
        assert(diff >= INT32_MIN && diff <= INT32_MAX);
        d.SetValue(i, (int32_t)diff);
    }
}
static int64_t p0[12160];
""")
post = parts["POSTAMBLE"].replace("int main()", "int main(int argc, char** argv)").replace(
    "    test();", "    assert(argc == 2);\n    test(argv[1][0] == 'A' ? 23u : 24u);").replace(
    "5 * 2049", "5 * 2049 + 128")
with tempfile.TemporaryDirectory() as t:
    p = pathlib.Path(t)
    subprocess.run([sys.executable, "-c", DATA, t], check=True)
    p.joinpath("test.cpp").write_text(part + KERNEL + post)
    subprocess.run(["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-O2",
                    str(p / "test.cpp"), "-o", str(p / "test")], check=True)
    a,b = (subprocess.check_output([str(p / "test"), mode]) for mode in ("A","B"))
    assert a == b == (p / "bitmap_ref.bin").read_bytes()
    print("HOST_MOCK_AND_SUB_BITEXACT (5×2049 + 128) slots per arm, both output dtypes")
