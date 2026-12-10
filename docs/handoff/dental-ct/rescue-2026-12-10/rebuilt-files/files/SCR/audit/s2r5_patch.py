"""Round 5 of the stages 2-3 fixes (fourth recheck: m-E, m-F, the empty folder of a refused run).
usage: s2r5_patch.py <package dir>"""
import sys
from pathlib import Path

PKG = Path(sys.argv[1])


def patch(rel, pairs):
    p = PKG / rel
    s = p.read_text(encoding="utf-8")
    for a, b in pairs:
        assert s.count(a) == 1, (rel, a[:100], s.count(a))
        s = s.replace(a, b)
    p.write_text(s, encoding="utf-8")


patch("src/dentalct/cli.py", [
    # m-E: an intermediate map of a chain is a renumbered map - the chain up to it
    ('''    """Whether the map analysed now is a renumbered map, and what tells it (recheck N2; second recheck S-1, m-1, m-4;
    third recheck m-A): ``{"how": "journal", "doc": ..., "folder": ...}`` - a journal is its own: the one in ``out``,
    beside the map analysed (a renumbered map of another folder) or in predict's folder (a copy of the map made there),
    when the map is that folder's renumbered map or its digest is the journal's; ``{"how": "name"}`` - it is such a
    folder's renumbered map, its journal gone; ``{"how": "predict_record"}`` - predict's record names its digest (a
    copy elsewhere, its journal nowhere here); None - it is not.  The two without a journal carry predict's event when
    its record names this map's digest."""''',
     '''    """Whether the map analysed now is a renumbered map, and what tells it (recheck N2; second recheck S-1, m-1, m-4;
    third recheck m-A; fourth recheck m-E): ``{"how": "journal", "doc": ..., "folder": ...}`` - a journal is its own:
    the one in ``out``, beside the map analysed (a renumbered map of another folder) or in predict's folder (a copy of
    the map made there), when the map is that folder's renumbered map or its digest is the journal's - or the map is an
    intermediate one of that journal's chain (a copy taken between two renumberings: its digest is an earlier entry's),
    and then ``doc`` is the chain up to it and ``later`` the event whose journal holds it; ``{"how": "name"}`` - it is
    such a folder's renumbered map, its journal gone; ``{"how": "predict_record"}`` - predict's record names its digest
    (a copy elsewhere, its journal nowhere here); None - it is not.  The two without a journal carry predict's event
    when its record names this map's digest."""'''),
    ('''        if doc.get("event_id") and (here or doc.get("labels_scan_numbering_sha256") in digests):
            return {"how": "journal", "doc": doc, "folder": folder}
    mark = seg_info or {}''',
     '''        if doc.get("event_id") and (here or doc.get("labels_scan_numbering_sha256") in digests):
            return {"how": "journal", "doc": doc, "folder": folder}
    for folder in dict.fromkeys(folders):             # an intermediate map of a chain (fourth recheck, m-E)
        doc = _journal(folder, stem)
        earlier = [e for e in doc.get("earlier") or [] if isinstance(e, dict)] if doc.get("event_id") else []
        for i, e in enumerate(earlier):
            if e.get("event_id") and e.get("labels_scan_numbering_sha256") in digests:
                older = earlier[i + 1:]
                return {"how": "journal", "doc": {**{k: v for k, v in e.items() if k != "earlier"},
                                                  **({"earlier": older} if older else {})},
                        "folder": folder, "later": doc["event_id"]}
    mark = seg_info or {}'''),
    ('''        lines = [head + ": its journal stays and the analysis records the renumbering"
                 + (" and the earlier ones it holds" if doc.get("earlier") else "")''',
     '''        lines = [head + (f": a map between two renumberings - the journal of the later one (event {found['later']}) "
                         "holds it, and the analysis records the renumbering" if found.get("later") else
                         ": its journal stays and the analysis records the renumbering")
                 + (" and the earlier ones it holds" if doc.get("earlier") else "")'''),
    # the empty folder of a refused run (fourth recheck, cosmetic)
    ('''    out.mkdir(parents=True, exist_ok=True)        # after the refusals: a refused run leaves no folder behind
    # LPS + HU-like grey scale (no-op for volumes written by `predict`)''',
     '''    # LPS + HU-like grey scale (no-op for volumes written by `predict`)'''),
    ('''    if other:
        raise SystemExit(f"error: this folder holds another renumbering of the study (event {other}, "
                         "<ID>_renumbering.json): it would be replaced or left beside an analysis of other numbers - "
                         "analyse this renumbered map into its own folder or into one without a renumbering")
    if scans and confirm and found and found["how"] != "journal":
        raise SystemExit("error: this map is the scan's renumbering of an earlier run, but its journal is not here "
                         "(removed with a blocked analysis, or the map was moved): a further confirmed renumbering "
                         "would leave the earlier one unrecorded - confirm every change on predict's map (R-REV-04)")
''', '''    if other and other == (found or {}).get("later"):
        raise SystemExit(f"error: this folder holds a later renumbering of this map (event {other}, "
                         "<ID>_renumbering.json): its renumbered map and journal would go - analyse the later "
                         "renumbered map, or this one into a folder of its own (fourth recheck of stages 2-3, m-E)")
    if other:
        raise SystemExit(f"error: this folder holds another renumbering of the study (event {other}, "
                         "<ID>_renumbering.json): it would be replaced or left beside an analysis of other numbers - "
                         "analyse this renumbered map into its own folder or into one without a renumbering")
    if scans and confirm and found and found["how"] != "journal":
        raise SystemExit("error: this map is the scan's renumbering of an earlier run, but its journal is not here "
                         "(removed with a blocked analysis, or the map was moved): a further confirmed renumbering "
                         "would leave the earlier one unrecorded - confirm every change on predict's map (R-REV-04)")
    out.mkdir(parents=True, exist_ok=True)        # after the refusals: a refused run leaves no folder behind
'''),
    # m-F: which meshes went, and that meshes elsewhere keep the old numbers
    ('''        # the study's meshes carry the numbers before this renumbering - predict's, or an earlier renumbered map's
        # written as the console advised: they go, in this folder, the renumbered map's and predict's (third recheck
        # S-A); `dentalct meshes` on the renumbered map writes them again
        if sum(remove_meshes(d, stem) for d in dict.fromkeys(
                d.resolve() for d in (out, Path(labels_path).parent, *((seg_dir,) if seg_dir else ())))):
            _log("[analyze] the study's meshes had the numbers before this renumbering: removed - write them again "
                 "from the renumbered map with `dentalct meshes`")''',
     '''        # the study's meshes carry the numbers before this renumbering - predict's, or an earlier renumbered map's
        # written as the console advised: they go from meshes/ in this folder, the analysed map's and predict's (third
        # recheck S-A); written anywhere else they stay, and the console says so (fourth recheck m-F); `dentalct
        # meshes` on the renumbered map writes them again
        removed = sum(remove_meshes(d, stem) for d in dict.fromkeys(
            d.resolve() for d in (out, Path(labels_path).parent, *((seg_dir,) if seg_dir else ()))))
        _log("[analyze] the study's meshes have the numbers before this renumbering: "
             + ("removed from meshes/ in this folder, in the analysed map's and in predict's; " if removed else "")
             + "meshes written anywhere else keep those numbers - write them again from the renumbered map with "
               "`dentalct meshes`")'''),
])
print("ok")
