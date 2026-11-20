import io
for p in ["ops/radius/v142-bygatedfull/NOTES.md", "ops/radius/v83-fillcount2/NOTES.md"]:
    try:
        s = io.open(p, encoding="utf-8").read()
        print("="*20, p, len(s), "chars")
        print(s[:2600])
    except Exception as e:
        print("!!", p, e)
