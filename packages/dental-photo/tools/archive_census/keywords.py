# What the top-level folders of 5.2 are about - keyword classes only, never the names.
import os, re, sys
K = {"orthodontics/aligners": r"орто|ortho|елайн|элайн|align|invis|брекет|bracket|капп?", "before/after": r"\bдо\b|після|после|before|after|результат|result",
     "veneers/aesthetics": r"вінір|винир|veneer|естет|эстет|aesthet|esthet|smile|посміш|улыб", "implants/surgery": r"імплант|имплант|implant|хір|хир|surg",
     "prosthetics": r"протез|prost|коронк|crown", "photo/protocol": r"фото|photo|протокол|protocol", "cases/patients": r"кейс|case|пацієнт|пациент|patient",
     "scans/cad": r"скан|scan|stl|exocad|3shape|cad|модел|model", "children": r"діт|дет|kid|child", "misc": r"нов|new|інш|друг|other|misc|temp"}
root = sys.argv[1]
for i, name in enumerate(sorted(n for n in os.listdir(root) if not n.startswith(".") and os.path.isdir(os.path.join(root, n))), 1):
    hits = [k for k, rx in K.items() if re.search(rx, name, re.IGNORECASE)]
    sub = [s for s in os.listdir(os.path.join(root, name)) if not s.startswith(".")]
    nd = sum(os.path.isdir(os.path.join(root, name, s)) for s in sub)
    print(f"top folder #{i}: keyword classes {hits or ['none']}; {nd} subfolders, {len(sub) - nd} files")
