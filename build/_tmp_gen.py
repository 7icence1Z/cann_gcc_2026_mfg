import base64, gzip, io, pathlib, secrets, json
ROOT = pathlib.Path(r"D:\cann_gcc_2026_mfg")
src = (ROOT/"build"/"_devlab_agent.py").read_text(encoding="utf-8")
tok = secrets.token_hex(16)
src = src.replace("__TOKEN__", tok)
buf = io.BytesIO()
with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as gz:
    gz.write(src.encode("utf-8"))
b64 = base64.b64encode(buf.getvalue()).decode()
line = ("mkdir -p /tmp/dsh && echo '%s' | base64 -d | gunzip > /tmp/dsh/agent.py && "
        "(nohup python3 /tmp/dsh/agent.py 9502 >/tmp/dsh/a.log 2>&1 &) && sleep 1.5 && "
        "curl -s -H 'X-Tok: %s' 'http://127.0.0.1:9502/ping'; echo") % (b64, tok)
(ROOT/".secret"/"agent_boot.txt").write_text(line + "\n", encoding="utf-8")
(ROOT/".secret"/"agent_token.txt").write_text(tok + "\n", encoding="utf-8")
(ROOT/".secret"/"agent_info.json").write_text(json.dumps({"port":9502,"token":tok}, indent=1), encoding="utf-8")
print("token      =", tok)
print("src bytes  =", len(src))
print("b64 bytes  =", len(b64))
print("line bytes =", len(line))
print("saved -> .secret/agent_boot.txt")
