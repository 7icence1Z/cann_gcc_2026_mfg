import io

p = r"build/devlab/harness/h74_ksweep.sh"
t = io.open(p, encoding="utf-8", newline="").read().split("\n")
for i, l in enumerate(t):
    if l.startswith('  printf "%s\\t%s\\t%s'):
        t[i] = ('  printf "%s\\t%s\\t%s\\t%s\\t%s\\t%s\\t%s\\t%s\\t%s\\t%s\\t%s\\t%s\\t%s\\t%s\\t%s\\t%s\\t%s\\n" \\')
        t[i + 1] = ('    "$VN" "$MD5" "$KM" "$KO" "$D" "$m" "$K" "$n" "$dt" "$((m*K))" "$R" '
                    '"${rc:-NA}" "${ver:-NA}" "${mm:-NA}" "${med:-NA}" "${mn:-NA}" "${me:-NA}" >> $OUT')
        break
else:
    raise SystemExit("printf block not found")
# honest wording: the slope is a composite per-slot cost, not pure GM write cost
t.insert(2, "#   NOTE: the slope is a COMPOSITE per-slot cost (write-back + empty-slot tail fill),")
t.insert(3, "#         not a pure GM-store cost.  Intercept = scan + fixed overhead at that n.")
io.open(p, "w", encoding="utf-8", newline="\n").write("\n".join(t))
print("patched")
