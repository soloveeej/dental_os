"""HTTP API (api/openapi.yaml) on the encrypted local store - the development and single-clinic deployment.

Production swaps the pieces behind the same contract (spec 3.1): OIDC instead of static tokens, SeaweedFS +
KMS instead of `LocalStore`, arq/Valkey workers instead of the in-process executor, PostgreSQL for metadata.

Access control (spec 13.2): bearer tokens map to an actor with a role
  doctor     everything clinical, including review and deletion
  assistant  cases, uploads, reading photos and results; no review, no deletion
  service    block 3: analyses and planner inputs only
  admin      deletion and retention; no clinical review and no photo content (break-glass in production)
  auditor    catalog only here; the audit log is exported for the DPO outside the API
Every read of a photo or a result and every change is written to the audit log (identifiers only).
"""
from __future__ import annotations

import copy
import hashlib
import io
import json
import os
import re
import shutil
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse

from .. import __version__
from ..analyzers.qc.rules import assess_quality
from ..analyzers.view.models import DoctorView
from ..audit.log import AuditLog, head_key
from ..contracts import validate_result
from ..core.config import Config, load_config
from ..core.types import CameraInfo, ImageState, NormalizedImage, PatientContext, ViewPrediction
from ..ingest.normalize import UnsupportedMedia, encode_master, normalize_image, technical_exif
from ..pipeline.assemble import image_json
from ..pipeline.run import CaseInput, ImageInput, Providers, run_case
from ..norms.lookup import flag_for
from ..report.summary import rebuild_parameter_texts
from ..storage.local import LocalStore, load_master_key
from .validation import CASE_ID_PATTERN, ID_PATTERN, LANDMARK_PATTERN, TIMEPOINT_PATTERN, validate_component

MAX_UPLOAD = 50 * 1024 * 1024
ROLES = {"doctor", "assistant", "service", "admin", "auditor"}  # annotator and ml_engineer work in CVAT / training
CAN = {
    "case.write": {"doctor", "assistant"}, "case.read": {"doctor", "assistant"},
    "image.write": {"doctor", "assistant"}, "image.read": {"doctor", "assistant"}, "image.correct": {"doctor"},
    "image.delete": {"doctor", "admin"}, "analysis.start": {"doctor", "assistant"},
    "analysis.read": {"doctor", "assistant", "service"}, "planner.read": {"doctor", "service"},
    "review": {"doctor"}, "catalog.read": {"doctor", "assistant", "service", "admin", "auditor"},
}
# admin has no clinical read permission: content access for support goes through break-glass (production).


class ApiError(HTTPException):
    def __init__(self, status: int, title: str, code: str | None = None, detail: str | None = None):
        super().__init__(status, detail=title)
        self.problem = {"type": "about:blank", "title": title, "status": status, **({"code": code} if code else {}),
                        **({"detail": detail} if detail else {})}


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def default_providers(cfg: Config) -> Providers:
    """MediaPipe Face Landmarker when its model asset is configured ($PHOTOANALYSIS_MEDIAPIPE_TASK)."""
    task = os.environ.get("PHOTOANALYSIS_MEDIAPIPE_TASK")
    if not task:
        return Providers()
    from ..analyzers.face_landmarks.providers import MediaPipeFaceLandmarks
    from ..models.registry import ModelUnavailable

    try:
        return Providers(face=MediaPipeFaceLandmarks(cfg, task))
    except ModelUnavailable:
        return Providers()


def create_app(data_dir: str | os.PathLike | None = None, tokens: dict[str, dict[str, str]] | None = None,
               config: Config | None = None, insecure_dev: bool | None = None, synchronous: bool = False,
               providers: Providers | None = None) -> FastAPI:
    root = Path(data_dir or os.environ.get("PHOTOANALYSIS_DATA", "./data"))
    insecure = insecure_dev if insecure_dev is not None else os.environ.get("PHOTOANALYSIS_DEV_INSECURE") == "1"
    master = load_master_key(root, insecure_dev=insecure)
    store = LocalStore(root / "objects", master)
    audit = AuditLog(root / "audit" / "audit.jsonl", key=head_key(master))
    cfg = config or load_config()
    providers = providers if providers is not None else default_providers(cfg)
    token_map = tokens if tokens is not None else json.loads(os.environ.get("PHOTOANALYSIS_TOKENS", "{}"))
    executor = ThreadPoolExecutor(max_workers=1)
    app = FastAPI(title="Dental photo analysis", version=__version__)

    @app.exception_handler(ApiError)
    async def _problem(_: Request, exc: ApiError):
        return JSONResponse(exc.problem, status_code=exc.status_code, media_type="application/problem+json")

    def actor(authorization: str | None = Header(default=None)) -> dict[str, str]:
        if not authorization or not authorization.lower().startswith("bearer "):
            raise ApiError(401, "missing bearer token")
        who = token_map.get(authorization.split(" ", 1)[1].strip())
        if not who or who.get("role") not in ROLES:
            raise ApiError(401, "invalid token")
        return who

    def need(who: dict[str, str], perm: str) -> None:
        if who["role"] not in CAN[perm]:
            raise ApiError(403, f"role {who['role']} may not {perm}")

    def tp_kind(tp: str) -> dict[str, Any]:
        if tp.startswith("progress-"):
            return {"kind": "progress", "index": int(tp.split("-")[1])}
        return {"kind": tp, "index": 0}

    # --- request checks --------------------------------------------------------------------------------
    def check_path(case_id: str | None = None, timepoint: str | None = None, image_id: str | None = None,
                   analysis_id: str | None = None) -> None:
        for value, pattern, what in ((case_id, CASE_ID_PATTERN, "case_id"), (timepoint, TIMEPOINT_PATTERN, "timepoint"),
                                     (image_id, ID_PATTERN, "image_id")):
            if value is not None and not re.match(pattern, value):
                raise ApiError(400, f"malformed {what}")
        if analysis_id is not None:
            _uuid(analysis_id, "analysis_id")

    def _uuid(value: str, what: str) -> str:
        try:
            return str(uuid.UUID(value))
        except (ValueError, AttributeError, TypeError):
            raise ApiError(400, f"malformed {what}")

    def check_body(component: str, body: Any) -> None:
        errs = validate_component(component, body)
        if errs:
            raise ApiError(422, "request does not match the contract", detail="; ".join(errs[:5]))

    # Idempotency (spec 7): a key is bound to the operation, the case and time point, and the request itself.
    def _idem_id(scope: str, key: str) -> str:
        return "i_" + hashlib.sha256(f"{scope}|{_uuid(key, 'Idempotency-Key')}".encode()).hexdigest()[:40]

    def idem_get(scope: str, key: str, fingerprint: str) -> Any | None:
        iid = _idem_id(scope, key)
        if not store.exists("idempotency", iid):
            return None
        rec = store.get_json("idempotency", iid)
        if rec["fingerprint"] != fingerprint:
            raise ApiError(422, "Idempotency-Key reused for a different request")
        return rec["response"]

    def idem_put(scope: str, key: str, fingerprint: str, response: Any, refs: list[str]) -> None:
        store.put_json("idempotency", _idem_id(scope, key), {"fingerprint": fingerprint, "response": response, "refs": refs})

    # --- cases ------------------------------------------------------------------------------------------
    @app.post("/v1/cases", status_code=201)
    def create_case(body: dict[str, Any], who=Depends(actor)):
        need(who, "case.write")
        check_body("CaseCreate", body)  # patient: age and sex only - no names, contacts or dates (spec 13.2)
        case_id = body["case_id"]
        check_path(case_id=case_id)       # the patient's pseudonym only (audit P2-16)
        if store.exists("cases", case_id):
            raise ApiError(409, "case exists")
        doc = {"case_id": case_id, "created_at": _now(), "patient": body.get("patient") or {},
               "norm_profile_id": body.get("norm_profile_id"), "complaints_text": body.get("complaints_text"),
               "aesthetic_priorities": body.get("aesthetic_priorities") or [], "timepoints": []}
        store.put_json("cases", case_id, doc, {"case_id": case_id})
        audit.record(who, "case.create", case_id)
        return doc

    def load_case(case_id: str) -> dict[str, Any]:
        check_path(case_id=case_id)
        if not store.exists("cases", case_id):
            raise ApiError(404, "case not found")
        return store.get_json("cases", case_id)

    @app.get("/v1/cases/{case_id}")
    def get_case(case_id: str, who=Depends(actor)):
        need(who, "case.read")
        doc = load_case(case_id)
        audit.record(who, "case.read", case_id)
        return doc

    # --- images -----------------------------------------------------------------------------------------
    def _normalized_from(meta: dict[str, Any], master: bytes) -> NormalizedImage:
        from PIL import Image

        pixels = np.asarray(Image.open(io.BytesIO(master)).convert("RGB"), np.uint8).copy()
        cam = CameraInfo(**meta["camera"])
        return NormalizedImage(meta["image_id"], pixels, meta["sha256_original"], meta["filename"],
                               meta["exif_orientation"], np.array(meta["transform"], float), meta.get("icc_source"),
                               cam, None, meta.get("jpeg_quality"), True)

    def _view_source(v: dict[str, Any]) -> str:
        # a view without a recorded author counts as not confirmed by the doctor (audit P1-13)
        return "doctor" if v.get("source") == "doctor" else "assistant"

    def _state_of(meta: dict[str, Any], img: NormalizedImage) -> ImageState:
        v = meta.get("view") or {}
        view = ViewPrediction(v.get("view_type", "unknown"), 1.0 if v else 0.0, source=_view_source(v) if v else "model",
                              visible_side=v.get("side", "none"), arch=v.get("arch", "none"))
        s = ImageState(image=img, view=view, side=view.visible_side, arch=view.arch,
                       days_from_anchor=meta.get("days_from_anchor"))
        s.status = "excluded_by_doctor" if meta.get("excluded") else "analyzed"
        s.qc = assess_quality(s, cfg)
        return s

    @app.post("/v1/cases/{case_id}/timepoints/{timepoint}/images", status_code=201)
    async def upload_image(case_id: str, timepoint: str, file: UploadFile = File(...), view_hint: str | None = Form(default=None),
                           days_from_anchor: int | None = Form(default=None),
                           idempotency_key: str = Header(alias="Idempotency-Key"), who=Depends(actor)):
        need(who, "image.write")
        check_path(case_id=case_id, timepoint=timepoint)
        case = load_case(case_id)
        data = await file.read()
        scope = f"upload|{case_id}|{timepoint}"
        fingerprint = hashlib.sha256(data + f"|{view_hint}|{days_from_anchor}".encode()).hexdigest()
        replay = idem_get(scope, idempotency_key, fingerprint)
        if replay is not None:
            return JSONResponse(replay, status_code=201)
        if len(data) > MAX_UPLOAD:
            raise ApiError(413, "file too large", "QC_UPLOAD_LIMIT")
        if view_hint is not None and view_hint not in cfg.views["views"]:
            raise ApiError(422, "unknown view_hint")
        image_id = f"img_{uuid.uuid4().hex[:12]}"
        # the uploaded file name is not kept: it often contains the patient's name (spec 13.2)
        ext = Path(file.filename or "").suffix.lower()[:6]
        try:
            img = normalize_image(data, image_id, f"{image_id}{ext}")
        except UnsupportedMedia as exc:
            raise ApiError(415, "unsupported media", "UNSUPPORTED_MEDIA", str(exc))
        meta = {"image_id": image_id, "case_id": case_id, "timepoint": timepoint, "filename": img.original_filename,
                "sha256_original": img.sha256_original, "exif_orientation": img.exif_orientation,
                "transform": img.transform.tolist(), "icc_source": img.icc_source, "camera": vars(img.camera),
                # minimisation (spec 13.2): no absolute dates - only the day from the patient's anchor, which comes
                # with the upload (photoanalysis import's manifest_photo.csv; audit P2-01)
                "jpeg_quality": img.jpeg_quality, "days_from_anchor": days_from_anchor,
                # who named the view is kept: an assistant's view waits for the doctor (audit P1-13)
                "view": {"view_type": view_hint, "side": "none", "arch": "none",
                         "source": "doctor" if who["role"] == "doctor" else "assistant"} if view_hint else None,
                "corrections": [], "landmark_overrides": {}, "excluded": False, "uploaded_by": who["user_id"]}
        store.put("images", image_id, encode_master(img, technical_exif=technical_exif(data)), {"case_id": case_id})
        result = image_json(_state_of(meta, img))
        meta["fast_result"] = result
        store.put_json("image_meta", image_id, meta, {"case_id": case_id})
        if timepoint not in case["timepoints"]:
            case["timepoints"].append(timepoint)
            store.put_json("cases", case_id, case, {"case_id": case_id})
        idem_put(scope, idempotency_key, fingerprint, result, [image_id])
        audit.record(who, "image.upload", image_id, case_id=case_id, timepoint=timepoint, sha256=img.sha256_original)
        return result

    def image_meta(image_id: str) -> dict[str, Any]:
        check_path(image_id=image_id)
        if not store.exists("image_meta", image_id):
            raise ApiError(404, "image not found")
        return store.get_json("image_meta", image_id)

    def timepoint_images(case_id: str, timepoint: str) -> list[dict[str, Any]]:
        out = []
        for iid in store.list("image_meta"):
            m = store.get_json("image_meta", iid)
            if m["case_id"] == case_id and m["timepoint"] == timepoint:
                out.append(m)
        return out

    def analyses_of(case_id: str, timepoint: str) -> list[str]:
        out = []
        for aid in store.list("analyses"):
            a = store.get_json("analyses", aid)
            if a["case_id"] == case_id and a["timepoint"] == timepoint:
                out.append(aid)
        return out

    @app.get("/v1/cases/{case_id}/timepoints/{timepoint}/images")
    def list_images(case_id: str, timepoint: str, who=Depends(actor)):
        need(who, "image.read")
        check_path(case_id=case_id, timepoint=timepoint)
        load_case(case_id)
        items = [m["fast_result"] for m in timepoint_images(case_id, timepoint)]
        audit.record(who, "image.list", f"{case_id}/{timepoint}")
        return {"items": items}

    @app.get("/v1/images/{image_id}")
    def get_image(image_id: str, who=Depends(actor)):
        need(who, "image.read")
        m = image_meta(image_id)
        audit.record(who, "image.read_meta", image_id)
        return m["fast_result"]

    @app.patch("/v1/images/{image_id}")
    def correct_image(image_id: str, body: dict[str, Any], who=Depends(actor)):
        need(who, "image.correct")
        check_body("ImagePatch", body)
        m = image_meta(image_id)
        if analyses_of(m["case_id"], m["timepoint"]):
            # once a result exists, changes go through the review so that they enter its record (spec 7)
            raise ApiError(409, "the time point has an analysis: use the review", "USE_REVIEW")
        if "view_type" in body:
            m["view"] = {"view_type": body["view_type"], "side": body.get("side", "none"), "arch": body.get("arch", "none"),
                         "source": "doctor"}
        elif ("side" in body or "arch" in body) and m.get("view"):
            m["view"].update({k: body[k] for k in ("side", "arch") if k in body})
            m["view"]["source"] = "doctor"   # the doctor confirmed the view while naming its side
        if "parity" in body:
            m["parity"] = body["parity"]
        if "excluded" in body:
            m["excluded"] = bool(body["excluded"])
        m["corrections"].append({"by": who["user_id"], "at": _now(), **body})
        img = _normalized_from(m, store.get("images", image_id))
        m["fast_result"] = image_json(_state_of(m, img))
        store.put_json("image_meta", image_id, m, {"case_id": m["case_id"]})
        audit.record(who, "image.correct", image_id, fields=",".join(sorted(set(body) - {"reason"})))
        return m["fast_result"]

    def _delete_analysis(aid: str, who: dict[str, str], why: str) -> None:
        for key in [k for k in store.list("overlays") if k.startswith(f"{aid}__")]:
            store.delete("overlays", key)
        store.delete("analyses", aid)
        audit.record(who, "analysis.delete", aid, reason=why)

    @app.delete("/v1/images/{image_id}", status_code=204)
    def delete_image(image_id: str, who=Depends(actor)):
        need(who, "image.delete")
        m = image_meta(image_id)
        store.delete("images", image_id)
        store.delete("image_meta", image_id)
        # cascade (spec 13.2): results and overlays computed with this photo, and replayable upload records
        gone = set()
        for aid in analyses_of(m["case_id"], m["timepoint"]):
            _delete_analysis(aid, who, f"image {image_id} deleted")
            gone.add(aid)
        for iid in list(store.list("idempotency")):
            if set(store.get_json("idempotency", iid).get("refs", [])) & ({image_id} | gone):
                store.delete("idempotency", iid)
        audit.record(who, "image.delete", image_id, case_id=m["case_id"], analyses_deleted=len(gone))
        return Response(status_code=204)

    @app.get("/v1/images/{image_id}/content")
    def get_image_content(image_id: str, variant: str = "normalized", who=Depends(actor)):
        need(who, "image.read")
        image_meta(image_id)
        if variant not in ("normalized", "thumbnail"):
            raise ApiError(400, "variant must be normalized or thumbnail")
        data = store.get("images", image_id)
        if variant == "thumbnail":
            from PIL import Image

            im = Image.open(io.BytesIO(data)).convert("RGB")
            im.thumbnail((512, 512))
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=85)
            data, media = buf.getvalue(), "image/jpeg"
        else:
            media = "image/png"
        audit.record(who, "image.read_content", image_id, variant=variant)
        return Response(data, media_type=media, headers={"Cache-Control": "no-store"})

    @app.get("/v1/cases/{case_id}/timepoints/{timepoint}/protocol")
    def protocol_status(case_id: str, timepoint: str, who=Depends(actor)):
        need(who, "image.read")
        check_path(case_id=case_id, timepoint=timepoint)
        from ..analyzers.protocol.completeness import assess_protocol

        load_case(case_id)
        states = []
        for m in timepoint_images(case_id, timepoint):
            img = _normalized_from(m, store.get("images", m["image_id"]))
            states.append(_state_of(m, img))
        return assess_protocol(states, cfg)

    # --- analyses ---------------------------------------------------------------------------------------
    class AnalysisFailed(Exception):
        pass

    def _case_input(case: dict[str, Any], timepoint: str, language: str,
                    metas: dict[str, dict[str, Any]] | None = None) -> CaseInput:
        images = []
        for m in timepoint_images(case["case_id"], timepoint):
            m = (metas or {}).get(m["image_id"], m)
            img = _normalized_from(m, store.get("images", m["image_id"]))
            v = m.get("view")
            images.append(ImageInput(b"", m["filename"], image_id=m["image_id"], normalized=img,
                                     view_hint=DoctorView(v["view_type"], v.get("side", "none"), v.get("arch", "none"),
                                                          source=_view_source(v)) if v else None,
                                     parity_hint=m.get("parity"), capture_day=m.get("days_from_anchor"),
                                     excluded=m.get("excluded", False),
                                     landmark_overrides={k: tuple(v) for k, v in m.get("landmark_overrides", {}).items()}))
        p = case.get("patient") or {}
        patient = PatientContext(age_years=p.get("age_years"), sex=p.get("sex", "unspecified"),
                                 norm_profile_id=case.get("norm_profile_id"),
                                 aesthetic_priorities=list(case.get("aesthetic_priorities") or []))
        return CaseInput(case_id=case["case_id"], images=images, timepoint=tp_kind(timepoint), patient=patient,
                         language=language)

    def _analyze(a: dict[str, Any], metas: dict[str, dict[str, Any]] | None = None) -> tuple[dict[str, Any], dict[str, bytes]]:
        """Run the pipeline without storing anything; raises AnalysisFailed with the contract problems."""
        analysis_id = a["analysis_id"]
        case = load_case(a["case_id"])
        out_dir = root / "tmp" / f"{analysis_id}_{uuid.uuid4().hex[:6]}"
        res = run_case(_case_input(case, a["timepoint"], a["language"], metas), cfg, providers, out_dir=out_dir)
        doc = res.result
        doc["analysis_id"] = analysis_id
        doc["revision"] = a.get("revision", 1)
        svgs = {}
        for ov in doc.get("overlays", []):
            path = out_dir / ov["uri"]
            svgs[ov["overlay_id"]] = path.read_bytes()
            path.unlink()
            ov["uri"] = f"/v1/analyses/{analysis_id}/overlays/{ov['overlay_id']}"
        shutil.rmtree(out_dir, ignore_errors=True)
        problems = res.problems or validate_result(doc, cfg)  # again, with the API's ids and URIs
        if problems:
            raise AnalysisFailed("; ".join(problems[:5]))
        return doc, svgs

    def _store_overlays(analysis_id: str, svgs: dict[str, bytes]) -> None:
        for key in [k for k in store.list("overlays") if k.startswith(f"{analysis_id}__")]:
            store.delete("overlays", key)
        for oid, data in svgs.items():
            store.put("overlays", f"{analysis_id}__{oid}", data)

    def _run(analysis_id: str) -> None:
        a = store.get_json("analyses", analysis_id)
        a["state"], a["stage"], a["progress"] = "running", "analysis", 0.1
        store.put_json("analyses", analysis_id, a)
        try:
            doc, svgs = _analyze(a)
            _store_overlays(analysis_id, svgs)
            a.update(state="completed", progress=1.0, stage="done", result=doc, error=None)
        except AnalysisFailed as exc:
            a.update(state="failed", progress=1.0, stage="done", result=None,
                     error={"type": "about:blank", "title": "result contract violated", "status": 500, "detail": str(exc)})
        except Exception as exc:  # the envelope reports the failure; details stay in the server log
            a.update(state="failed", progress=1.0, stage="error", result=None,
                     error={"type": "about:blank", "title": "analysis failed", "status": 500, "detail": type(exc).__name__})
        store.put_json("analyses", analysis_id, a)

    @app.post("/v1/cases/{case_id}/timepoints/{timepoint}/analyses", status_code=202)
    def start_analysis(case_id: str, timepoint: str, body: dict[str, Any] | None = None,
                       idempotency_key: str = Header(alias="Idempotency-Key"), who=Depends(actor)):
        need(who, "analysis.start")
        check_path(case_id=case_id, timepoint=timepoint)
        load_case(case_id)
        body = body or {}
        check_body("AnalysisRequest", body)
        scope = f"analysis|{case_id}|{timepoint}"
        fingerprint = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
        replay = idem_get(scope, idempotency_key, fingerprint)
        if replay is not None:
            return JSONResponse(replay, status_code=202)
        if not timepoint_images(case_id, timepoint):
            raise ApiError(422, "no images in this time point")
        analysis_id = str(uuid.uuid4())
        envelope = {"analysis_id": analysis_id, "state": "queued", "progress": 0.0, "stage": "queued", "revision": 1,
                    "result": None, "error": None}
        store.put_json("analyses", analysis_id, {**envelope, "case_id": case_id, "timepoint": timepoint,
                                                 "language": body.get("language", "uk")}, {"case_id": case_id})
        idem_put(scope, idempotency_key, fingerprint, envelope, [analysis_id])
        audit.record(who, "analysis.start", analysis_id, case_id=case_id, timepoint=timepoint)
        if synchronous:
            _run(analysis_id)
        else:
            executor.submit(_run, analysis_id)
        return envelope

    def load_analysis(analysis_id: str) -> dict[str, Any]:
        check_path(analysis_id=analysis_id)
        if not store.exists("analyses", analysis_id):
            raise ApiError(404, "analysis not found")
        return store.get_json("analyses", analysis_id)

    def envelope_of(a: dict[str, Any]) -> dict[str, Any]:
        return {k: a.get(k) for k in ("analysis_id", "state", "progress", "stage", "revision", "result", "error")}

    @app.get("/v1/analyses/{analysis_id}")
    def get_analysis(analysis_id: str, response: Response, who=Depends(actor)):
        need(who, "analysis.read")
        a = load_analysis(analysis_id)
        response.headers["ETag"] = f'"{a.get("revision", 1)}"'
        audit.record(who, "analysis.read", analysis_id)
        return envelope_of(a)

    @app.get("/v1/analyses/{analysis_id}/events")
    def analysis_events(analysis_id: str, who=Depends(actor)):
        need(who, "analysis.read")
        a = load_analysis(analysis_id)

        def gen():
            yield f"event: state\ndata: {json.dumps({'state': a['state'], 'progress': a.get('progress'), 'stage': a.get('stage')})}\n\n"
        return StreamingResponse(gen(), media_type="text/event-stream")

    @app.get("/v1/analyses/{analysis_id}/planner-inputs")
    def planner_inputs(analysis_id: str, who=Depends(actor)):
        need(who, "planner.read")
        a = load_analysis(analysis_id)
        doc = a.get("result")
        if not doc:
            raise ApiError(404, "analysis has no result yet")
        used = {pi["calibration_id"] for pi in doc["planner_inputs"] if pi.get("calibration_id")}
        inputs_of = {pi["parameter_id"] for pi in doc["planner_inputs"]}
        audit.record(who, "planner.read", analysis_id)
        return {"analysis_id": analysis_id, "revision": doc["revision"], "review_status": doc["doctor_review"]["status"],
                "conventions": doc["conventions"],
                "aesthetic_priorities": doc.get("patient_context", {}).get("aesthetic_priorities", []),
                "calibrations": [c for c in doc["calibrations"] if c["calibration_id"] in used],
                "planner_inputs": doc["planner_inputs"],
                # what contradicts an input travels with it (audit P2-13): block 3 must not take it silently
                "contradictions": [c for c in doc["contradictions"] if set(c["parameter_ids"]) & inputs_of]}

    @app.get("/v1/analyses/{analysis_id}/overlays/{overlay_id}")
    def get_overlay(analysis_id: str, overlay_id: str, who=Depends(actor)):
        need(who, "analysis.read")
        load_analysis(analysis_id)
        check_path(image_id=overlay_id)
        key = f"{analysis_id}__{overlay_id}"
        if not store.exists("overlays", key):
            raise ApiError(404, "overlay not found")
        audit.record(who, "overlay.read", key)
        return Response(store.get("overlays", key), media_type="image/svg+xml", headers={"Cache-Control": "no-store"})

    # --- review ------------------------------------------------------------------------------------------
    def _validate_override(o: dict[str, Any], doc: dict[str, Any]) -> None:
        kind, ref = o["target"]["kind"], o["target"]["ref"]
        value = o.get("new_value")
        if kind == "parameter":
            p = next((x for x in doc["parameters"] if x["parameter_id"] == ref), None)
            if p is None or o["field"] != "value":
                raise ApiError(422, f"bad parameter override {ref}")
            unit = o.get("unit")
            if p["unit"] == "category":
                if unit not in (None, "category"):
                    raise ApiError(422, f"{ref}: a category has no unit {unit}", "OVERRIDE_UNIT_MISMATCH")
                if value not in cfg.param(p["key"]).get("categories", []):
                    raise ApiError(422, f"{ref}: value must be one of the catalog categories")
                return
            # a typed number states its unit, and it must be the unit the parameter is reported in: a clinical
            # measurement in mm typed into a parameter in units of the width of 11 is refused (audit P0-01, P3-11)
            if unit is None:
                raise ApiError(422, f"{ref}: give the unit of the typed value ({p['unit']})", "OVERRIDE_UNIT_REQUIRED")
            if unit != p["unit"]:
                raise ApiError(422, f"{ref}: the parameter is reported in {p['unit']}, not in {unit}", "OVERRIDE_UNIT_MISMATCH")
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not np.isfinite(value):
                raise ApiError(422, f"{ref}: value must be a number in {p['unit']}")
            bounds = cfg.typed_range(p["key"], unit)
            if bounds is None or not bounds[0] <= value <= bounds[1]:
                raise ApiError(422, f"{ref}: {value} {unit} is outside the range a typed value may take",
                               "OVERRIDE_OUT_OF_RANGE", None if bounds is None else f"{bounds[0]}..{bounds[1]} {unit}")
            return
        if kind in ("segment", "calibration"):
            raise ApiError(422, f"override kind {kind} is not supported in this stage")
        iid = o["target"].get("image_id") or (ref if kind != "landmark" else None)
        img = next((i for i in doc["images"] if i["image_id"] == iid), None)
        if img is None:
            raise ApiError(422, f"{kind} override: image {iid} is not part of this analysis")
        if kind == "landmark":
            w, h = img["normalization"]["width"], img["normalization"]["height"]
            ok = (re.match(LANDMARK_PATTERN, ref) and isinstance(value, list) and len(value) == 2
                  and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in value)
                  and 0 <= value[0] < w and 0 <= value[1] < h)
            if not ok:
                raise ApiError(422, f"landmark override {ref}: new_value must be [x, y] inside the image")
        elif kind == "image_view":
            view = value if isinstance(value, str) else (value or {}).get("view_type") if isinstance(value, dict) else None
            side = value.get("side", "none") if isinstance(value, dict) else "none"
            arch = value.get("arch", "none") if isinstance(value, dict) else "none"
            if view not in cfg.views["views"] or view == "unknown" or side not in ("right", "left", "none") \
                    or arch not in ("upper", "lower", "both", "none"):
                raise ApiError(422, "image_view override: unknown view, side or arch")
        elif kind == "image_parity" and value not in ("direct", "mirrored"):
            raise ApiError(422, "image_parity override: direct or mirrored")
        elif kind == "image_exclusion" and not isinstance(value, bool):
            raise ApiError(422, "image_exclusion override: true or false")

    # what a typed value resolves: the photo could not give the number. Calibration, parity, head pose and the
    # norm stay - typing a number does not make millimetres, a side or a verified norm (audit P1-14, P5).
    RESOLVED_BY_DOCTOR = {"LOW_CONFIDENCE", "LANDMARK_OCCLUDED", "QC_UNUSABLE"}

    def _apply_parameter_override(doc: dict[str, Any], ov: dict[str, Any], lang: str) -> None:
        p = next((x for x in doc["parameters"] if x["parameter_id"] == ov["target"]["ref"]), None)
        if p is None:  # the parameter no longer exists after a re-analysis; the override stays in the history
            return
        if ov.get("unit") is not None and ov["unit"] != p["unit"]:
            # the parameter is now reported in another unit (e.g. mm after a calibration): the typed number is not
            # carried over into it (audit P3-11); the doctor is asked to type it again
            reasons = doc["needs_review"]["reasons"]
            if not any(r["code"] == "OVERRIDE_UNIT_CHANGED" and r["parameter_id"] == p["parameter_id"] for r in reasons):
                reasons.append({"code": "OVERRIDE_UNIT_CHANGED", "image_id": None, "parameter_id": p["parameter_id"],
                                "text": cfg.text("review.override_unit_changed", lang, name=cfg.text(f"param.{p['key']}", lang),
                                                 unit=ov["unit"], new_unit=p["unit"])})
            doc["needs_review"]["required"] = True
            return
        # the doctor's number, marked as typed: no confidence of its own and no interval (never confidence 1.0)
        p.update(value=ov["new_value"], status="determined", undetermined_reason=None, confidence=None,
                 value_ci95=None, value_px=None, overridden_by=ov["override_id"], value_source="doctor_typed")
        nr = p.get("norm_range")
        if nr and nr.get("verified") and nr["unit"] == p["unit"]:
            entry = {**nr, "categories": nr.get("categories", [])}
            p["flag"] = flag_for(p["value"], p["unit"], entry)
        else:
            p["flag"] = "not_evaluated"
        for pi in doc["planner_inputs"]:
            if pi["parameter_id"] == p["parameter_id"]:
                pi.update(value=p["value"], confidence=None, value_ci95=None, value_source="doctor_typed")
                pi["blocking_reasons"] = [r for r in pi["blocking_reasons"] if r not in RESOLVED_BY_DOCTOR]
                pi["usable"] = not pi["blocking_reasons"]

    def _apply_review_status(doc: dict[str, Any], status: str) -> None:
        """A rejected result gives block 3 nothing usable (audit P2-13); a later review lifts only that reason."""
        for pi in doc["planner_inputs"]:
            reasons = [r for r in pi["blocking_reasons"] if r != "REVIEW_REJECTED"]
            if status == "rejected":
                reasons.append("REVIEW_REJECTED")
            pi["blocking_reasons"] = reasons
            pi["usable"] = not reasons and pi["value"] is not None

    @app.post("/v1/analyses/{analysis_id}/review")
    def submit_review(analysis_id: str, body: dict[str, Any], if_match: str = Header(alias="If-Match"), who=Depends(actor)):
        need(who, "review")
        check_body("ReviewSubmission", body)
        a = load_analysis(analysis_id)
        doc = a.get("result")
        if not doc:
            raise ApiError(409, "analysis has no result yet")
        if if_match.strip('"') != str(doc["revision"]):
            raise ApiError(412, "the result changed since it was reviewed", "REVISION_CONFLICT")
        status, overrides = body["status"], body.get("overrides") or []
        if status == "approved_with_changes" and not overrides:
            raise ApiError(422, "approved_with_changes needs at least one override")
        for o in overrides:  # everything is checked before anything changes
            _validate_override(o, doc)
        actor_doc = {"user_id": who["user_id"], "role": "doctor"}
        rev = int(doc["revision"]) + 1
        flipped = {i["image_id"]: bool(i["flip_applied"]) for i in doc["images"]}
        metas: dict[str, dict[str, Any]] = {}
        applied = []
        for n, o in enumerate(overrides, 1):
            kind, ref = o["target"]["kind"], o["target"]["ref"]
            value, old = o.get("new_value"), None
            if kind == "parameter":
                old = next(x for x in doc["parameters"] if x["parameter_id"] == ref)["value"]
            else:
                iid = o["target"].get("image_id") or ref
                m = metas.setdefault(iid, copy.deepcopy(image_meta(iid)))
                if kind == "landmark":
                    old = m["landmark_overrides"].get(ref)
                    # stored with the frame it was made in, so a later parity correction moves it correctly
                    m["landmark_overrides"][ref] = [float(value[0]), float(value[1]), flipped.get(iid, False)]
                elif kind == "image_view":
                    old = m.get("view")
                    m["view"] = ({"view_type": value, "side": "none", "arch": "none"} if isinstance(value, str)
                                 else {"view_type": value["view_type"], "side": value.get("side", "none"),
                                       "arch": value.get("arch", "none")})
                    m["view"]["source"] = "doctor"   # confirmed in the review
                elif kind == "image_parity":
                    old, m["parity"] = m.get("parity"), value
                else:
                    old, m["excluded"] = m.get("excluded", False), bool(value)
            record = {"override_id": f"ovr_{rev}_{n}",
                      "target": {"kind": kind, "image_id": o["target"].get("image_id"), "ref": ref},
                      "field": o["field"], "old_value": old, "new_value": value, "reason": o.get("reason"),
                      "who": actor_doc, "when": _now()}
            if kind == "parameter":   # the unit the number was typed in (audit P3-11)
                record["unit"] = next(x for x in doc["parameters"] if x["parameter_id"] == ref)["unit"]
            applied.append(record)
        history = list(doc["doctor_review"]["overrides"])
        new_doc, svgs = copy.deepcopy(doc), None
        if metas:  # dependent parameters are recomputed (contract: submitReview)
            try:
                new_doc, svgs = _analyze(a, metas)
            except AnalysisFailed as exc:
                raise ApiError(422, "the corrected case does not give a valid result", detail=str(exc))
        for ov in history + applied:  # every parameter override of the record, in order
            if ov["target"]["kind"] == "parameter":
                _apply_parameter_override(new_doc, ov, a.get("language", "uk"))
        _apply_review_status(new_doc, status)
        rebuild_parameter_texts(new_doc, cfg)   # the approved text says the numbers block 3 gets (audit P0-01)
        new_doc["revision"] = rev
        new_doc["doctor_review"] = {"status": status, "overrides": history + applied, "who": actor_doc, "when": _now(),
                                    "comment": body.get("comment")}
        problems = validate_result(new_doc, cfg)
        if problems:
            raise ApiError(422, "the review does not give a valid result", detail="; ".join(problems[:5]))
        for iid, m in metas.items():  # commit only now
            store.put_json("image_meta", iid, m, {"case_id": m["case_id"]})
        if svgs is not None:
            _store_overlays(analysis_id, svgs)
        a["result"], a["revision"] = new_doc, rev
        store.put_json("analyses", analysis_id, a)
        audit.record(who, "analysis.review", analysis_id, status=status, overrides=len(applied))
        return envelope_of(a)

    # --- catalog and health -------------------------------------------------------------------------------
    @app.get("/v1/catalog/parameters")
    def parameter_catalog(who=Depends(actor)):
        need(who, "catalog.read")
        items = []
        for key, spec in cfg.parameters.items():
            units = [spec["unit_uncalibrated"]] + ([spec["unit_calibrated"]] if spec["unit_calibrated"] != spec["unit_uncalibrated"] else [])
            tol = spec.get("tolerance") or {}
            items.append({"key": key, "label_uk": cfg.text(f"param.{key}", "uk"), "label_en": cfg.text(f"param.{key}", "en"),
                          "unit": spec["unit_uncalibrated"], "allowed_units": units, "reliability_class": spec["reliability_class"],
                          "stage": spec.get("stage", "mvp"), "tolerance": tol.get(spec["unit_uncalibrated"]),
                          "sign_definition": spec.get("sign"), "side_dependent": bool(spec.get("side_dependent")),
                          "calibration_required": key == "smile.incisor_display_ratio", "views": spec.get("views", [])})
        return {"version": str(cfg.sha256[:12]), "items": items}

    @app.get("/v1/catalog/norm-profiles")
    def norm_profiles(who=Depends(actor)):
        need(who, "catalog.read")
        from ..norms.lookup import _resolved, norm_range

        items = []
        for pid in cfg.norm_profiles:
            prof = _resolved(cfg, pid)
            items.append({"norm_profile_id": pid, "population": prof.get("population", ""), "sex": prof.get("sex", "any"),
                          "age_range": list(prof.get("age_years", [0, 120])),
                          "entries": [{"key": k, "norm": norm_range(e, pid)} for k, e in prof["entries"].items()]})
        return {"items": items}

    @app.get("/healthz")
    def health():
        return {"status": "ok", "version": __version__}

    @app.get("/readyz")
    def ready():
        try:
            store.root.exists() and cfg.sha256
        except Exception:  # pragma: no cover
            raise ApiError(503, "not ready")
        return {"status": "ready"}

    app.state.store, app.state.audit, app.state.config = store, audit, cfg
    return app
