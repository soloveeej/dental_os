/* DICOM de-identification for CBCT exports, used by tools/dicom-anonymizer.html.  Its test runs it under Node.js
 * (tests/test_data_transfer_texts.py; only with DENTALCT_DCMJS - a node_modules folder holding dcmjs - else skipped).
 * PARTIAL - not the PS3.15 Basic Profile (dental-ct audit of 17.11.2026, P0-01): pixel data is left untouched
 * (any transfer syntax), so the face stays in the volume.  Removed: the tags in REMOVE (patient, physicians,
 * institution, device serial, study/series/acquisition dates and times, some descriptions), all private tags
 * (odd groups), person names at the top level, the patient's name and ID inside sequence items, and text fields
 * (PN, LO, SH, LT, ST, UT, DA, DT, TM, AE, UC - not CS or UR) holding a part of 3+ characters of the patient's name
 * or ID (an ID part of 1-4 digits is not looked for).  Replaced: patient name and ID at the top level by the case
 * code; the five UID attributes in UID_TAGS by new 2.25.<random> UIDs (consistently within one run).  Many
 * attributes of PS3.15 Table E.1-1 remain (other dates and times, other UIDs, other patient-module attributes, free
 * text), so the files are marked Patient Identity Removed = NO and Recognizable Visual Features = YES.  The archive
 * stays in the clinic (R-ANON-02, OQ10 a; never on RunPod, Q5 a). */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.AnonCore = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  // tags as GGGGEEEE (dcmjs dictionary keys)
  const REMOVE = [
    "00100030", "00100032", "00100040", "00101010", "00101020", "00101030", "00101000", "00101001",
    "00101002", "00101005", "00101040", "00101060", "00102154", "00102160", "00102180", "001021B0",
    "001021F0", "00104000", "00101090", "00100050", "00100101", "00100102", "00102297", "00102299",
    "00080080", "00080081", "00080082", "00081040", "00080090", "00080092", "00080094", "00080096",
    "00081048", "00081049", "00081050", "00081052", "00081060", "00081062", "00081070", "00081072",
    "00321032", "00321033", "00080050", "00200010", "00081030", "0008103E", "00081010", "00181000",
    "00080020", "00080021", "00080022", "00080023", "0008002A", "00080030", "00080031", "00080032",
    "00080033", "00080012", "00080013", "00400244", "00400245", "00400250", "00400251", "00400253",
    "00400254", "00400280", "00321060", "00380010", "00380300", "00380500", "00400006", "00402016",
    "00402017", "00081120", "00400275", "00081111", "00081110", "00081140", "00081250", "00080201",
    "00181030", "00181400", "00204000", "00284000", "00081084", "00101080", "00101081", "00380400",
    "00102110", "00321070", "00400241", "00400242", "00400243", "00400010", "00400011", "00180010",
    "00080014", "04000561", "00120062", "00120063",
  ];
  const UID_TAGS = ["0020000D", "0020000E", "00080018", "00200052", "00081155"];

  function newUid() {
    // 2.25.<128-bit random as decimal>
    const bytes = new Uint8Array(16);
    (typeof crypto !== "undefined" && crypto.getRandomValues ? crypto : require("crypto").webcrypto)
      .getRandomValues(bytes);
    let n = 0n;
    for (const b of bytes) n = (n << 8n) + BigInt(b);
    return "2.25." + n.toString();
  }

  function strValues(el) {
    if (!el || !el.Value) return [];
    return el.Value.map((v) => (typeof v === "object" && v !== null && v.Alphabetic) ? v.Alphabetic : v)
      .filter((v) => typeof v === "string");
  }

  function scrub(dict, uidMap, secrets, stats, depth) {
    for (const tag of Object.keys(dict)) {
      const group = parseInt(tag.substring(0, 4), 16);
      const el = dict[tag];
      if (group % 2 === 1) { delete dict[tag]; stats.privateRemoved++; continue; }
      if (REMOVE.includes(tag)) { delete dict[tag]; stats.removed++; continue; }
      if (el.vr === "UI" && el.Value && UID_TAGS.includes(tag)) {
        el.Value = el.Value.map((u) => { if (!uidMap[u]) uidMap[u] = newUid(); return uidMap[u]; });
        stats.uids++;
        continue;
      }
      if (el.vr === "SQ" && Array.isArray(el.Value)) {
        for (const item of el.Value) if (item && typeof item === "object") scrub(item, uidMap, secrets, stats, depth + 1);
        continue;
      }
      if (tag === "00100010" || tag === "00100020") {                  // replaced afterwards at the top level;
        if (depth > 0) { delete dict[tag]; stats.removed++; }           // inside a sequence item: removed
        continue;
      }
      if (["PN", "LO", "SH", "LT", "ST", "UT", "DA", "DT", "TM", "AE", "UC"].includes(el.vr)) {
        const vals = strValues(el);
        if (vals.some((v) => secrets.some((s) => s && v.toUpperCase().includes(s)))) {
          delete dict[tag];
          stats.leaksRemoved++;
        } else if (el.vr === "PN" && depth === 0 && tag !== "00100010") {
          delete dict[tag];
          stats.removed++;
        }
      }
    }
  }

  function secretsOf(dict) {
    const out = [];
    for (const t of ["00100010", "00100020", "00100030", "00101000", "00101001"]) {
      for (const v of strValues(dict[t])) {
        for (const part of String(v).split(/[\^\s,]+/)) if (part.length >= 3) out.push(part.toUpperCase());
      }
    }
    return out.filter((s) => !/^\d{1,4}$/.test(s));
  }

  /** De-identify one DICOM file.  Returns {buffer, info} or null when it is not DICOM. */
  function anonymizeFile(dcmjs, arrayBuffer, caseCode, uidMap, keepSecretsFrom) {
    const u8 = new Uint8Array(arrayBuffer);
    if (u8.length < 132 || String.fromCharCode(u8[128], u8[129], u8[130], u8[131]) !== "DICM") return null;
    const dcm = dcmjs.data.DicomMessage.readFile(arrayBuffer, { ignoreErrors: true });
    const dict = dcm.dict;
    const info = {
      study: strValues(dict["0020000D"])[0] || "",
      series: strValues(dict["0020000E"])[0] || "",
      modality: strValues(dict["00080060"])[0] || "",
      rows: dict["00280010"] && dict["00280010"].Value ? dict["00280010"].Value[0] : 0,
      cols: dict["00280011"] && dict["00280011"].Value ? dict["00280011"].Value[0] : 0,
      frames: dict["00280008"] && dict["00280008"].Value ? parseInt(dict["00280008"].Value[0]) : 1,
      burnedIn: (strValues(dict["00280301"])[0] || "").toUpperCase() === "YES",
      sopClass: strValues(dict["00080016"])[0] || "",
    };
    const secrets = (keepSecretsFrom || []).concat(secretsOf(dict));
    const stats = { removed: 0, privateRemoved: 0, uids: 0, leaksRemoved: 0 };
    scrub(dict, uidMap, secrets, stats, 0);
    dict["00100010"] = { vr: "PN", Value: [{ Alphabetic: caseCode }] };
    dict["00100020"] = { vr: "LO", Value: [caseCode] };
    dict["00120062"] = { vr: "CS", Value: ["NO"] };                  // Patient Identity Removed: partial only
    dict["00120063"] = { vr: "LO", Value: ["dental-ct browser anonymizer: partial, pixel data unchanged"] };
    dict["00280302"] = { vr: "CS", Value: ["YES"] };                 // Recognizable Visual Features: the face
    const meta = dcm.meta;
    if (meta["00020003"] && meta["00020003"].Value) {
      const sop = strValues(dict["00080018"])[0];
      meta["00020003"].Value = [sop || newUid()];
    }
    for (const t of Object.keys(meta)) {
      if (["00020016", "00020100", "00020102"].includes(t)) delete meta[t];  // source AE / private info
    }
    const out = dcm.write();
    return { buffer: out, info, stats, secrets };
  }

  return { anonymizeFile, newUid, REMOVE, UID_TAGS };
});
