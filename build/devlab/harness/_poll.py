import sys, pathlib
sys.path.insert(0, str(pathlib.Path("build").resolve()))
import _devlab

V = "/workspace/dsh/variants/" + (sys.argv[1] if len(sys.argv) > 1 else "v376-tailfill")
cmd = (
    "echo '--- done? ---'; ls %s/logs/build.done 2>/dev/null && echo DONE || echo RUNNING\n"
    "echo '--- rc ---'; grep -E 'BUILD_RC=' %s/logs/build.log | tail -2\n"
    "echo '--- run pkg ---'; ls -l %s/proj/build_out/custom_opp_openEuler_aarch64.run 2>/dev/null\n"
    "echo '--- errors ---'; grep -nE 'error:|undefined reference' %s/logs/build.log | head -8\n"
    "echo '--- tail ---'; tail -4 %s/logs/build.log\n"
) % (V, V, V, V, V)
r = _devlab.sh(cmd, timeout=120)
print(r.get("out", ""))
if r.get("err"):
    print("ERR", str(r.get("err"))[:200])
