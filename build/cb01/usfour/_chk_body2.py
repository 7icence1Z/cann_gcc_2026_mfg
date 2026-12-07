import io
p = r"build/cb01/usfour/BODY2.md"
b = open(p, "rb").read()
print("bytes", len(b), "CRLF", b.count(b"\r\n"), "LF", b.count(b"\n"))
A, B, C, D, E, F, G = 219, 808, 145, 111, 81, 4, 2
t = A + B + C + D + E + F + G
print("total", t, "err%", round((t - 1360) / 1360 * 100, 2))
print("A+B", A + B, "B+C", B + C, "A+C+D+E", A + C + D + E)
r = 1360 - 768 - A - C - E - F
print("rest_with_768", r, "=> G", round(r / 0.75, 1))
print("Bshare", round(B / t * 100, 1), "Ash", round(A / t * 100, 1))
print("k3", round(1 + 652 / 1077, 2), "k2@797", round(1 - 298 / 797, 2), "k2@1077", round(1 - 298 / 1077, 2))
print("G3 per q", round(1077 * 0.75, 1), "per lane", round(1077 / 448, 2))
print("maskDD3 /4q", round((72 * 7.4 + 9 * 16.1) / 4, 1), "latency", round((72 * 7.4 + 9 * 73) / 4, 1))
print("maskDD2 NB2048", round(16 * 7.4 + 8 * 16.1, 1), "NB512", round(16 * 7.4 + 4 * 16.1, 1))
print("c2 prep share%", round(2490 / 4508 * 100, 1), "c2 body", 4508 - 2490, "2G", 2018 - 425)
print("lchain new save", round(145 * (1 - 1 / 3.75), 1))
print("excess if G=1077", 1217 + 0.75 * 1077 - 1360)
