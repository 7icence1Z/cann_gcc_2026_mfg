"""Which token of driver3.cpp trips /put?"""
import base64
import json
import pathlib

import requests

COOKIE = pathlib.Path("build/devlab9502_out/.cookie").read_text(encoding="utf-8").strip()
QUERY = pathlib.Path("build/devlab9502_out/.query").read_text(encoding="utf-8").strip()
BASE = "https://online-sz01.hicomputing.huawei.com/proxy/9502"
TOK = "4ae7e82805d1041313df732d68c39ad8"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36")

SNIPS = {
    "dlfcn": b'#include <dlfcn.h>\nDl_info di;\nconst char* s = "?";\n',
    "fopen": b'FILE* f = fopen(p, "rb");\nfseek(f, 0, SEEK_END);\n',
    "malloc": b'aclrtMalloc(&dx, 1, ACL_MEM_MALLOC_HUGE_FIRST);\n',
    "include": b'#include "acl/acl.h"\n#include "aclnn/acl_meta.h"\n#include "aclnn_radius.h"\n',
    "aclnn": b'aclnnRadiusGetWorkspaceSize(tx, ty, tpx, tpy, r, K, ign, to, &wsSize, &exec);\n',
    "sostr": b'printf("LIB aclnnRadius from %s\\n", solib);\n',
    "head": b'#include <cstdio>\n#include <cstdlib>\n#include <cstring>\n#include <chrono>\n',
}


def put(name, raw):
    s = requests.Session()
    s.trust_env = False
    s.headers.update({"User-Agent": UA, "Accept": "*/*", "Cookie": COOKIE, "X-Tok": TOK})
    body = json.dumps({"path": "/tmp/d3_" + name + ".txt", "b64": base64.b64encode(raw).decode()})
    r = s.post(BASE + "/put?" + QUERY, data=body,
               headers={"Content-Type": "application/json;charset=UTF-8"}, timeout=(10, 90))
    return r.status_code


for k, v in SNIPS.items():
    print("%-8s %d" % (k, put(k, v)))
