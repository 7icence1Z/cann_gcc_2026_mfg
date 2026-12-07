import subprocess

log = open("/workspace/run_9502/logs/build.nohup", "w")
p = subprocess.Popen(["bash", "/workspace/run_9502/build.sh"],
                     stdout=log, stderr=log, start_new_session=True)
print("pid", p.pid)
