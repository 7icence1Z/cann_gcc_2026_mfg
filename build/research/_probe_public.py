#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只读探针：匿名访问提交相关端点，判断代码/提交详情是否公开。"""
import json
import urllib.error
import urllib.request

UA = {"User-Agent": "Mozilla/5.0 (compatible; cann-lab-fetch/1.0)"}
URLS = [
    "https://cannjudge.cn/api/submissions/global/list?contestId=6aed4926a5348dcef5dd8d0c&limit=3&withCount=1",
    "https://cannjudge.cn/api/submissions/6afa8f716bd0f9be37a6b455",
    "https://cannjudge.cn/api/submissions/6afa8f716bd0f9be37a6b455/package",
    "https://cannjudge.cn/api/problems/6af1ca066bd0f9be379a6c84/template",
    "https://cannjudge.cn/api/problems/6af1ca066bd0f9be379a6c84/package",
    "https://cannjudge.cn/api/submissions/problem/6af1ca066bd0f9be379a6c84/ranking-submission-packages",
    "https://cannjudge.cn/api/problems/6af1ca066bd0f9be379a6c84/ranking?page=1&size=2",
    "https://cannjudge.cn/api/problems/6af1ca066bd0f9be379a6c84/versions",
]


def get(u):
    req = urllib.request.Request(u, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:400]
    except Exception as e:  # noqa
        return "ERR", str(e)[:250]


for u in URLS:
    s, b = get(u)
    print("==", u.split("/api/")[1][:80])
    print("   status:", s, " len:", len(b))
    print("   body:", b[:400].replace("\n", " "))
    print()
