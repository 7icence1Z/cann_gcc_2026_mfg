# -*- coding: utf-8 -*-
"""门禁通过就发：`python -B build/_gate_fire.py <包名> [<包名> ...] [--suite=prefill|vec]`。

为什么要有它：今晚已经两次「门禁没过/没跑就发」和一次「间距门没拦」。这个脚本把
「跑套件 → 只认 `RESULT: PASS` → 才 submit」绑成一步，每个包的结论都打一行。
套件只证**语义**（shim 无排序模型、无对齐规则），不证性能 —— 发炮前必须已经算过预期。
"""
import io, os, re, sys, time, subprocess

ENV = dict(os.environ, PYTHONUTF8="1")


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=ENV)
    return (r.stdout or "") + (r.stderr or "")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    suite = r"build\_suite_prefill.py"
    for a in sys.argv[1:]:
        if a.startswith("--suite="):
            suite = r"build\_suite_vec.py" if a.split("=", 1)[1] == "vec" else r"build\_suite_prefill.py"
    if not args:
        print("usage: _gate_fire.py <pkg> [...] [--suite=vec|prefill]")
        return 2
    bad = 0
    for pkg in args:
        d = os.path.join("ops", "radius", pkg)
        if not os.path.isdir(d):
            print("[%s] 目录不存在 ⇒ 跳过" % pkg)
            bad += 1
            continue
        out = run([sys.executable, "-X", "utf8", "-B", suite, pkg])
        m = re.search(r"RESULT:\s*(\w+)\s*\((\d+)\s*个", out) or re.search(r"RESULT:\s*(\w+)", out)
        if not m:
            print("[%s] 套件无结论 ⇒ **不发**；尾部：" % pkg)
            print("\n".join(out.strip().splitlines()[-6:]))
            bad += 1
            continue
        verdict = m.group(1)
        if verdict != "PASS":
            print("[%s] 套件 %s ⇒ **不发**" % (pkg, out.strip().splitlines()[-1]))
            bad += 1
            continue
        q = ""
        sid = ""
        for attempt in range(6):
            q = run([sys.executable, "-X", "utf8", "-B", r"tools\cannjudge.py", "submit",
                     "--problem", "radius", "--dir", d])
            mm = re.search(r'"submissionId":\s*"([0-9a-f]+)"', q)
            if mm:
                sid = mm.group(1)
                break
            cd = re.search(r'"retry_after_seconds":\s*(\d+)', q)
            if cd:                                  # 平台侧冷却（429）：等它说的时间再试
                wait = int(cd.group(1)) + 6
                print("[%s] 平台冷却 %s s，等后重试（第 %d 次）" % (pkg, cd.group(1), attempt + 1))
                time.sleep(wait)
                continue
            break
        last = q.strip().splitlines()[-1] if q.strip() else "(无输出)"
        if sid:
            print("[%s] 套件 PASS ⇒ 已发  sid=%s" % (pkg, sid))
        else:
            print("[%s] 套件 PASS 但没拿到 sid ⇒ **这发不算**：%s" % (pkg, last[:160]))
            bad += 1
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
