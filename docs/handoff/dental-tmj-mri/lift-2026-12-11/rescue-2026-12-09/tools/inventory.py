"""List the files of the session cache: path, size, sha256. Read-only."""
import hashlib, os, sys
roots = sys.argv[1:]
rows = []
for root in roots:
    for d, _, fs in os.walk(root):
        if '/.git' in d: continue
        for f in fs:
            p = os.path.join(d, f)
            try:
                h = hashlib.sha256(open(p, 'rb').read()).hexdigest()
                rows.append((p, os.path.getsize(p), h))
            except OSError as e:
                rows.append((p, -1, 'unreadable'))
for p, s, h in sorted(rows):
    print(f"{h}\t{s}\t{p}")
