import datetime, json, io, os
c = json.loads(io.open("build/shots_cache.json", encoding="utf-8").read())
for sid, r in sorted(c.items(), key=lambda kv: kv[0]):
    ts = int(sid[:8], 16)
    t = datetime.datetime.fromtimestamp(ts, datetime.timezone(datetime.timedelta(hours=8)))
    print("%-26s %s  %s" % (sid, t.strftime("%Y-%m-%d %H:%M:%S"), r.get("variant")))
