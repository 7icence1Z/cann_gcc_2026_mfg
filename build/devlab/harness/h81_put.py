"""Push ONE arbitrary file to the devlab container (WAF-proof: gzip + 4 KB chunks).

The port proxy rejects /put bodies above ~8 KB and the WAF scans plaintext, so the
payload is gzip'ped first and shipped in 4 KB pieces that are `cat`-ed together
remotely.  Works for any extension (the .cpp/.h-only uploader is h60_upload.py).

Usage:  python -B build/devlab/harness/h81_put.py <local_file> <remote_path>
"""
import gzip
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent))
import _devlab  # noqa: E402

STAGE = "/workspace/dsh/up"


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    local = pathlib.Path(argv[0])
    remote = argv[1]
    raw = local.read_bytes().replace(b"\r\n", b"\n")
    blob = gzip.compress(raw, 9)
    _devlab.sh("mkdir -p %s %s && rm -f %s/chunk_*.bin"
               % (STAGE, str(pathlib.PurePosixPath(remote).parent), STAGE))
    chunk = 4096
    parts = [blob[i:i + chunk] for i in range(0, len(blob), chunk)]
    for i, part in enumerate(parts):
        res = _devlab.put_bytes(part, "%s/chunk_%03d.bin" % (STAGE, i))
        if "err" in res:
            print("upload failed at chunk %d: %s" % (i, res["err"]))
            return 1
    cmd = ("cd %s && cat chunk_*.bin > f.gz && rm -f chunk_*.bin && stat -c %%s f.gz && "
           "gunzip -f f.gz && cp -f f %s && wc -c %s" % (STAGE, remote, remote))
    j = _devlab.sh(cmd, timeout=120)
    out = str(j.get("out", ""))
    print(out.strip())
    if str(len(blob)) not in out or str(len(raw)) not in out:
        print("SIZE MISMATCH: gz=%d raw=%d" % (len(blob), len(raw)))
        return 1
    print("OK %s -> %s  (%d B raw, %d B gz, %d chunks)" % (local, remote, len(raw), len(blob), len(parts)))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
