import io
p = r"build\v414_faith\oracle.py"
s = io.open(p, encoding="utf-8", newline="").read()

old = '''RADII = [("r0002", 0.002), ("r0020", 0.02)]'''
new = '''RADII = [("r0002", 0.002), ("r0020", 0.02)]

# Multi-batch probe cell (task C): bx = by = 2, so v373's `seg` gate opens and
# the shell runs the batched scalar/wrap path instead of the grid vector arm.
# No numpy golden yet -> the driver reports bad=-1 and only cross-arm hashes.
MB = [
    # name, n, m, k, d, dtype, px, py, radius
    ("mb", 4093, 40, 32, 2, np.float32, [0, 2046, 4093], [0, 20, 40], 0.02),
]'''
assert s.count(old) == 1
s = s.replace(old, new)

old = '''        with open(os.path.join(ddir, "meta.txt"), "w") as f:
            f.write("name %s\\nn %d\\nm %d\\nk %d\\nd %d\\ndtype %s\\n" % (
                name, n, m, k, d, dtname))'''
new = '''        with open(os.path.join(ddir, "meta.txt"), "w") as f:
            f.write("name %s\\nn %d\\nm %d\\nk %d\\nd %d\\ndtype %s\\n" % (
                name, n, m, k, d, dtname))
            f.write("px %s\\npy %s\\n" % (" ".join(str(v) for v in [0, n]),
                                         " ".join(str(v) for v in [0, m])))'''
assert s.count(old) == 1
s = s.replace(old, new)

old = '''if __name__ == "__main__":
    main()'''
new = '''def mb_cell(root):
    for name, n, m, k, d, dt, px, py, r in MB:
        ddir = os.path.join(root, "data_" + name)
        os.makedirs(ddir, exist_ok=True)
        rng = np.random.default_rng(4340 + d)
        x, y = make_xy(rng, n, m, d)
        xb, yb = x.astype(dt), y.astype(dt)
        xb.tofile(os.path.join(ddir, "x.bin"))
        yb.tofile(os.path.join(ddir, "y.bin"))
        np.asarray(px, dtype=np.int64).tofile(os.path.join(ddir, "ptr_x.bin"))
        np.asarray(py, dtype=np.int64).tofile(os.path.join(ddir, "ptr_y.bin"))
        dtname = "float16" if dt is np.float16 else "float32"
        with open(os.path.join(ddir, "meta.txt"), "w") as f:
            f.write("name %s\\nn %d\\nm %d\\nk %d\\nd %d\\ndtype %s\\n" % (
                name, n, m, k, d, dtname))
            f.write("px %s\\npy %s\\n" % (" ".join(str(v) for v in px),
                                         " ".join(str(v) for v in py)))
            f.write("radius r0020 %.17g\\n" % r)
        print("wrote", ddir, "bx=%d by=%d (no ref: cross-arm hash only)" % (
            len(px) - 1, len(py) - 1))


if __name__ == "__main__":
    main()
    mb_cell(sys.argv[1])'''
assert s.count(old) == 1
s = s.replace(old, new)
io.open(p, "w", encoding="utf-8", newline="").write(s)
print("oracle patched")
