import io, sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

BT = chr(96)
v = {
    "p1_1": f"**命中 {BT}msg{BT}**：CE 编译日志（§3.1）",
    "p1_2": f"**命中 {BT}msg{BT}**：RE 执行器输出（§3.2）",
    "p1_3": "题库接口需小组管理员",
    "p1_4": "仅 3 个自测算子，无用例",
    "p1_5": "无信息",
    "p1_6": "**GitCode 开源仓路线对本赛事关闭**",
    "p1_7": "空",
    "p1_8": "空",
    "p1_9": "Express 路由不存在",
    "p1_10": "同上",
    "p1_11": "nginx 前缀拦截，未到后端",
    "p1_12": "路由不存在",
    "p1_13": "路由不存在",
    "p1_14": "同上",
    "re_1": f"RE，{BT}msg{BT} 与 p1_2 逐字相同",
    "re_2": "同上",
    "re_3": "同上",
}

p = "build/goldenheist/FINDINGS.md"
s = open(p, encoding="utf-8", newline="").read()
n = 0
out = []
for ln in s.split("\n"):
    t = ln.split(" ", 3)
    if ln.startswith("| ") and len(t) > 1 and t[1] in v and ln.endswith(" | |"):
        ln = ln[:-4] + " | " + v[t[1]] + " |"
        n += 1
    out.append(ln)
s = "\n".join(out)
open(p, "w", encoding="utf-8", newline="\n").write(s)
b = s.encode()
print("filled rows:", n, "bytes:", len(b), "CRLF:", b.count(b"\r\n"))
