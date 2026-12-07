"""v2185 work helper: unified diff between two variant kernels (read-only)."""
import sys, difflib, io, os

def load(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read().split('\n')

def main():
    a, b = sys.argv[1], sys.argv[2]
    ctx = int(sys.argv[3]) if len(sys.argv) > 3 else 3
    la, lb = load(a), load(b)
    d = list(difflib.unified_diff(la, lb, fromfile=a, tofile=b, n=ctx, lineterm=''))
    if not d:
        print("IDENTICAL")
        return
    # hunk stats
    adds = sum(1 for x in d if x.startswith('+') and not x.startswith('+++'))
    dels = sum(1 for x in d if x.startswith('-') and not x.startswith('---'))
    out = "### adds=%d dels=%d hunks=%d\n" % (adds, dels, sum(1 for x in d if x.startswith('@@')))
    out += "\n".join(d) + "\n"
    dst = os.environ.get('DIFF_OUT')
    if dst:
        with io.open(dst, 'w', encoding='utf-8', newline='\n') as f:
            f.write(out)
        print("wrote", dst, len(out))
    else:
        sys.stdout.reconfigure(encoding='utf-8')
        print(out)

main()
