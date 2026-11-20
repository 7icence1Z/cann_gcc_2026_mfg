"""从 GitCode 公开仓拉取 cann-judge 平台文档（只读 GET，非判题平台）。"""
import io
import os
import sys
import urllib.parse
import urllib.request

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
BASE = "https://raw.gitcode.com/fuyangchenghu/cann-judge/raw/master/"
OUT = "build/goldenheist/gitcode_docs"
FILES = [
    "docs/API接口参考.md",
    "docs/功能参考/00-平台概览.md",
    "docs/功能参考/04-提交与评测.md",
    "docs/功能参考/05-排行榜与计分.md",
    "docs/功能参考/08-算子题目创建.md",
    "docs/功能参考/07-赛事与题单管理.md",
]
os.makedirs(OUT, exist_ok=True)
for f in FILES:
    url = BASE + urllib.parse.quote(f)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read().decode("utf-8", "replace")
    except Exception as e:  # noqa: BLE001
        print(f"FAIL {f}: {e}")
        continue
    dst = os.path.join(OUT, f.replace("/", "__"))
    with open(dst, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(body)
    print(f"OK  {len(body):7d}  {f} -> {dst}")
