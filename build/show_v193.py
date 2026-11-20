import io, difflib
a = io.open("ops/radius/v191-localj/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
for pk in ["v193-localboth", "v194-localrow0"]:
    b = io.open("ops/radius/%s/op_kernel/radius.cpp" % pk, encoding="utf-8").read().splitlines()
    print("="*60); print("==", pk)
    for ln in difflib.unified_diff(a, b, "v191", pk, n=0, lineterm=""):
        print(ln)
