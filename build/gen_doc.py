# -*- coding: utf-8 -*-
"""由 build/api/_endpoints.json + build/doc_template.md 生成 docs/case-data-hunt.md。"""
import json
import os

ROOT = r"D:\cann_gcc_2026_mfg"
BASE = os.path.join(ROOT, "build", "api")

NOTES = {
    "/api/problems/6af1ca066bd0f9be379a6c84": "题目详情；testcases 只有 id/type/baseline(null)/ID",
    "/api/problems/6af1ca066bd0f9be379a6c84/versions": "只有 v1（version_no=1），无历史版本可挖",
    "/api/problems/6af1ca066bd0f9be379a6c84/submission-count": "提交总数 1313",
    "/api/problems/6af1ca066bd0f9be379a6c84/ranking": "8 用例 id+tbest+type；20 行/页，共 34 队逐用例 µs",
    "/api/problems/6af1ca066bd0f9be379a6c84/package": "zip 4442B = 空工程（仅模板代码，无数据文件）",
    "/api/problems/6af1ca066bd0f9be379a6c84/template": "8 个工程文件文本；无数据",
    "/api/problems/contest/6aed4926a5348dcef5dd8d0c": "16 题；每题的 testcases 同样只有 id",
    "/api/submissions/6afae52e6bd0f9be37422ce2": "提交详情；result[] 只有 testcase_id/time/precision_ratio/status",
    "/api/submissions/6afae52e6bd0f9be37422ce2/package": "zip 10574B = 我自己的工程代码",
    "/api/submissions/user/6ad62e95193e507d8e3d7dd7": "我的 50 条提交（含 lead 丢失的那条）",
    "/api/submissions/user/6ad62e95193e507d8e3d7dd7/problem/6af1ca066bd0f9be379a6c84": "我在 radius 的提交列表",
    "/api/submissions/user/6ad62e95193e507d8e3d7dd7/problem-progress?problemIds=6af1ca066bd0f9be379a6c84": "进度 51B",
    "/api/users/object/6ad62e95193e507d8e3d7dd7": "公开资料",
    "/api/me/overview": "个人总览",
    "/api/me/participated-problems": "我参与的 2 题 + 名次",
    "/api/me/problem-ranks": "空",
    "/api/me/contests": "我参与的赛事",
    "/api/me/contest-ranks": "赛事名次",
    "/api/me/groups": "空",
    "/api/contests/6aed4926a5348dcef5dd8d0c": "赛事对象（含 scoring_rule）",
    "/api/contests/name/gcc_2026_mfg": "同上，按 name 取",
    "/api/contests/6aed4926a5348dcef5dd8d0c/manage-permission": "{\"canManage\":false}",
    "/api/groups/69c8ffcea2bcbfa3591f481e": "public 组 1209B",
    "/api/groups/public": "公共组",
    "/api/stats/today": "站点统计",
    "/api/stats/trend": "站点趋势",
    "/api/announcements": "公告",
    "/api/submissions/6afae9f36bd0f9be374b1fd2": "最新一次（11:33）WA；case1 Pass 42.77µs、case2 WA 0.50625",
    "/api/submissions/6afae75c6bd0f9be37464701": "11:22 WA",
    "/api/problems/6af1ca066bd0f9be379a6c84/package?userId=6ad62e95193e507d8e3d7dd7": "带 userId 也是同一份空工程",
    "/next/config": "SPA 壳 433B（非 Next.js，无 __NEXT_DATA__）",
    "/_next/data/config.json": "SPA 壳 433B（同上）",
    "/_next/data/6aed4926a5348dcef5dd8d0c/gcc_2026_mfg.json": "SPA 壳 433B（同上）",
}


def rel(p):
    if "testcases" in p:
        return "⭐"
    if p in ("/api/problems/6af1ca066bd0f9be379a6c84", "/api/problems/6af1ca066bd0f9be379a6c84/ranking"):
        return "⭐"
    if "case-append" in p:
        return "⭐"
    if "submission" in p or "problems/contest" in p or "package" in p:
        return "🔶"
    return "—"


def cat404(p):
    if p.startswith("/api/problems/6af1ca066bd0f9be379a6c84/"):
        return "题目子路由"
    if p.startswith("/api/problems/name/") or p == "/api/problems/group/69c8ffcea2bcbfa3591f481e":
        return "题目查询变体"
    if p.startswith("/api/submissions/6afae52e6bd0f9be37422ce2/"):
        return "提交子路由"
    if p.startswith("/api/submissions/problem/") or p.startswith("/api/submissions?") \
            or p.startswith("/api/submissions/contest/") or p.startswith("/api/user/"):
        return "提交列表/查询变体"
    if p.startswith("/api/testcase") or p.startswith("/api/cases") or p.startswith("/api/testdata") \
            or p.startswith("/api/problem-cases"):
        return "用例类猜测（单数/别名）"
    if p.startswith("/api/users/") or p.startswith("/api/me"):
        return "用户侧"
    if p.startswith("/api/contests/"):
        return "赛事侧"
    return "其他"


def main():
    rows = json.load(open(os.path.join(BASE, "_endpoints.json"), encoding="utf-8"))
    ok = [r for r in rows if r["code"] == 200]
    deny = [r for r in rows if r["code"] == 403]
    miss = [r for r in rows if r["code"] == 404]
    bad = [r for r in rows if r["code"] == 400]

    out = []
    out.append("### 3.1 HTTP 200（%d 条）\n" % len(ok))
    out.append("| 端点 | 状态 | 关系 | 字节 | 说明 |")
    out.append("|---|---|---|---|---|")
    for r in ok:
        out.append("| `%s` | %d | %s | %d | %s |" % (
            r["path"], r["code"], rel(r["path"]), r["bytes"], NOTES.get(r["path"], "")))
    out.append("")

    out.append("### 3.2 HTTP 403（%d 条，两类要分清）\n" % len(deny))
    out.append("| 端点 | 拦截层 | 响应体 |")
    out.append("|---|---|---|")
    for r in deny:
        layer = "**nginx**（反代 deny）" if not r["xpb"] else "Express（登录/管理员权限）"
        body = "564B nginx 默认 403 页" if not r["xpb"] else "`" + (r.get("body_head", "") or "")[:110] + "`"
        out.append("| `%s` | %s | %s |" % (r["path"], layer, body))
    out.append("")

    out.append("### 3.3 HTTP 404（%d 条）\n" % len(miss))
    miss_html = [r for r in miss if "html" in (r.get("ctype") or "")]
    miss_json = [r for r in miss if "json" in (r.get("ctype") or "")]
    out.append("**A. 路由不存在（%d 条，`Cannot GET …` HTML 页）**\n" % len(miss_html))
    groups = {}
    for r in miss_html:
        groups.setdefault(cat404(r["path"]), []).append(r["path"])
    out.append("| 类别 | 不存在的路径 |")
    out.append("|---|---|")
    for k in sorted(groups, key=lambda x: -len(groups[x])):
        cells = " ".join("`%s`" % p for p in groups[k])
        out.append("| %s（%d） | %s |" % (k, len(groups[k]), cells))
    out.append("")
    if miss_json:
        out.append("**B. 路由存在但对象不存在（%d 条，JSON 404）**\n" % len(miss_json))
        out.append("| 端点 | 响应体 |")
        out.append("|---|---|")
        for r in miss_json:
            out.append("| `%s` | `%s` |" % (r["path"], (r.get("body_head", "") or "")[:110]))
        out.append("")

    out.append("### 3.4 HTTP 400（%d 条，参数形状不对）\n" % len(bad))
    out.append("| 端点 | 响应体 |")
    out.append("|---|---|")
    for r in bad:
        out.append("| `%s` | `%s` |" % (r["path"], (r.get("body_head", "") or "")[:110]))
    out.append("")

    tables = "\n".join(out)

    tpl = open(os.path.join(ROOT, "build", "doc_template.md"), encoding="utf-8").read()
    doc = tpl.replace("<!--TABLES-->", tables)

    dst = os.path.join(ROOT, "docs", "case-data-hunt.md")
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        f.write(doc)
    print("wrote", dst, len(doc), "chars")
    print("200=%d 403=%d 404=%d 400=%d total=%d" % (len(ok), len(deny), len(miss), len(bad), len(rows)))


if __name__ == "__main__":
    main()
