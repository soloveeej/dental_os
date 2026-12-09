# Anonymised structure of the archive: only counts and name *patterns*, never names.
import os, re, sys, collections
IMG = {".jpg", ".jpeg", ".png", ".nef", ".heic", ".tif", ".tiff", ".dng", ".cr2", ".cr3", ".arw"}
def pattern(name):
    n = name.strip()
    if re.fullmatch(r"\d{1,2}[._-]\d{1,2}[._-]\d{2,4}", n) or re.fullmatch(r"\d{4}[._-]\d{1,2}[._-]\d{1,2}", n): return "date"
    if re.fullmatch(r"\d+", n): return "number"
    if re.search(r"\d{1,2}[._-]\d{1,2}[._-]\d{2,4}|\d{4}[._-]\d{2}[._-]\d{2}", n): return "words+date"
    if re.search(r"\d", n): return "words+digits"
    return "words"
for root in sys.argv[1:]:
    base = root.rstrip("/").count("/")
    depth_dirs = collections.Counter(); depth_pat = collections.defaultdict(collections.Counter)
    leaf_imgs = []; imgs_at_depth = collections.Counter()
    for d, subdirs, files in os.walk(root):
        dep = d.rstrip("/").count("/") - base
        if dep > 0:
            depth_dirs[dep] += 1; depth_pat[dep][pattern(os.path.basename(d))] += 1
        n = sum(1 for f in files if os.path.splitext(f)[1].lower() in IMG)
        if n:
            imgs_at_depth[dep] += n
            if not [s for s in subdirs if not s.startswith(".")]: leaf_imgs.append(n)
    print("==", os.path.basename(root.rstrip("/")))
    for dep in sorted(depth_dirs): print(f"  depth {dep}: {depth_dirs[dep]} dirs, name patterns {dict(depth_pat[dep])}")
    print("  images by depth of their folder:", dict(sorted(imgs_at_depth.items())))
    if leaf_imgs:
        leaf_imgs.sort()
        q = lambda p: leaf_imgs[min(len(leaf_imgs)-1, int(p*len(leaf_imgs)))]
        print(f"  leaf folders with images: {len(leaf_imgs)}; images per leaf: min {leaf_imgs[0]}, median {q(0.5)}, p90 {q(0.9)}, max {leaf_imgs[-1]}")
