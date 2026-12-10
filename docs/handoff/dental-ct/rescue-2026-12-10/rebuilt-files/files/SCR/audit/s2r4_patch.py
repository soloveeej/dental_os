"""Round 4 of the stages 2-3 fixes (third recheck: S-A, m-A ... m-D and the survivors) - applied to wt_s2 once the
round-3 mutants are done.  usage: s2r4_patch.py <package dir>"""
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
    # the journal of the analysed map: also in predict's folder (third recheck m-A); where it was found
    ('''def _analysed_renumbering(out: Path, stem: str, labels_path, digests: set, seg_info: dict | None) -> dict | None:
    """Whether the map analysed now is a renumbered map, and what tells it (recheck N2; second recheck S-1, m-1, m-4):
    ``{"how": "journal", "doc": ...}`` - a journal is its own: the one in ``out``, or beside the map analysed (a
    renumbered map of another folder), when the map is that folder's renumbered map or its digest is the journal's;
    ``{"how": "name"}`` - it is such a folder's renumbered map, its journal gone; ``{"how": "predict_record"}`` -
    predict's record names its digest (a copy elsewhere); None - it is not.  The two without a journal carry predict's
    event when its record names this map's digest."""
    analysed = Path(labels_path).resolve()
    is_file = False
    for folder in dict.fromkeys((out.resolve(), analysed.parent)):
        ren_map = folder / f"{stem}_labels_scan_numbering.nii.gz"
        here = ren_map.is_file() and ren_map.resolve() == analysed
        is_file = is_file or here
        doc = _journal(folder, stem)
        if doc.get("event_id") and (here or doc.get("labels_scan_numbering_sha256") in digests):
            return {"how": "journal", "doc": doc}''',
     '''def _analysed_renumbering(out: Path, stem: str, labels_path, digests: set, seg_info: dict | None,
                          seg_dir: Path | None = None) -> dict | None:
    """Whether the map analysed now is a renumbered map, and what tells it (recheck N2; second recheck S-1, m-1, m-4;
    third recheck m-A): ``{"how": "journal", "doc": ..., "folder": ...}`` - a journal is its own: the one in ``out``,
    beside the map analysed (a renumbered map of another folder) or in predict's folder (a copy of the map made there),
    when the map is that folder's renumbered map or its digest is the journal's; ``{"how": "name"}`` - it is such a
    folder's renumbered map, its journal gone; ``{"how": "predict_record"}`` - predict's record names its digest (a
    copy elsewhere, its journal nowhere here); None - it is not.  The two without a journal carry predict's event when
    its record names this map's digest."""
    analysed = Path(labels_path).resolve()
    is_file = False
    folders = (out.resolve(), analysed.parent) + ((Path(seg_dir).resolve(),) if seg_dir is not None else ())
    for folder in dict.fromkeys(folders):
        ren_map = folder / f"{stem}_labels_scan_numbering.nii.gz"
        here = ren_map.is_file() and ren_map.resolve() == analysed
        is_file = is_file or here
        doc = _journal(folder, stem)
        if doc.get("event_id") and (here or doc.get("labels_scan_numbering_sha256") in digests):
            return {"how": "journal", "doc": doc, "folder": folder}'''),
    # a folder holds one renumbering (third recheck m-B)
    ('''def _earlier_renumbering(out: Path, stem: str, labels_path, digests: set, analysed_sha: str, seg_path,''',
     '''def _other_renumbering_here(out: Path, stem: str, labels_path, found: dict | None) -> str | None:
    """When the map analysed now is a renumbered map, ``out`` must not hold another renumbering of the study - its
    journal or its renumbered map, of another event: that one would be replaced or left beside an analysis of other
    numbers without a word (third recheck of stages 2-3, m-B).  Returns its event (or "unknown"), None when there is
    none.  A map that is no renumbering removes such files instead (recheck N2)."""
    if not found:
        return None
    doc = _journal(out, stem)
    ren_map = out / f"{stem}_labels_scan_numbering.nii.gz"
    own = found["doc"].get("event_id") if found["how"] == "journal" else None
    if doc.get("event_id") and doc["event_id"] != own:
        return doc["event_id"]
    if ren_map.is_file() and ren_map.resolve() != Path(labels_path).resolve() and not (
            own and doc.get("event_id") == own):
        return doc.get("event_id") or "unknown"
    return None


def _earlier_renumbering(out: Path, stem: str, labels_path, digests: set, analysed_sha: str, seg_path,'''),
    ('''    found = _analysed_renumbering(out, stem, labels_path, digests, seg_info)
    if found and found["how"] == "journal":''',
     '''    found = _analysed_renumbering(out, stem, labels_path, digests, seg_info,
                                  Path(seg_path).parent if seg_path is not None else None)
    if found and found["how"] == "journal":'''),
])

patch("src/dentalct/cli.py", [
    # before anything is written: the folder rule, and no further renumbering of a map without its journal
    ('''    raw_sha = PV.image_digest(raw_labels)
    if scans and confirm:''',
     '''    raw_sha = PV.image_digest(raw_labels)
    seg_dir = (_seg_path_next_to([image_path, labels_path], sid) or Path(".")).parent if seg_info is not None else None
    found = _analysed_renumbering(out, stem, labels_path, {labels_sha, raw_sha}, seg_info, seg_dir)
    other = _other_renumbering_here(out, stem, labels_path, found)
    if other:
        raise SystemExit(f"error: this folder holds another renumbering of the study (event {other}, "
                         "<ID>_renumbering.json): it would be replaced or left beside an analysis of other numbers - "
                         "analyse this renumbered map into its own folder or into one without a renumbering")
    if scans and confirm and found and found["how"] != "journal":
        raise SystemExit("error: this map is the scan's renumbering of an earlier run, but its journal is not here "
                         "(removed with a blocked analysis, or the map was moved): a further confirmed renumbering "
                         "would leave the earlier one unrecorded - confirm every change on predict's map (R-REV-04)")
    if scans and confirm:'''),
    ('''            before = _analysed_renumbering(out, stem, labels_path, {labels_sha, raw_sha}, seg_info)
            if before and before["how"] == "journal":
                prior = before["doc"]
                chain = [{k: prior[k] for k in (*RENUMBERING_KEYS, "confirmed_by", "software") if k in prior
                          and k != "earlier"}, *[e for e in prior.get("earlier") or [] if isinstance(e, dict)]]
            elif before:
                chain = [{"journal": "not_found", "known_by": before["how"], "labels_scan_numbering_sha256": labels_sha,
                          **({"event_id": before["event_id"]} if before["event_id"] else {})}]
            else:
                chain = []
            _log(f"[fusion] CBCT teeth renumbered from the scan, as {by} confirmed: "
                 + ", ".join(f"{o} -> {n}" for o, n in changes)''',
     '''            if found:                              # a journal's own map: a map without it was refused above
                prior = found["doc"]
                chain = [{k: prior[k] for k in (*RENUMBERING_KEYS, "confirmed_by", "software") if k in prior
                          and k != "earlier"}, *[e for e in prior.get("earlier") or [] if isinstance(e, dict)]]
            else:
                chain = []
            # who confirmed it: in the journal only, never on the console (third recheck of stages 2-3, m-D)
            _log("[fusion] CBCT teeth renumbered from the scan, as the doctor confirmed (who: in <ID>_renumbering.json): "
                 + ", ".join(f"{o} -> {n}" for o, n in changes)'''),
    # every applied renumbering: the study's meshes with the numbers before it go (third recheck S-A)
    ('''    carried = None
    if renumbered:
        gone, _ = _remove_fusion_of_other_events(out, stem, renumbering["event_id"])
        if gone:
            _log(f"[analyze] {len(gone)} fusion files of an earlier renumbering removed")''',
     '''    carried = None
    if renumbered:
        from .predict import remove_meshes

        gone, _ = _remove_fusion_of_other_events(out, stem, renumbering["event_id"])
        if gone:
            _log(f"[analyze] {len(gone)} fusion files of an earlier renumbering removed")
        # the study's meshes carry the numbers before this renumbering - predict's, or an earlier renumbered map's
        # written as the console advised: they go, in this folder, the renumbered map's and predict's (third recheck
        # S-A); `dentalct meshes` on the renumbered map writes them again
        if sum(remove_meshes(d, stem) for d in dict.fromkeys(
                d.resolve() for d in (out, Path(labels_path).parent, *((seg_dir,) if seg_dir else ())))):
            _log("[analyze] the study's meshes had the numbers before this renumbering: removed - write them again "
                 "from the renumbered map with `dentalct meshes`")'''),
    ('''    elif own_map and renumbered:
        from .predict import mark_superseded, remove_meshes

        mark_superseded(labels_path, f"{stem}_labels_scan_numbering.nii.gz", renumbering["event_id"],
                        renumbering["labels_scan_numbering_sha256"])
        # predict's meshes carry the old numbers (review of stages 2-3, minor 6): they go; `dentalct meshes` on the
        # renumbered map writes them again
        if remove_meshes(Path(labels_path).parent, stem):
            _log("[analyze] predict's meshes had the numbers before the renumbering: removed - write them again "
                 "from the renumbered map with `dentalct meshes`")
    elif renumbered and seg_path is not None and (
            (seg_info or {}).get("superseded_by_event") in _chain_events({"earlier": renumbering.get("earlier")})
            or (seg_info or {}).get("superseded_by_sha256") in {labels_sha, raw_sha}):''',
     '''    elif own_map and renumbered:
        from .predict import mark_superseded

        # predict's meshes went with the renumbering above (review of stages 2-3, minor 6)
        mark_superseded(labels_path, f"{stem}_labels_scan_numbering.nii.gz", renumbering["event_id"],
                        renumbering["labels_scan_numbering_sha256"])
    elif renumbered and seg_path is not None and \\
            (seg_info or {}).get("superseded_by_event") in _chain_events({"earlier": renumbering.get("earlier")}):'''),
])

patch("src/dentalct/report.py", [
    ('''def _earlier_renumberings_uk(ren: dict) -> str:
    """The renumberings the renumbered map had been through before this one (second recheck of stages 2-3, S-1)."""
    out = []
    for e in ren.get("earlier") or []:
        out.append("Мапу, номери якої змінено, теж було змінено за сканом раніше — журналу тієї зміни немає."
                   if e.get("journal") == "not_found" else
                   f"Раніше на цій мапі (запис — у тому ж файлі перенумерації): {_changes_uk(e.get('changes'))}.")
    return " ".join(out)''',
     '''def _earlier_renumberings_uk(ren: dict) -> str:
    """The renumberings the renumbered map had been through before this one, newest first (second recheck of stages
    2-3, S-1; a map without its journal is not renumbered again - third recheck)."""
    return " ".join(f"Раніше на цій мапі (запис — у тому ж файлі перенумерації): {_changes_uk(e.get('changes'))}."
                    for e in ren.get("earlier") or [])'''),
])
print("ok")
