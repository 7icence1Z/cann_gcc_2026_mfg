for c in range(8):
    n = c & 1; bg = (c >> 1) & 1; b1 = (c >> 2) & 1
    print("  code=%d -> p=%.6f   n>=64:%d  by>bx:%d  bx>1:%d" % (c, 0.5 - (1+c)/32.0, n, bg, b1))
