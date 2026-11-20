set -u
cd /workspace/dsh/variants/s3p
pwd
echo "=== tree ==="
find . -maxdepth 3 -type f -printf '%10s  %p\n' | sort -k2
