import io
L = io.open("data/statements.md").read().split("\n")
for n in (467, 495, 527, 605):
    print("--- io.open L%d ---" % n)
    for k in range(n-1, n+1):
        print("  %d: %s" % (k, L[k][:120]))
raw = open("data/statements.md", newline="").read().split("\n")
print("raw lines =", len(raw), " universal lines =", len(L))
for n in (239, 255, 271, 310):
    print("--- raw L%d --- %s" % (n, raw[n-1][:100]))
