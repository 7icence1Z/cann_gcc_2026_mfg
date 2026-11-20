import io, os, shutil
from pathlib import Path
src, dst = Path("ops/radius/v131-vecexact"), Path("ops/radius/v133-vecsync")
if dst.exists(): shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
L = io.open(k, encoding="utf-8").read().splitlines()
# \u5728\u89e3\u4ea4\u9519\u5faa\u73af\u4f53\u672b\u5c3e\u7684 PipeBarrier<PIPE_V>(); \u4e4b\u540e\u63d2 V->MTE2 \u53cd\u5411\u540c\u6b65
idxs = [n for n, l in enumerate(L) if l.strip() == "PipeBarrier<PIPE_V>();"]
assert len(idxs) >= 4, idxs
# \u627e\u5230\u5728 Gather \u4e4b\u540e\u3001\u5faa\u73af\u4f53\u672b\u5c3e\u7684\u90a3\u4e00\u4e2a\uff08\u524d\u4e00\u884c\u662f v2 Gather \u6216 }\uff09
tgt = None
for n in idxs:
    prev = "\n".join(L[max(0, n - 4):n])
    if "Gather(v" in prev or "Gather(v2" in prev:
        tgt = n
target = tgt
assert target is not None
ind = L[target][:len(L[target]) - len(L[target].lstrip())]
L.insert(target + 1, ind + "SetFlag<HardEvent::V_MTE2>(0);   // [v133] war: \u4e0a\u4e00\u5757 Gather \u8bfb\u5b8c raw \u4e4b\u524d\uff0c\u4e0b\u4e00\u5757 DataCopy \u4e0d\u5f97\u8986\u76d6")
L.insert(target + 2, ind + "WaitFlag<HardEvent::V_MTE2>(0);")
io.open(k, "w", encoding="utf-8", newline="\n").write("\n".join(L) + "\n")
s = "\n".join(L)
print("v133 kernel", os.path.getsize(k), "| V_MTE2:", s.count("V_MTE2"), "| \u590d\u6838:", s.count("RadiusDist2<DD, false>(a.x, j"), "| r2s:", s.count("r2s"))
for n in range(target - 1, target + 4):
    print(f"L{n+1}: {L[n].strip()[:100]}")

n = dst / "NOTES.md"
t = io.open(n, encoding="utf-8").read().replace("# v131-vecexact", "# v133-vecsync")
t = t.replace("## [v131] \u771f\u673a case1 = 0.955625 \u7684\u4fee\u590d\uff083 \u5904\u6539\u52a8\uff09",
              "## [v133] v117b \u771f\u673a case1 = 0.955625 \u7684\u53cc\u91cd\u4fee\u590d\uff084 \u5904\u6539\u52a8\uff09")
t += """

## [v133] \u5728 v131 \u57fa\u7840\u4e0a\u8865\u4e0a\u6839\u56e0\uff1a\u89e3\u4ea4\u9519\u5faa\u73af\u7f3a V\u2192MTE2 (WAR) \u540c\u6b65

\u4e24\u4efd\u72ec\u7acb\u590d\u6838\uff08\u53ea\u8bfb\u5ba1\u8ba1\uff09\u540c\u65f6\u6307\u5411\uff1a`raw` \u6682\u5b58\u533a\u5728 chunk \u5faa\u73af\u91cc\u88ab\u590d\u7528\uff0c
\u4ee3\u7801\u53ea\u63d2\u4e86 `MTE2_V`\uff08L274-275\uff09\uff0c**\u6ca1\u6709 `V_MTE2`**\uff1b`PipeBarrier<PIPE_V>` \u4e0d\u8986\u76d6 MTE2\u2194V \u4f9d\u8d56\u3002
\u2234 \u4e0a\u4e00\u5757\u7684 `Gather`\uff08\u5411\u91cf\u8bfb raw\uff09\u8fd8\u5728\u98de\u65f6\uff0c\u4e0b\u4e00\u5757 `DataCopy`\uff08MTE2 \u5199 raw\uff09\u5df2\u7ecf\u5f00\u59cb\u8986\u76d6
\u21d2 \u90e8\u5206\u70b9\u7684\u5750\u6807\u88ab\u9694\u58c1 chunk \u9876\u6389 \u21d2 \u6bcf\u4e2a\u53d7\u5f71\u54cd query \u4e22 1 \u4e2a first-K \u547d\u4e2d \u21d2 \u884c\u5de6\u79fb
\u21d2 \u7ea6 3 \u4e2a\u5143\u7d20/query \u00d7 \u7ea6 70 query \u2248 **213**\uff08\u4e0e\u5b9e\u6d4b 4800-4587=213 \u91cf\u7ea7\u4e00\u81f4\uff09\u3002
\u672c\u5730\u6869\u628a `SetFlag/WaitFlag/PipeBarrier` \u5b9e\u73b0\u6210\u7a7a\u8bed\u53e5\u3001`DataCopy` \u662f\u77ac\u65f6\u539f\u5b50\u62f7\u8d1d \u21d2 \u672c\u5730\u6c38\u8fdc\u5168\u7eff\uff08AGENTS \u00a74.1 \u90a3\u7c7b\u771f\u673a\u4e13\u5c5e\u5751\uff09\u3002

\u4fee\u6cd5\uff08\u4e0e\u540c\u4ed3 `refs/others/code/op_kernel/linalg_pinv.cpp:45` \u540c\u4e00\u60c5\u666f\u540c\u4e00\u5bf9 flag\uff09\uff1a
\u5728\u89e3\u4ea4\u9519\u5faa\u73af\u4f53\u672b\u5c3e\u7684 `PipeBarrier<PIPE_V>()` \u4e4b\u540e\u63d2
`SetFlag<HardEvent::V_MTE2>(0); WaitFlag<HardEvent::V_MTE2>(0);`
\u4ee3\u4ef7\uff1a\u6bcf 1024 \u70b9\u4e00\u6b21\u6392\u7a7a\uff08case1 \u7ea6 4\u20137 \u6b21\uff09\uff0c\u6309 0.3 \u00b5s/\u6b21 \u6700\u574f \u2248 1.2\u20132 \u00b5s\uff0c27.86 \u00b5s \u7684\u4f18\u52bf\u4fdd\u5f97\u4f4f\u3002

## \u9884\u671f\u4e0e\u8bfb\u6cd5\uff08v133\uff09

- **\u6700\u53ef\u80fd**\uff1acase1 \u6062\u590d **Pass**\uff0c\u8017\u65f6 28\u201332 \u00b5s\uff08\u540c\u6b65 + \u590d\u6838\u5f00\u9500\uff09\u21d2 \u5411\u91cf\u8def\u5f84\u6210\u7acb\uff0ccase1 \u5206\u6570\u4ece 20.8 \u63d0\u5230 \u7ea6 26\u3002
- \u82e5\u4ecd WA \u4e14\u9519\u5143\u7d20\u6570\u4ecd \u2248 213 \u21d2 \u6839\u56e0**\u4e0d\u5728**\u8fd9\u5bf9 flag\uff0c\u4e0b\u4e00\u4e2a\u5acc\u7591\u5bf9\u8c61\u662f `WholeReduceMax` \u591a repeat \u7684
  `dstRepStride=1` \u5355\u4f4d\uff08\u672c\u4ed3\u552f\u4e00\u5b9e\u8bc1\u53ea\u505a\u8fc7 repeatTimes=1\uff09\uff0c\u4ee5\u53ca `Gather` count \u7684 32 B \u843d\u5730\uff1b
  \u8bca\u65ad\u624b\u6bb5\uff1a\u628a\u95e8\u63a7\u5f3a\u5236\u5168\u5f00\uff08\u4e0d\u8df3\u5757\uff09\u53ea\u7559\u9010\u5143\u7d20\u5224\u636e\uff0c\u82e5\u53d8 Pass \u5219\u95ee\u9898\u786e\u5b9a\u5728\u95e8\u63a7\u8bfb\u53d6\u3002
- \u82e5 case1 Pass \u4f46 case2 \u8bfb\u6570\u4e0e v84 \u540c\u65cf\uff08\u22480.6\u4e00\u6863\uff09\u21d2 \u8bf4\u660e\u5411\u91cf\u8def\u5f84\u8bed\u4e49\u6ca1\u6709\u504f\u79bb\uff0c\u7a97\u65cf\u95ee\u9898\u4f9d\u7136\u72ec\u7acb\u3002
"""
io.open(n, "w", encoding="utf-8", newline="\n").write(t)
print("notes ok")
