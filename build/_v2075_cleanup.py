import shutil, pathlib
d = pathlib.Path("ops/radius/v2075-c6-ubgrid")
if d.exists():
    shutil.rmtree(d)
print("removed:", not d.exists())
pathlib.Path("build/v2075_ubgrid").mkdir(parents=True, exist_ok=True)
print("ok")
