# -*- coding: utf-8 -*-
"""把 codex exec 的 rollout jsonl 转成可读 markdown（只读，不改任何既有文件）。

用法: python -B build/_codex_transcript.py <rollout.jsonl> <out.md>
"""
import json
import sys


def as_text(v):
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    if isinstance(v, list):
        out = []
        for it in v:
            if isinstance(it, str):
                out.append(it)
            elif isinstance(it, dict):
                out.append(it.get("text") or it.get("content") or it.get("summary") or "")
        return "\n".join(x for x in out if x)
    if isinstance(v, dict):
        return v.get("text") or v.get("content") or ""
    return str(v)


def main():
    src, dst = sys.argv[1], sys.argv[2]
    rows = []
    for line in open(src, encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line)
        except Exception:
            continue
        t = d.get("type")
        p = d.get("payload") or {}
        pt = p.get("type")
        ts = (d.get("timestamp") or "")[11:19]
        if t == "response_item" and pt == "message":
            role = p.get("role", "?")
            body = as_text(p.get("content")).strip()
            if body:
                rows.append((ts, "MSG", role, body))
        elif t == "response_item" and pt == "custom_tool_call":
            name = p.get("name", "?")
            body = as_text(p.get("input") or p.get("arguments")).strip()
            rows.append((ts, "CALL", name, body))
        elif t == "response_item" and pt == "custom_tool_call_output":
            body = as_text(p.get("output")).strip()
            rows.append((ts, "OUT", "", body))
        elif t == "response_item" and pt == "reasoning":
            body = as_text(p.get("summary")).strip()
            if body:
                rows.append((ts, "THINK", "", body))
        elif t == "event_msg" and pt == "task_complete":
            rows.append((ts, "DONE", "", as_text(p.get("last_agent_message"))[:400]))

    out = ["# codex exec 会话转录", "",
           "来源: `%s`" % src, "",
           "由 `build/_codex_transcript.py` 生成；`THINK` = 模型摘要，`CALL/OUT` = 工具调用与输出（输出截断 1500 字）。", ""]
    for ts, kind, sub, body in rows:
        if kind == "OUT":
            b = body if len(body) <= 1500 else body[:1500] + "\n…[截断 %d 字]" % (len(body) - 1500)
            out += ["<details><summary><code>OUT</code> %s</summary>" % ts, "", "```", b, "```", "</details>", ""]
        elif kind == "CALL":
            b = body if len(body) <= 1200 else body[:1200] + " …"
            out += ["**`CALL %s`** %s" % (sub, ts), "", "```", b, "```", ""]
        elif kind == "THINK":
            out += ["> *思考 %s*：%s" % (ts, body.replace("\n", " ")[:400]), ""]
        elif kind == "DONE":
            out += ["**`完成` %s**：%s" % (ts, body), ""]
        else:
            out += ["### %s · %s" % (sub, ts), "", body, ""]
    open(dst, "w", encoding="utf-8", newline="\n").write("\n".join(out))
    print("rows=%d -> %s" % (len(rows), dst))


if __name__ == "__main__":
    main()
