"""List a zip without extracting it: zpeek.py <zip> [regex of member names to list] [--cat <member suffix> <max lines>]"""
import re, sys, zipfile
z = zipfile.ZipFile(sys.argv[1])
names = [i for i in z.infolist() if not i.is_dir()]
if "--cat" in sys.argv:
    k = sys.argv.index("--cat"); suf = sys.argv[k + 1]; n = int(sys.argv[k + 2])
    mode = sys.argv[k + 3] if len(sys.argv) > k + 3 else "head"
    for i in names:
        if i.filename.endswith(suf):
            lines = z.read(i).decode("utf-8", errors="replace").splitlines()
            print(f"--- {i.filename} ({len(lines)} lines)")
            for ln in (lines[:n] if mode == "head" else lines[-n:]):
                print(ln[:200])
else:
    pat = re.compile(sys.argv[2]) if len(sys.argv) > 2 else None
    print(f"{len(names)} files")
    for i in names:
        if pat is None or pat.search(i.filename):
            print(f"{i.file_size:>10}  {i.filename}")
