import os
for v in ["v111-xbatch-skip","v115-suffixlocal","v173-closedattrg","v191-localj"]:
    p=os.path.join("ops/radius",v,"NOTES.md")
    b=open(p,"rb").read()
    for enc in ("utf-8","gb18030"):
        try:
            b.decode(enc); print(v,enc,"OK",len(b)); break
        except Exception as e: print(v,enc,"fail",str(e)[:60])
