import io
L = io.open("data/statements.md", encoding="utf-8").read().splitlines()
for n, l in enumerate(L):
    if ("max_num_neighbors" in l) or ("radius.py" in l) or ("name=radius" in l) or ("\u70b9\u4e91\u8ba1\u7b97\uff1aRadius" in l):
        print(n+1, l[:110])
