// The viewer of a dental_os case (phase 3; brief 5.7, 5.8; decisions Д-46…Д-62). It shows what `dentalcase serve`
// gives and computes nothing a clinician reads as a measurement: the 3D scene draws exactly the surfaces the server's
// scene lists; every word comes from the platform's glossary; every value of the case is put on the page as text
// (textContent), never as markup. No network but the server it came from.
// Phase 4 (decision Д-99; brief 5.3, 8): a face scan the avatar places is drawn with the similarity the server gives;
// one whose link is approximate only when the clinician turns it on - semi-transparent, with «наближено — не для
// вимірів» on the screen and the section off while it is on, and nothing of the choice kept; any face scan can be
// looked at alone, in its own frame, where no side is marked.
import {
  AmbientLight, Box3, BufferAttribute, BufferGeometry, Color, DirectionalLight, DoubleSide, Group, HemisphereLight,
  Mesh, MeshStandardMaterial, OrbitControls, PerspectiveCamera, Plane, Raycaster, SRGBColorSpace, STLLoader, Scene,
  Vector2, Vector3, WebGLRenderer,
} from "./vendor/three-subset.min.js";

// Glossary ids built from a prefix and a value (the viewer's test holds every family to the glossary):
// layer_<scene layer>, structure_<dental-ct structure>, queue_<what>, tool_<reason>, viewer_tool_<kind>,
// answer_<answer>, decision_<kind>, decision_state_<state>, review_<display status>, validation_<state>,
// rejection_<code>, level_<level>, link_reason_<reason>, identity_<state>, side_<state>, link_side_<state>,
// mark_<mark>, check_<check>, check_state_<state>, tooth_state_<state>, topic_<topic>, withholds_<what>,
// scene_<code>, error_<code>, view_<role>, view_problem_<problem>, quality_<how the module checked its input>,
// face_state_<state>, face_scale_<state>, face_pair_<kind>, lens_nv_<what a lens does not assess in this version>.
const LAYER_STYLE = {
  teeth: { color: 0xf1ead8, opacity: 1.0, metalness: 0.0, roughness: 0.55 },
  bone: { color: 0xd8d2c4, opacity: 0.5, metalness: 0.0, roughness: 0.8 },
  sinuses: { color: 0x7fa7d6, opacity: 0.45, metalness: 0.0, roughness: 0.7 },
  airway: { color: 0x8fd3d0, opacity: 0.35, metalness: 0.0, roughness: 0.7 },
  restorations: { color: 0xc9b26b, opacity: 1.0, metalness: 0.4, roughness: 0.4 },
};
// A face scan is no layer of the scene: its link is approximate at best in this version (the platform's decision
// Д-112), so it is drawn only on request (APPROXIMATE_OPACITY) or alone, in its own frame.
const FACE_STYLE = { color: 0xd9c7b8, metalness: 0.0, roughness: 0.9 };
const APPROXIMATE_OPACITY = 0.4;          // an approximate layer is always semi-transparent (brief 5.3): no control
const ANSWERS = {
  pair_identity: ["same_patient", "another_patient", "mirrored_file", "anatomy_changed"],
  pair_cause: ["another_patient", "mirrored_file", "anatomy_changed"],
  pair_side: ["side_agrees", "side_disagrees"],
  result_use: ["not_used"],
  face_pair_identity: ["same_patient", "another_patient", "mirrored_file", "anatomy_changed"],
  face_pair_cause: ["another_patient", "mirrored_file", "anatomy_changed"],
  face_pair_side: ["side_agrees", "side_disagrees"],
};
// a refusal that means the case changed since the page showed it: the page shows the case again, once per refusal
// (a file changed on disk, `view_changed`, is not one: showing the case again would refuse the same way)
const RELOAD_ON = ["case_changed", "case_not_rebuilt"];
const CONFIRMING = ["same_patient", "side_agrees"];
const STOPS = ["another_patient", "mirrored_file", "anatomy_changed", "side_disagrees"];   // review.STOPS (Д-69)
const NOTE_MAX = 200;

const state = {
  token: null, lang: "uk", terms: {}, session: null, doc: null, queue: null, scene: null, day: "", tab: "queue",
  open: {}, reloading: false, reloads: 0, sceneAsked: 0, alone: "", lenses: null, lens: "", lensError: "",
};
const $ = (id) => document.getElementById(id);

function t(id) {
  const term = state.terms[id];
  return term ? term[state.lang] : id;
}

function el(tag, attrs = {}, ...children) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") e.className = v;
    else if (k === "text") e.textContent = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v === true ? "" : String(v));
  }
  for (const c of children.flat()) if (c !== null && c !== undefined && c !== false) e.append(c);
  return e;
}
const code = (text) => el("code", { text: String(text) });
const tag = (text, kind) => el("span", { class: "tag" + (kind ? " " + kind : ""), text });

// ------------------------------------------------------------------------------------------------ the server
async function api(path, options = {}) {
  const headers = { ...(state.token ? { Authorization: `Bearer ${state.token}` } : {}), ...(options.headers || {}) };
  const r = await fetch(path, { ...options, headers, credentials: "omit", cache: "no-store" });
  const ctype = r.headers.get("Content-Type") || "";
  const body = ctype.startsWith("application/json") ? await r.json() : await r.arrayBuffer();
  if (!r.ok) throw Object.assign(new Error((body && body.error) || `http_${r.status}`), { code: body && body.error });
  return body;
}
const post = (path, obj) => api(path, { method: "POST", headers: { "Content-Type": "application/json" },
  body: JSON.stringify(obj) });

function setStatus(text, stop) {
  const s = $("status");
  s.textContent = text || "";
  s.className = "status" + (stop ? " message stop" : "");
}
const errorText = (e) => t("error_" + (e.code || "server_error"));

function notice(text, stop) {
  const n = $("notice");
  n.textContent = text;
  n.className = "message " + (stop ? "stop" : "ok");
}

// ------------------------------------------------------------------------------------------------ start
async function boot() {
  const m = /^#token=([A-Za-z0-9_-]{20,64})$/.exec(location.hash);
  if (m) {
    state.token = m[1];
    history.replaceState(null, "", location.pathname);     // the token leaves the address bar
  }
  $("lang").addEventListener("click", () => { state.lang = state.lang === "uk" ? "en" : "uk"; renderAll(); });
  $("reload").addEventListener("click", () => reload());
  $("day").addEventListener("change", async () => {
    state.day = $("day").value;
    try {
      await loadScene();
    } catch (e) {
      setStatus(errorText(e), true);
      if (RELOAD_ON.includes(e.code)) await reload(errorText(e));
    }
  });
  $("alone").addEventListener("change", () => showAlone($("alone").value));
  $("lens").addEventListener("change", () => chooseLens($("lens").value));
  $("report-close").addEventListener("click", () => { $("report-frame").src = "about:blank"; $("report-dialog").close(); });
  for (const b of document.querySelectorAll("#tabs button")) {
    b.addEventListener("click", () => { state.tab = b.dataset.tab; renderTabs(); });
  }
  try {
    state.terms = (await api("/api/glossary")).terms;     // no patient data: served without a token
  } catch (e) {
    setStatus(String(e.code || e.message), true);
    return;
  }
  renderAll();
  if (!state.token) {
    setStatus(t("viewer_no_token"), true);
    return;
  }
  try {
    await loadAll();
  } catch (e) {
    setStatus(errorText(e), true);
  }
}

async function loadAll() {
  setStatus(t("viewer_loading"));
  let ids;
  // the lenses' names only: a lens is computed - and shown to this person, its evidence - when it is chosen (Д-146)
  [state.session, state.doc, state.queue, ids] = await Promise.all([api("/api/session"), api("/api/case"),
    api("/api/queue"), api("/api/lenses?ids=1")]);
  state.lensIds = ids.lenses.map((x) => x.lens);
  state.lenses = null;
  state.lensError = "";
  if (state.lens && state.lensIds.includes(state.lens)) {
    // a lens that fails to come is said in its pane; the rest of the case is shown (the re-check of phase 5, RC5-16)
    try {
      await loadLens();
    } catch (e) {
      state.lensError = e.code || "server_error";
    }
  }
  renderAll();
  await loadScene();
}

// The lens on the case the page shows, and on no other: one computed on another version of the case (another person
// decided between the page's load and the choice of the lens) is never drawn against it - the page shows the case
// again, and the lens with it (the re-check of phase 5, RC5-02). Until it comes, no lens is held.
async function loadLens() {
  state.lenses = null;
  state.lensError = "";
  // the chosen lens alone: the server records it - and no other - as shown to this person (the review of lens 2, R5A-03);
  // the answer for a lens no longer chosen - a success or a failure, whoever asked: a choice or the case shown again -
  // is dropped: the chosen lens's own answer is awaited (RC5A-04)
  const want = state.lens;
  let got;
  try {
    got = await api(`/api/lenses?lens=${encodeURIComponent(want)}`);
  } catch (e) {
    if (state.lens !== want) return;
    throw e;
  }
  if (state.lens !== want) return;
  if (!state.doc || got.case_version !== state.doc.case_version) {
    throw Object.assign(new Error("case_changed"), { code: "case_changed" });
  }
  state.lenses = got;
}

// The case as the server holds it now (another person's decision made it again): the token stays in memory, so the
// page needs no new link.
async function reload(why) {
  if (state.reloading) return;            // a refusal while showing the case again never starts another round
  state.reloading = true;
  try {
    await loadAll();
    if (why) notice(`${why} · ${t("viewer_case_reloaded")}`, true);   // why the page was shown again
    document.body.dataset.reloads = String(++state.reloads);           // the browser test reads it
  } catch (e) {
    setStatus(errorText(e), true);
  } finally {
    state.reloading = false;
  }
}

// The scene of the latest choice only: an answer that comes after a newer one was asked for is dropped (a slow answer
// for another day never replaces the day chosen: the re-check of 01.12).
async function loadScene() {
  const asked = ++state.sceneAsked;
  const day = state.day;
  setStatus(t("viewer_loading"));
  const sc = await api("/api/scene" + (day !== "" ? `?day=${encodeURIComponent(day)}` : ""));
  if (asked !== state.sceneAsked) return;
  state.scene = sc;
  document.body.dataset.sceneDay = day;          // the browser test reads which choice the scene is of
  renderCaveats();
  if (await drawScene()) setStatus("");      // the left panel with it; a scene not drawn keeps its reason
}

// ------------------------------------------------------------------------------------------------ rendering
function renderAll() {
  document.documentElement.lang = state.lang;
  document.title = t("viewer_title");
  $("title").textContent = t("viewer_title");
  $("lang").textContent = state.lang === "uk" ? "EN" : "UK";
  $("banner").textContent = t("viewer_banner") + (state.doc && state.doc.synthetic ? " · " + t("synthetic_data") : "");
  if (state.doc) {
    $("case-line").textContent = `${state.doc.case_id} · ${t("viewer_case_version")} ${state.doc.case_version}`;
  }
  if (state.session) {
    $("who").textContent = `${state.session.actor.role}:${state.session.actor.id}`;
  }
  $("reload").textContent = t("viewer_reload");
  for (const [id, term] of [["h-date", "viewer_date"], ["h-lens", "viewer_lens"], ["h-layers", "viewer_layers_3d"],
    ["h-approx", "viewer_approximate_layers"], ["h-alone", "viewer_alone"],
    ["h-section", "viewer_section"], ["h-marks", "viewer_marks"], ["h-not-drawn", "viewer_not_drawn"],
    ["h-caveats", "viewer_caveats"], ["tab-results", "viewer_results"], ["tab-decisions", "viewer_decisions"],
    ["report-close", "viewer_close"]]) {
    $(id).textContent = t(term);
  }
  $("tab-queue").textContent = state.queue ? `${t("viewer_queue")} (${state.queue.count})` : t("viewer_queue");
  renderDays();
  // the lenses (Д-142): a view of the case as stored, computed by the server; none chosen - none shown
  const lens = $("lens");
  const lensIds = state.lensIds || [];
  lens.replaceChildren(el("option", { value: "", text: t("viewer_lens_none") }),
    ...lensIds.map((id) => el("option", { value: id, text: t("lens_" + id) })));
  lens.disabled = !lensIds.length;
  if (!lensIds.includes(state.lens)) state.lens = "";
  lens.value = state.lens;
  $("tab-lens").hidden = !state.lens;
  $("tab-lens").textContent = state.lens ? t("lens_" + state.lens) : "";
  const axis = $("section-axis");
  const current = axis.value || "off";
  axis.replaceChildren(...["off", "lr", "ap", "si"].map((a) => el("option", { value: a,
    text: t(a === "off" ? "viewer_section_off" : "viewer_axis_" + a) })));
  axis.value = current;
  if (state.scene) { renderLeft(); renderCaveats(); renderSchema(); applySection(); applyCaption(); }
  renderTabs();
}

function renderDays() {
  const sel = $("day");
  const days = new Set();
  for (const s of (state.doc ? state.doc.studies : [])) if (s.days_from_anchor !== null) days.add(s.days_from_anchor);
  const opts = [el("option", { value: "", text: t("viewer_no_date") })];
  for (const d of [...days].sort((a, b) => a - b)) opts.push(el("option", { value: String(d), text: `${t("page_layers_day")} ${d}` }));
  sel.replaceChildren(...opts);
  sel.value = state.day;
}

// A face scan's words: its study, its state and its scale (brief 8: «масштаб не перевірено» unless a reference
// confirms millimetres).
function faceWords(p) {
  return [el("span", { text: `${t("layer_face")} · ${p.study_key}` }), " ", tag(t("face_state_" + p.face_scan_state)),
    tag(t("face_scale_" + p.scale), p.scale === "verified" ? "ok" : "warn")];
}

function renderLeft() {
  const sc = state.scene;
  const layers = $("layers");
  layers.replaceChildren();
  renderApproximate();
  renderAlone();
  if (state.alone) {
    layers.append(el("div", { class: "muted", text: t("viewer_alone_caption") }));
  } else if (sc.state === "patient_frame" && !view.failed) {
    if (!sc.numbers_shown) layers.append(el("div", { class: "tag warn", text: t("numbers_withheld") }));
    if (sc.days_from_anchor === null) layers.append(el("div", { class: "muted", text: t("page_undated") }));
    else if (sc.age_days !== null) layers.append(el("div", { class: "muted", text: `${t("page_layer_age")}: ${sc.age_days}` }));
    for (const layer of sc.layers) {
      const st = layerState(layer.layer);          // the controls show the layer as it is drawn
      const box = el("input", { type: "checkbox", checked: st.visible, "aria-label": t("layer_" + layer.layer) });
      const range = el("input", { type: "range", min: 0, max: 100, value: Math.round(st.opacity * 100),
        "aria-label": t("viewer_opacity") });
      box.addEventListener("change", () => setLayer(layer.layer, box.checked, range.value / 100));
      range.addEventListener("input", () => setLayer(layer.layer, box.checked, range.value / 100));
      layers.append(el("div", { class: "layer" }, box,
        el("span", { text: `${t("layer_" + layer.layer)} (${layer.surfaces.length})` }), range));
    }
  } else {
    layers.append(el("div", { class: "muted", text: t("viewer_schema") }));
  }
  $("marks").replaceChildren(...sc.marks.map((m) => el("li", {}, t("mark_" + m.mark), " ",
    el("span", { class: "codes" }, m.codes.map((c) => code(c + " "))))));
  const nd = $("not-drawn");
  nd.replaceChildren(...sc.not_drawn.map((n) => el("li", {},
    el("strong", { text: n.study_key }), " ", tag(t(n.modality)),
    n.codes.map((c) => tag(/^[a-z_]+$/.test(c) ? t("scene_" + c) : c, "warn")),
    n.links.map((x) => el("div", {}, tag(t("level_" + x.level), x.level === "semantic" ? "" : "warn"),
      x.reasons.map((r) => tag(t("link_reason_" + r))))))));
  if (!sc.not_drawn.length) nd.append(el("li", { class: "muted", text: t("page_none") }));
}

// The approximate layers (brief 5.3): each is off until the clinician turns it on, and off again with every new
// drawing; nothing of the choice is kept.
function renderApproximate() {
  const box = $("approx");
  const sc = state.scene;
  const offered = !state.alone && !view.failed && sc.state === "patient_frame" ? sc.placed : [];
  box.replaceChildren();
  if (!offered.length) { box.append(el("div", { class: "muted", text: t("page_none") })); return; }
  for (const p of offered) {
    const check = el("input", { type: "checkbox", checked: Boolean(view.approx[p.study_key]),
      "aria-label": `${t("layer_face")} ${p.study_key}`, "data-approx": p.study_key });
    check.addEventListener("change", () => toggleApproximate(p, check.checked));
    box.append(el("div", {}, check, " ", faceWords(p), tag(t("level_" + p.level), "warn"),
      tag(t("approximate_not_for_measurement"), "warn")));
  }
}

function renderAlone() {
  const sel = $("alone");
  const opts = [el("option", { value: "", text: t("viewer_alone_off") })];
  for (const a of state.scene.alone) {
    opts.push(el("option", { value: a.study_key, text: `${a.study_key} · ${t("face_state_" + a.face_scan_state)}` }));
  }
  sel.replaceChildren(...opts);
  if (state.alone && !state.scene.alone.some((a) => a.study_key === state.alone)) state.alone = "";
  sel.value = state.alone;
  sel.disabled = state.scene.alone.length === 0;
}

function resultTags(r) {
  const v = (state.doc.validation || []).find((x) => x.module === r.module && x.module_version === (r.module_version || "unknown"));
  const out = [];
  if (!r.accepted) out.push(tag(t("rejection_" + r.rejection.code), "stop"));
  else {
    out.push(tag(t("review_" + r.review), r.review === "confirmed" ? "ok" : "warn"));
    if (v) out.push(tag(t("validation_" + v.state), v.state === "not_validated" ? "warn" : "ok"));
    if (v && v.state === "not_validated") out.push(tag(t("not_validated_notice"), "warn"));
    // the module's mode as its file says it (brief 5.5): research, clinical (which allows nothing by itself), or none
    out.push(r.mode === "research" ? tag(t("research_mode"), "warn")
      : r.mode === "clinical" ? tag(t("mode_clinical_in_file"), "warn") : tag(t("mode_not_given")));
    if (r.whole_result_blocked) out.push(tag(t("module_blocked"), "stop"));
    // how the module checked its input's quality (brief 4.2, Д-64): never «в нормі»
    if (r.quality_check && r.quality_check !== "not_applicable") {
      out.push(tag(t("quality_" + r.quality_check), r.quality_check === "own_rules" ? "" : "warn"));
    }
    // a face scan's state as its result says it, and its scale as the platform holds it (brief 8)
    if (r.kind === "face_scan" && r.observations) {
      out.push(tag(t("face_state_" + r.observations.face_state)));
      const frame = state.doc.frames.find((f) => f.frame_id === `face:${r.study_key}`);
      if (frame && frame.scale) out.push(tag(t("face_scale_" + frame.scale), frame.scale === "verified" ? "ok" : "warn"));
    }
  }
  return out;
}

// The module's words in the page's language where it wrote them in it, else in the language it wrote them in. A notice
// already on the screen for the same study (a fusion's report holds its analysis's sections) is not repeated.
function notices(r, shown) {
  const out = [];
  for (const n of r.module_notices || []) {
    const lines = n[state.lang] && n[state.lang].length ? n[state.lang] : (n.uk.length ? n.uk : n.en);
    const key = JSON.stringify([r.study_key, n.source, lines]);
    if (shown && shown.has(key)) continue;
    if (shown) shown.add(key);
    out.push(el("div", { class: "notice" }, el("span", { class: "muted" }, code(n.source), " "),
      lines.map((l) => el("div", { text: l }))));
  }
  return out;
}

// The glossary's word for a dental-ct structure; a tooth or a pulp outside the scene without its number (a file not
// taken may hold a number dental-ct withholds or one not shown: Д-61, Д-75).
function structureWord(structure) {
  const m = /^(tooth|pulp)_\d+$/.exec(structure);
  return m ? t(`structure_${m[1]}_no_number`) : t("structure_" + structure);
}

// A file for display the platform did not take is named with its problem (Д-58): no file disappears silently.
function viewsNotTaken(resultId) {
  return state.doc.views.filter((v) => v.result_id === resultId && !v.accepted)
    .map((v) => el("div", {}, tag(t("view_" + v.role), "stop"), v.structure ? tag(structureWord(v.structure)) : null,
      tag(t("view_problem_" + v.problem), "stop")));
}

function reportButtons(resultId) {
  return state.doc.views.filter((v) => v.result_id === resultId && v.role === "report" && v.accepted)
    .map((v) => el("button", { type: "button", text: t("viewer_open_report"), onclick: () => openReport(v) }));
}

// The modules' caveats stand on the screen with their data (brief 5.7): the drawn CBCT's in full, every other module
// result of the case with its statuses and its own words; a fusion or a planner file only by its statuses (its words
// are its analysis's).
function renderCaveats() {
  const box = $("caveats");
  box.replaceChildren();
  const sc = state.scene;
  const drawn = sc.result_id ? state.doc.module_results.find((x) => x.result_id === sc.result_id) : null;
  const shown = new Set();
  if (drawn) {
    box.append(el("h3", {}, `${drawn.module} ${drawn.module_version || ""} · ${drawn.study_key}`),
      el("div", {}, resultTags(drawn)), el("div", { class: "notice", text: t("automated_result_notice") }),
      el("div", {}, notices(drawn, shown)), el("div", {}, reportButtons(drawn.result_id)),
      el("div", {}, viewsNotTaken(drawn.result_id)),
      el("h3", { text: t("viewer_codes") }),
      el("div", { class: "codes" }, (drawn.module_blocks || []).map((c) => el("div", {}, code(c)))));
  } else {
    box.append(el("div", { class: "muted", text: t("viewer_no_3d_data") }));
  }
  for (const r of state.doc.module_results) {
    if (!r.accepted || (drawn && r.result_id === drawn.result_id)) continue;
    box.append(el("div", { class: "item", "data-result": r.result_id },
      el("header", {}, el("strong", { text: `${r.module} ${r.module_version || ""}` }), tag(r.study_key),
        r.kind ? tag(r.kind) : null),
      el("div", {}, resultTags(r)), el("div", {}, notices(r, shown)), el("div", {}, reportButtons(r.result_id)),
      el("div", {}, viewsNotTaken(r.result_id))));
  }
}

function renderTabs() {
  for (const b of document.querySelectorAll("#tabs button")) b.classList.toggle("on", b.dataset.tab === state.tab);
  for (const name of ["queue", "results", "decisions", "lens"]) $("pane-" + name).hidden = state.tab !== name;
  if (!state.doc) return;
  if (state.tab === "queue") renderQueue();
  if (state.tab === "results") renderResults();
  if (state.tab === "decisions") renderDecisions();
  if (state.tab === "lens") renderLens();
}

// ------------------------------------------------------------------------------------------------ the lenses
// A lens's three parts (brief 6; Д-142, Д-143): what is seen - each question's findings as the modules gave them,
// with their uncertainty and the modules' own verdicts as they stand; what is not assessed and why; the draft problem
// list, which holds only what an approved rule or the clinician gives - today «немає затверджених правил».
// A lens chosen (or none): computed and shown now - its evidence for an entry -, its layers, its tab (Д-146).
async function chooseLens(id, question) {
  state.lens = id;
  state.lensQuestion = question || "";
  state.tab = id ? "lens" : "queue";
  state.lensError = "";
  if (id) {
    try {
      await loadLens();
    } catch (e) {
      state.lensError = e.code || "server_error";
      setStatus(errorText(e), true);
      // a lens of another version of the case: the case shown again, the lens asked for with it (`loadAll`) - and
      // then its layers chosen, as for any lens chosen
      if (RELOAD_ON.includes(e.code)) await reload(errorText(e));
    }
  }
  applyLensLayers();
  renderAll();
}

// A finding as its module gave it: what it is of, its quantity and value, its uncertainties each with its kind (a 95 %
// interval or range, a spread of samples - never a probability), the module's own status of it, its verdicts as they
// stand with their numbers and words, and its own evidence.
function findingText(f) {
  const e = f.entity;
  // a tooth, or a pair of neighbouring teeth, by its module's numbers (lens 2: dental-ct's interdental table)
  const who = e.kind === "tooth" ? `fdi=${e.fdi}` : e.kind === "tooth_pair" ? `fdi=${e.fdi}-${e.fdi2}` :
    e.kind === "joint" ? `side=${e.side}` : e.jaw ? `jaw=${e.jaw}` : e.name || e.kind;
  const value = f.value === null ? "—" : typeof f.value === "number" ? `${f.value}${f.unit ? " " + f.unit : ""}` :
    String(f.value);
  return el("li", { "data-finding": f.finding_id }, code(who),
    // a joint whose side its module has not confirmed says so with every value of it (brief 5.4)
    e.kind === "joint" && !e.side_confirmed ? [" ", tag(t("side_not_confirmed"), "warn")] : null,
    " ", code(f.quantity), " ", el("strong", { text: value }),
    f.uncertainty.flatMap((u) => [" ", u.kind === "sample_spread"
      ? tag(`${t("lens_uncertainty_sample_spread")} ${u.value}`)
      : tag(`${t("lens_uncertainty_" + u.kind)} [${u.low}; ${u.high}]`)]),
    f.source_status.flatMap((c) => [" ", code(c)]),
    f.verdicts.flatMap((v) => [" · ", tag(`${v.name}: ${v.state}`, v.state === "disabled" ? "warn" : ""),
      // (spread: an array inside the one flatMap returns would be written as text)
      ...(v.codes.includes("threshold_confirmed=false") ? [" ", tag(t("lens_threshold_not_confirmed"), "warn")] : []),
      ...v.codes.flatMap((c) => [" ", code(c)]),
      ...Object.entries(v.values).flatMap(([k, x]) => [" ", code(`${k}=${x}`)]),
      ...v.text.flatMap((line) => [" ", el("span", { class: "notice-line", text: line })])]),
    f.evidence.length ? [" · ", t("lens_evidence"), ...f.evidence.flatMap((c) => [" ", code(c)])] : null,
    // a click opens its evidence: its result's report - the module's images, overlays and slices as it made them
    // (brief 5.7: «клік по знахідці відкриває її докази»)
    ...state.doc.views.filter((x) => x.result_id === f.result_id && x.role === "report" && x.accepted)
      .flatMap((x) => [" ", el("button", { type: "button", class: "lens-evidence", text: t("lens_open_evidence"),
        onclick: () => openReport(x) })]));
}

// A study's place in time as the lens gives it (brief 4.4, H04): its day, «дата невідома», or withheld by a contradiction.
function lensDay(v, studyKey) {
  const s = v.studies[studyKey];
  if (s.date === "dated") return tag(`${t("page_layers_day")} ${s.days_from_anchor}`);
  return tag(t(s.date === "withheld" ? "lens_date_withheld" : "page_undated"), "warn");
}

// A study's links to the avatar as the lens gives them (brief 5.5: the link level of every finding): each with its level
// and its reasons, as the scene's own lists word them (a scan's per jaw).
function lensLinks(v, studyKey) {
  return (v.studies[studyKey].links || []).flatMap((x) => [" ", code(x.link_id), " ",
    tag(`${t("link_level")}: ${t("level_" + x.level)}`), ...x.reasons.flatMap((r) => [" ", tag(t("link_reason_" + r), "warn")])]);
}

function notValidated(r) {
  const val = (state.doc.validation || []).find((x) => x.module === r.module && x.module_version === (r.module_version || "unknown"));
  return !val || val.state === "not_validated";
}

// The findings of a question under their result: which module, which study, which day - each group with the mark
// «не валідовано — не для клінічних рішень» while its module is not validated (brief 5.5).
function byResult(v, ids, byId, placements) {
  const groups = new Map();
  for (const i of ids) {
    const f = byId[i];
    if (!groups.has(f.result_id)) groups.set(f.result_id, []);
    groups.get(f.result_id).push(f);
  }
  const out = [];
  for (const [rid, fs] of groups) {
    const r = state.doc.module_results.find((x) => x.result_id === rid);
    // values in a scan's frame rest on the scan links of their jaws, each with its level and reasons - never on their
    // CBCT study's own link (the review of lens 2, R5A-10; its re-check, RC5A-05)
    const here = (placements || []).filter((x) => x.result_id === rid);
    out.push(el("div", { class: "muted" }, code(rid), " ", code(r.study_key), " ", lensDay(v, r.study_key),
      ...resultLinks(v, rid, r.study_key),
      notValidated(r) ? [" ", tag(t("not_validated_notice"), "warn")] : null),
      el("ul", { class: "list" }, fs.map(findingText)));
    // each tooth so shown that its registration marks: its marks, its move between the studies and its level (4.4)
    const marked = here.filter((x) => x.marks.length);
    if (marked.length) {
      out.push(el("ul", { class: "list lens-placements" }, marked.map((x) => el("li", { "data-placement": `${x.registration_id}:${x.fdi}` },
        t("lens_tooth_marks"), " ", code(`fdi=${x.fdi}`), " ", code(x.registration_id),
        ...x.marks.flatMap((m) => [" ", tag(t("tooth_mark_" + m), "warn")]),
        x.moved_mm === null ? null : [" ", tag(`${t("page_moved_mm")}: ${x.moved_mm}`)],
        " ", tag(`${t("link_level")}: ${t("level_" + x.level)}`)))));
    }
  }
  return out;
}

// The links a result's values rest on: a file in a scan's frame, the scan link of each of its jaws (the registration
// that holds it, its level and reasons; none where no registration holds the jaw); any other result, its study's own.
function resultLinks(v, rid, studyKey) {
  const rows = (v.scan_frames || {})[rid];
  if (!rows) return lensLinks(v, studyKey);
  return [" ", t("lens_links"), ...rows.flatMap((x) => [" ", code(`jaw=${x.jaw}`), " ", x.link_id ? code(x.link_id) : "—",
    " ", tag(`${t("link_level")}: ${t("level_" + x.level)}`, x.level === "semantic" ? "warn" : ""),
    ...x.reasons.flatMap((c) => [" ", tag(t("link_reason_" + c), "warn")]),
    // what stops the registration the file rests on, as the gate weighs it (RC5B-02)
    ...x.stops.flatMap((c) => [" ", tag(t("lens_stop_" + c), "warn")])])];
}

// The inventory of teeth (O-16): each result's own teeth in its module's numbering, with what its module says of each
// and the registrations that placed it with their identity and side - no row joins two modules by a number (5.2).
function inventoryRows(inv) {
  const rows = inv.teeth.map((row) => el("li", { "data-tooth": `${row.result_id}:${row.fdi}` }, code(row.result_id), " ",
    row.fdi === null ? null : [code(`fdi=${row.fdi}`), " "],
    tag(t("lens_inventory_" + row.state), row.state === "present" ? "" : "warn"),
    ...row.codes.flatMap((c) => [" ", code(c)]),
    ...row.placed.flatMap((x) => [" · ", t("lens_inventory_placed"), " ", code(x.registration_id), " ",
      // its identity and side as they stand, in words, as the pairs' list shows them (no colour of the lens's own)
      tag(t("identity_" + x.identity)), " ", tag(t("link_side_" + x.side)), " ", tag(`${t("link_level")}: ${t("level_" + x.level)}`)])));
  const out = [el("ul", { class: "list" }, rows)];
  for (const n of inv.missing_not_assessed) {
    out.push(el("div", { class: "notice" }, t("lens_inventory_missing_not_assessed"), " ", code(n.result_id), " ",
      code(`jaw=${n.jaw}`), ...n.codes.flatMap((c) => [" ", code(c)])));
  }
  if (inv.contradictions.length) {
    out.push(el("div", { class: "notice" }, t("lens_inventory_contradictions"), ...inv.contradictions.flatMap((c) => [" ", code(c)])));
  }
  return out;
}

function renderLens() {
  const pane = $("pane-lens");
  // a lens that did not come says why in its own pane - never the lens shown before (RC5-16)
  if (state.lensError) {
    pane.replaceChildren(el("div", { id: "lens-error", class: "message stop", text: t("error_" + state.lensError) }));
    return;
  }
  const v = state.lenses && state.lenses.lenses.find((x) => x.lens === state.lens);
  if (!v) { pane.replaceChildren(); return; }
  if (v.state !== "shown") {
    pane.replaceChildren(el("div", { class: "message stop", text: t("lens_failed") }));
    return;
  }
  const byId = Object.fromEntries(state.doc.findings.map((f) => [f.finding_id, f]));
  // the results the lens takes findings from, each with its study's day and mandible state, its review, validation
  // and mode, the module's own words and its report - on the screen with its data (brief 5.5, 5.7)
  const used = [...new Set(v.questions.flatMap((q) => q.results))];
  const shownNotices = new Set();
  const results = used.map((rid) => {
    const r = state.doc.module_results.find((x) => x.result_id === rid);
    const st = v.studies[r.study_key];
    return el("div", { class: "item", "data-result": rid }, el("header", {}, el("strong", { text: `${rid} · ${r.module}` }),
      " ", tag(r.study_key), " ", lensDay(v, r.study_key), " ",
      tag(`${t("mandible_state")}: ${t("mandible_" + st.mandible_state)}`, st.mandible_state === "habitual_occlusion" ? "" : "warn"),
      ...resultLinks(v, rid, r.study_key)),
      el("div", {}, resultTags(r)), notices(r, shownNotices), reportButtons(rid));
  });
  const seen = [], missing = [];
  for (const q of v.questions) {
    const title = `${q.id} · ${t(q.term)} · ${t("lens_state_" + q.state)}`;
    if (q.findings.length || q.inventory) {
      const body = q.inventory ? inventoryRows(q.inventory) : [];
      // (the scan links its values in a scan's frame rest on, each with its level, in its group: lens 2, A-3, A-4)
      body.push(...byResult(v, q.findings, byId, q.placements));
      if (q.module_blocks.length) {
        body.push(el("div", { class: "muted lens-blocks" }, t("lens_reason_module_blocked"), " ", ...q.module_blocks.flatMap((c) => [code(c), " "])));
      }
      seen.push(el("details", { "data-question": q.id }, el("summary", { text: title }), ...body));
    }
    if (q.not_assessed.length) {
      // each reason with its codes; the values it concerns, each with its own reasons (H06) - a value it holds back
      // counted, never shown (no number, no tooth: the re-check of phase 5, RC5-01)
      missing.push(el("details", { open: true, "data-question": q.id }, el("summary", { text: `${q.id} · ${t(q.term)}` }),
        el("ul", { class: "list" }, q.not_assessed.map((r) => el("li", {}, t("lens_reason_" + r.reason), " ",
          // what this version does not do, in the glossary's words beside its code (brief 6: «Чого лінза не оцінює,
          // вона називає прямо»; R5E-13)
          ...(r.reason === "not_in_v1" ? r.codes.flatMap((c) => [el("span", { class: "lens-nv", text: t("lens_nv_" + c) }),
            " "]) : []),
          ...r.codes.flatMap((c) => [code(c), " "]), r.study_key ? code(r.study_key) : null,
          r.held ? [" ", el("span", { class: "tag warn lens-held", text: `${t("lens_values_held")}: ${r.held}` })] : null,
          // the findings without a value held back with them: counted apart, never as values (RC5B-01)
          r.held_not_given ? [" ", el("span", { class: "tag lens-held-not-given",
            text: `${t("lens_not_given_held")}: ${r.held_not_given}` })] : null,
          r.findings && r.findings.length ? el("details", { class: "lens-not-given" },
            // the values the module did not give - or, under the platform's own reason, those it gave and the
            // platform did not take (Д-173)
            el("summary", { text: `${t(r.reason === "value_not_taken" ? "lens_values_not_taken" : "lens_values_not_given")}: ${r.findings.length}` }),
            ...byResult(v, r.findings, byId)) : null)))));
    }
  }
  // the draft problem list: a module verdict its module enables with approved thresholds; «немає затверджених правил»
  // where there is none; the clinician's own entries, each with its state and the contradictions that withhold the
  // results it rests on (Д-143; brief 5.6); the form for an entry on a question that rests on results or holds one
  const items = v.problems.items;
  // each item with its question's own words beside its code - the brief's words beside the canal among them (lens 7,
  // R7-04)
  const termOf = Object.fromEntries(v.questions.map((x) => [x.id, x.term]));
  const problems = v.problems.rules === "none_approved"
    ? [el("div", { id: "lens-no-rules", class: "muted", text: t("lens_rules_none_approved") })] : [];
  const verdictItems = items.filter((x) => x.source === "module_verdict");
  if (v.problems.rules === "approved" && !verdictItems.length) {
    // approved rules, no item: none shown holds - or every one so enabled is held back with its value (RC5-09)
    problems.push(el("div", { id: "lens-no-verdict", class: "muted",
      text: t(v.problems.approved_shown ? "lens_rules_no_verdict_holds" : "lens_rules_verdicts_held") }));
  }
  if (verdictItems.length) {
    // each under its result: which module, which study, which day, «не валідовано» (brief 5.5; RC5-12)
    problems.push(el("ul", { id: "lens-verdicts", class: "list" }, verdictItems.map((x) => el("li", {}, code(x.question), " ",
      t(termOf[x.question]), " ", tag(t("lens_problem_module_verdict"), "warn"), ...byResult(v, [x.finding_id], byId)))));
  }
  const entries = items.filter((x) => x.source === "clinician");
  if (entries.length) {
    problems.push(el("ul", { id: "lens-entries", class: "list" }, entries.map((x) => el("li", {}, code(x.question), " ",
      t(termOf[x.question]), " ", x.note, " ", tag(t("decision_state_" + x.state), x.state === "stale" ? "warn" : ""),
      x.withheld.length ? [" ", tag(t("lens_reason_result_withheld"), "stop"), ...x.withheld.flatMap((c) => [" ", code(c)])] : null,
      x.blocked.length ? [" ", tag(t("lens_reason_module_blocked"), "stop"), ...x.blocked.flatMap((c) => [" ", code(c)])] : null))));
  }
  const open = v.questions.filter((x) => x.results.length || entries.some((e) => e.question === x.id));
  if (state.session && state.session.may_decide && open.length) {
    const pick = el("select", { id: "lens-entry-question" },
      open.map((x) => el("option", { value: x.id, text: `${x.id} · ${t(x.term)}` })));
    if (state.lensQuestion && open.some((x) => x.id === state.lensQuestion)) pick.value = state.lensQuestion;
    state.lensQuestion = "";
    const holder = el("div");
    const draw = () => {
      const has = entries.some((x) => x.question === pick.value);
      holder.replaceChildren(answerForm("lens_entry", { lens: v.lens, question: pick.value }, "lens_entry", [],
        has ? ["entry", "revoked"] : ["entry"]));
    };
    pick.addEventListener("change", draw);
    draw();
    problems.push(el("div", { class: "lens-entry" }, pick, holder));
  }
  pane.replaceChildren(
    el("h3", { text: t("lens_" + v.lens) }),
    el("div", {}, tag(t("not_validated_notice"), "warn")),
    el("h3", { text: t("lens_results") }), ...results,
    el("h3", { text: t("lens_seen") }), ...seen,
    el("h3", { text: t("lens_not_assessed") }), ...missing,
    el("h3", { text: t("lens_problems") }), ...problems);
}

// ------------------------------------------------------------------------------------------------ the queue
function renderQueue() {
  const pane = $("pane-queue");
  const q = state.queue;
  pane.replaceChildren(el("div", { class: "muted", text: `${t("viewer_requests")}: ${q.count}` }));
  for (const item of q.items) pane.append(renderItem(item));
  if (q.installation.length) {
    pane.append(el("h3", { text: t("viewer_installation") }));
    for (const item of q.installation) pane.append(renderItem(item));
  }
}

function renderItem(item) {
  const box = el("div", { class: "item", "data-item": item.item_id });
  box.append(el("header", {}, el("strong", { text: t("queue_" + item.what) }),
    tag(item.owner === "platform" ? t("viewer_platform") : item.owner === "installation" ? t("viewer_owner_installation")
      : item.owner), item.study_key ? tag(item.study_key) : null,
    item.detail ? tag(item.detail) : null));
  if (item.codes.length) box.append(el("div", { class: "codes" }, item.codes.map((c) => code(c + " "))));
  const kind = item.tool.kind;
  box.append(el("div", {}, `${t("viewer_tool")}: `, tag(t("viewer_tool_" + kind)),
    ["command", "api", "tools"].includes(kind) ? code(item.tool.text) : kind === "none" ? t("tool_" + item.tool.text)
      : null));
  if (item.what === "declaration_missing") box.append(el("div", { class: "muted", text: t("viewer_declare_elsewhere") }));
  if (item.decision && state.session.may_decide) {
    if (item.decision.kind === "result_use") {
      for (const s of item.decision.subjects) {
        const res = state.doc.module_results.find((r) => r.sha256 === s.result_sha256);
        box.append(el("div", {}, el("button", { type: "button", text: `${t("viewer_show_evidence")}: ${res ? res.result_id : ""}`,
          onclick: () => openEvidence(box, "result_use", s, "result_use") })));
      }
      if (item.decision.declaration) box.append(el("div", { class: "muted", text: t("viewer_correct_declaration") }));
    } else {
      box.append(el("button", { type: "button", text: t("viewer_show_evidence"),
        onclick: () => openEvidence(box, item.decision.kind, item.decision.subject, item.what, item.answers) }));
    }
  }
  return box;
}

// The evidence comes first, then the platform's own outcome, then the answers (brief 5.8). The evidence is what the
// modules gave: their results with their statuses and reports, dental-ct's own values of each fusion and its numbers
// of each tooth; the outcome is the platform's: each check with its state and what it found, each registration's
// level, identity and side, each tooth's state, the links, the contradictions, a decision in force.
async function openEvidence(box, kind, subject, what, answers) {
  box.querySelectorAll(".evidence").forEach((e) => e.remove());
  const holder = el("div", { class: "evidence", text: t("viewer_loading") });
  box.append(holder);
  let ev;
  try {
    ev = await api(`/api/evidence?kind=${encodeURIComponent(kind)}&subject=${encodeURIComponent(JSON.stringify(subject))}`);
  } catch (e) {
    holder.replaceChildren(el("div", { class: "message stop", text: errorText(e) }));
    if (RELOAD_ON.includes(e.code)) await reload(errorText(e));
    return;
  }
  holder.replaceChildren(el("h3", { text: t("viewer_evidence") }));
  for (const r of ev.results) {
    holder.append(el("div", {}, el("strong", { text: `${r.result_id} · ${r.module} · ${r.study_key}` }), " ",
      resultTags(r), reportButtons(r.result_id)));
  }
  // a face scan's pair: each surface can be looked at before deciding, alone, in its own frame
  for (const id of ev.surfaces || []) {
    const a = state.scene.alone.find((x) => x.view_id === id);
    if (a) {
      holder.append(el("div", {}, el("button", { type: "button", text: `${t("viewer_show_alone")}: ${a.study_key}`,
        onclick: () => showAlone(a.study_key) })));
    }
  }
  for (const g of ev.registrations) holder.append(registrationEvidence(g));
  holder.append(el("h3", { text: t("viewer_platform_outcome") }));
  for (const g of ev.registrations) holder.append(registrationOutcome(g));
  for (const x of ev.links) {
    holder.append(el("div", {}, code(x.link_id), " ", tag(t("level_" + x.level)),
      x.reasons.map((r) => tag(t("link_reason_" + r), "warn")),
      "identity" in x ? tag(t("identity_" + x.identity)) : null, tag(t("link_side_" + x.side)),
      "scale" in x ? tag(t("face_scale_" + x.scale), x.scale === "verified" ? "ok" : "warn") : null));
  }
  for (const c of ev.contradictions) {
    holder.append(el("div", {}, tag(t("topic_" + c.topic), "stop"), tag(t("withholds_" + c.withholds)),
      el("span", { class: "codes" }, c.codes.map((x) => code(x + " ")))));
  }
  if (ev.decision) holder.append(el("div", {}, `${t("viewer_decision_in_force")}: `, tag(t("answer_" + ev.decision.answer)),
    tag(t("decision_state_" + ev.decision.state))));
  holder.append(answerForm(kind, subject, what, ev, answers));
}

// What a registration rests on - dental-ct's own values of the fusion (as its codes: the crown fit, the handedness,
// the teeth it paired; a list of tooth numbers only where the numbers are not withheld) and its numbers of each tooth.
// The platform's own reading of them is its outcome, below.
const registrationId = (g) => g.registration_id || g.face_registration_id;

function registrationEvidence(g) {
  const out = el("div", {}, el("strong", { text: registrationId(g) }),
    g.kind ? [" ", tag(t("face_pair_" + g.kind))] : null);
  const withheld = Boolean(g.numbers_withheld && g.numbers_withheld.length);
  const values = [];
  const holdsNumber = (x) => typeof x === "number" || (Array.isArray(x) && x.some(holdsNumber))
    || (x !== null && typeof x === "object" && Object.values(x).some(holdsNumber));
  const text = (x) => (Array.isArray(x) ? x.map(text).join(":") : x !== null && typeof x === "object"
    ? Object.entries(x).map(([a, b]) => `${a}:${text(b)}`).join("/") : String(x));
  for (const [k, v] of Object.entries(g.module_values || {})) {
    // the platform's own check; the files' hashes (the hash of the parameters a fit was made with is no file's: shown)
    if (k === "arithmetic" || (/sha256$/.test(k) && k !== "params_sha256")) continue;
    if (k === "document" && v && typeof v === "object") { values.push(`document.status=${v.status}`); continue; }
    if (Array.isArray(v)) {
      if (withheld && holdsNumber(v)) continue;                       // tooth numbers nobody may use (Д-32)
      values.push(`${k}=${v.length ? v.map(text).join(",") : "—"}`);
    } else if (v === null || typeof v !== "object") {
      values.push(`${k}=${v}`);
    } else if (g.face_registration_id) {
      // dental-face's own numbers of a fit, its start, its region and its mirror verdict: one level down
      for (const [a, b] of Object.entries(v)) values.push(`${k}.${a}=${b}`);
    }
  }
  out.append(el("div", {}, `${t("viewer_codes")}: `, el("span", { class: "codes" }, values.map((x) => code(x + " ")))));
  if (withheld) {
    out.append(el("div", { class: "tag warn", text: t("numbers_withheld") }),
      el("div", { class: "codes" }, g.numbers_withheld.map((x) => code(x + " "))));
  } else if (g.teeth && g.teeth.length) {
    const teeth = el("table", { class: "small" }, el("tr", {}, el("th", { text: t("viewer_col_tooth") }),
      el("th", { text: t("page_tooth_residuals") }), el("th", { text: t("page_moved_mm") })));
    for (const x of g.teeth) {
      teeth.append(el("tr", {}, el("td", { text: String(x.fdi) }),
        el("td", { text: x.residual_median_mm === null ? "—" : String(x.residual_median_mm) }),
        el("td", { text: x.moved_mm === null ? "—" : String(x.moved_mm) })));
    }
    out.append(teeth);
  }
  return out;
}

// The platform's outcome of a registration: its level, identity, side and marks; each check with its state and what it
// found (its codes); its teeth's states (counted where the numbers are withheld).
function registrationOutcome(g) {
  // a face scan's registration that did not hold places nothing: said so, never worded as a layer's level
  const held = !(g.face_registration_id && g.module_values && g.module_values.registered === false);
  const out = el("div", {}, el("strong", { text: `${registrationId(g)} · ${held ? t("level_" + g.level)
    : t("face_registration_not_held")}` }), " ",
    tag(t("identity_" + g.identity)), tag(t("side_" + g.side)), g.marks.map((m) => tag(t("mark_" + m), "warn")));
  const table = el("table", { class: "small" }, el("tr", {}, el("th", { text: t("page_col_what") }),
    el("th", { text: t("page_col_state") }), el("th", { text: t("page_col_detail") })));
  for (const c of g.checks) {
    table.append(el("tr", {}, el("td", { text: t("check_" + c.check) }),
      el("td", {}, tag(t("check_state_" + c.state), c.state === "passed" ? "ok" : c.state === "failed" ? "stop" : "warn")),
      el("td", {}, c.codes.map((x) => code(x + " ")))));
  }
  out.append(table);
  if (g.level === "approximate") out.append(el("div", {}, tag(t("approximate_not_for_measurement"), "warn")));
  const counts = {};
  if (g.teeth_counts) Object.assign(counts, g.teeth_counts);
  else for (const x of g.teeth || []) counts[x.state] = (counts[x.state] || 0) + 1;
  out.append(el("div", { class: "muted" }, Object.entries(counts).map(([st, n]) => `${t("tooth_state_" + st)}: ${n} `)));
  return out;
}

function answerForm(kind, subject, what, ev, given) {
  const form = el("form", { class: "answers" });
  // the answers the case asks: a stale stop's are the queue's (revoke it, or what the layer takes anew)
  const answers = what === "revoke" ? ["revoked"] : given || ANSWERS[what] || ANSWERS[kind];
  const name = "a" + Math.random().toString(36).slice(2);
  answers.forEach((a, i) => form.append(el("label", {}, el("input", { type: "radio", name, value: a, checked: i === 0 && answers.length === 1 }),
    " ", t("answer_" + a))));
  const note = el("textarea", { maxlength: NOTE_MAX, placeholder: t("viewer_note") });
  const msg = el("div", { class: "message" });
  form.append(note, el("button", { type: "submit", text: t("viewer_send") }), msg);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const chosen = form.querySelector(`input[name="${name}"]:checked`);
    if (!chosen) { msg.className = "message stop"; msg.textContent = t("viewer_choose_answer"); return; }
    const body = { kind, subject, answer: chosen.value, case_sha256: state.session.case_sha256 };
    if (note.value.trim()) body.note = note.value.trim();
    form.querySelector("button").disabled = true;
    let out;
    try {
      out = await post("/api/decisions", body);
    } catch (e) {
      msg.className = "message stop";
      msg.textContent = `${t("viewer_refused")}: ${errorText(e)}`;
      notice(msg.textContent, true);
      form.querySelector("button").disabled = false;
      if (RELOAD_ON.includes(e.code)) await reload(msg.textContent);
      return;
    }
    msg.className = "message ok";
    msg.textContent = `${t("viewer_recorded")} (${out.decision_id})`;
    notice(msg.textContent, false);           // stays when the queue is drawn again below
    await reload();
  });
  return form;
}

// ------------------------------------------------------------------------------------------------ results, decisions
function renderResults() {
  const pane = $("pane-results");
  pane.replaceChildren();
  for (const r of state.doc.module_results) {
    pane.append(el("div", { class: "item" }, el("header", {}, el("strong", { text: `${r.result_id} · ${r.module}` }),
      tag(r.study_key), r.kind ? tag(r.kind) : null), el("div", {}, resultTags(r)), notices(r),
    el("div", { class: "codes" }, (r.module_blocks || []).map((c) => code(c + " "))), reportButtons(r.result_id),
    viewsNotTaken(r.result_id)));
  }
}

function subjectText(d) {
  if (d.kind === "result_use") {
    const r = state.doc.module_results.find((x) => x.sha256 === d.subject.result_sha256);
    return r ? `${r.result_id} · ${r.study_key}` : d.subject.result_sha256.slice(0, 12);
  }
  if (d.kind === "lens_entry") return `${t("lens_" + d.subject.lens)} · ${d.subject.question}`;
  if ("face_study" in d.subject) return `${d.subject.face_study} · ${d.subject.with_study}`;
  return `${d.subject.scan_study} · ${d.subject.jaw} · ${d.subject.cbct_study}`;
}

function renderDecisions() {
  const pane = $("pane-decisions");
  const ds = state.doc.review.decisions;
  pane.replaceChildren();
  if (!ds.length) pane.append(el("div", { class: "muted", text: t("page_none") }));
  for (const d of ds) {
    const box = el("div", { class: "item" }, el("header", {}, el("strong", { text: `${d.decision_id} · ${t("decision_" + d.kind)}` }),
      tag(subjectText(d)), tag(t("answer_" + d.answer), CONFIRMING.includes(d.answer) ? "ok"
        : d.kind === "lens_entry" ? "" : "stop"),
      // a lens entry is the clinician's note: in force or stale, never a gate passed - its results' contradictions are
      // said in its lens (the re-check of phase 5, RC5-16)
      tag(t("decision_state_" + d.state), d.kind === "lens_entry" ? (d.state === "stale" ? "warn" : "")
        : d.state === "applied" ? "ok" : "warn"),
      d.state === "stale" && STOPS.includes(d.answer) ? tag(t("viewer_stale_still_stops"), "stop") : null),
      d.note ? el("div", { class: "notice", text: d.note }) : null);
    if (state.session.may_decide) {
      // a lens entry's evidence is its lens: revoked on the lens's own tab, the lens shown first (the server records
      // the lens as shown there)
      box.append(el("button", { type: "button", text: t("viewer_revoke"), onclick: () => d.kind === "lens_entry"
        ? chooseLens(d.subject.lens, d.subject.question) : openEvidence(box, d.kind, d.subject, "revoke") }));
    }
    pane.append(box);
  }
}

async function openReport(view) {
  try {
    const out = await post(`/api/views/${view.view_id}/${view.sha256}/ticket`, {});
    $("report-title").textContent = `${t("view_report")} · ${view.result_id}`;
    $("report-frame").src = out.url;
    $("report-dialog").showModal();
  } catch (e) {
    setStatus(errorText(e), true);
    if (RELOAD_ON.includes(e.code)) await reload(errorText(e));
  }
}

// ------------------------------------------------------------------------------------------------ the 3D view
const view = { renderer: null, scene: null, camera: null, controls: null, groups: {}, materials: {}, meshes: [],
  box: null, plane: new Plane(new Vector3(-1, 0, 0), 0), drawn: null, failed: false, gen: 0, layers: {},
  faces: {}, approx: {}, aloneMesh: null };

// The surface dental-face writes of a face scan: exactly its header, the vertices as doubles, the triangles as 32-bit
// indices, exactly the size the header says. Anything else is not drawn (the platform read the whole file before it
// named it a view; the page reads no other format).
const FACE_HEADER = new RegExp("^ply\\nformat binary_little_endian 1\\.0\\nelement vertex ([1-9][0-9]{0,9})\\n"
  + "property double x\\nproperty double y\\nproperty double z\\n"
  + "element face ([1-9][0-9]{0,9})\\nproperty list uchar int vertex_indices\\nend_header\\n");

function faceGeometry(buf) {
  const refuse = () => Object.assign(new Error("surface_not_read"), { code: "surface_not_read" });
  if (!(buf instanceof ArrayBuffer)) throw refuse();
  let head = "";
  for (const b of new Uint8Array(buf, 0, Math.min(buf.byteLength, 512))) head += String.fromCharCode(b);
  const m = FACE_HEADER.exec(head);
  if (!m) throw refuse();
  const n = Number(m[1]);
  const k = Number(m[2]);
  const start = m[0].length;
  if (buf.byteLength !== start + 24 * n + 13 * k) throw refuse();
  const data = new DataView(buf);
  const positions = new Float32Array(3 * n);
  for (let i = 0; i < 3 * n; i += 1) {
    positions[i] = data.getFloat64(start + 8 * i, true);
    if (!Number.isFinite(positions[i])) throw refuse();
  }
  const index = new Uint32Array(3 * k);
  let at = start + 24 * n;
  for (let j = 0; j < k; j += 1) {
    if (data.getUint8(at) !== 3) throw refuse();
    at += 1;
    for (let c = 0; c < 3; c += 1) {
      const v = data.getInt32(at, true);
      if (v < 0 || v >= n) throw refuse();
      index[3 * j + c] = v;
      at += 4;
    }
  }
  const geometry = new BufferGeometry();
  geometry.setAttribute("position", new BufferAttribute(positions, 3));
  geometry.setIndex(new BufferAttribute(index, 1));
  geometry.computeVertexNormals();
  return geometry;
}

// A face scan's mesh: in place by the similarity the server composed (row-major, the scale in it), or alone in its
// own frame (no matrix).
function faceMesh(buf, matrix, opacity) {
  const style = FACE_STYLE;
  const material = new MeshStandardMaterial({ color: style.color, metalness: style.metalness, roughness: style.roughness,
    side: DoubleSide, transparent: opacity < 1, opacity, depthWrite: opacity >= 1 });
  const mesh = new Mesh(faceGeometry(buf), material);
  if (matrix) {
    mesh.matrixAutoUpdate = false;
    mesh.matrix.set(...matrix.flat());
  }
  return mesh;
}

function initThree() {
  const canvas = $("canvas");
  const renderer = new WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
  renderer.outputColorSpace = SRGBColorSpace;
  renderer.localClippingEnabled = true;
  const scene = new Scene();
  scene.background = new Color(0xe8ebef);
  const camera = new PerspectiveCamera(30, 1, 0.5, 5000);
  camera.up.set(0, 0, 1);                                   // LPS: +z is superior
  scene.add(new HemisphereLight(0xffffff, 0x8a96a3, 0.9), new AmbientLight(0xffffff, 0.25));
  const key = new DirectionalLight(0xffffff, 1.1);
  key.position.set(0.3, -1, 0.6);
  camera.add(key);
  scene.add(camera);
  const controls = new OrbitControls(camera, canvas);
  controls.enableDamping = true;
  Object.assign(view, { renderer, scene, camera, controls });
  for (const [g, s] of Object.entries(LAYER_STYLE)) {
    view.materials[g] = new MeshStandardMaterial({ color: s.color, metalness: s.metalness, roughness: s.roughness,
      side: DoubleSide, transparent: s.opacity < 1, opacity: s.opacity, depthWrite: s.opacity >= 1 });
  }
  const resize = () => {
    const r = canvas.parentElement.getBoundingClientRect();
    renderer.setSize(Math.max(1, r.width), Math.max(1, r.height), false);
    camera.aspect = Math.max(1, r.width) / Math.max(1, r.height);
    camera.updateProjectionMatrix();
  };
  new ResizeObserver(resize).observe(canvas.parentElement);
  resize();
  let down = null;
  canvas.addEventListener("pointerdown", (e) => { down = [e.clientX, e.clientY]; });
  canvas.addEventListener("pointerup", (e) => {
    if (down && Math.hypot(e.clientX - down[0], e.clientY - down[1]) < 4) pick(e);
    down = null;
  });
  $("section-axis").addEventListener("change", applySection);
  $("section-pos").addEventListener("input", applySection);
  const loop = () => {
    controls.update();
    renderer.render(scene, camera);
    placeSideLabels();
    requestAnimationFrame(loop);
  };
  loop();
}

function clearScene() {
  for (const g of Object.values(view.groups)) view.scene.remove(g);
  for (const m of view.meshes) m.geometry.dispose();
  for (const m of [...Object.values(view.faces), view.aloneMesh]) {
    if (!m) continue;
    view.scene.remove(m);
    m.geometry.dispose();
    m.material.dispose();
  }
  view.groups = {};
  view.meshes = [];
  view.faces = {};
  view.approx = {};                   // every new drawing starts with the approximate layers off
  view.aloneMesh = null;
  view.box = null;
}

// The scene's surfaces, all of them or none: every file is fetched before anything is drawn, so a surface missing
// never reads as a structure absent (the review of 01.12); a newer drawing (another day, the case shown again) takes
// over from an older one still waiting. Returns whether the scene stands as the server's scene lists it.
async function drawScene() {
  const sc = state.scene;
  if (!view.renderer) initThree();
  // a scan shown alone that the case shown now no longer offers (another day's answer, the case made again): back
  // to the avatar
  if (state.alone && !sc.alone.some((a) => a.study_key === state.alone)) state.alone = "";
  if (state.alone) return drawAlone();
  const key = JSON.stringify([sc.result_id, sc.layers.map((l) => l.surfaces.map((s) => [s.view_id, s.sha256])),
    sc.placed.map((p) => [p.view_id, p.sha256, p.level, p.matrix])]);
  if (view.drawn === key && !view.failed) { renderSchema(); renderLeft(); applyCaption(); return true; }
  const gen = ++view.gen;
  clearScene();
  view.drawn = null;
  view.failed = false;
  renderSchema();
  renderLeft();
  applyCaption();
  document.body.dataset.drawn = "0";
  delete document.body.dataset.sides;
  if (sc.state !== "patient_frame") { view.drawn = key; return true; }
  const loader = new STLLoader();
  try {
    // the scene's own surfaces only: no face scan is drawn with it (each is asked for when its layer is turned on)
    const fetched = await Promise.all(sc.layers.flatMap((layer) => layer.surfaces.map((s) =>
      api(`/api/views/${s.view_id}/${s.sha256}`).then((buf) => ({ layer: layer.layer, s, buf })))));
    if (gen !== view.gen) return false;
    for (const layer of sc.layers) {
      const group = new Group();
      group.name = layer.layer;
      view.groups[layer.layer] = group;
      view.scene.add(group);
      applyLayer(layer.layer);
    }
    for (const { layer, s, buf } of fetched) {
      const geometry = loader.parse(buf);
      geometry.computeVertexNormals();
      const mesh = new Mesh(geometry, view.materials[layer]);
      mesh.userData = { structure: s.structure, fdi: s.fdi, layer, view_id: s.view_id };
      view.groups[layer].add(mesh);
      view.meshes.push(mesh);
    }
  } catch (e) {
    if (gen !== view.gen) return false;
    clearScene();
    renderSchema(true);
    renderLeft();
    setStatus(`${t("viewer_scene_failed")}: ${errorText(e)}`, true);
    if (RELOAD_ON.includes(e.code)) await reload(errorText(e));
    return false;
  }
  view.drawn = key;
  view.scene.updateMatrixWorld(true);      // the box and the sides measured as the scene is drawn, groups and all
  view.box = new Box3();
  for (const m of view.meshes) view.box.expandByObject(m);
  fitCamera();
  applySection();
  applyCaption();
  document.body.dataset.drawn = String(view.meshes.length);       // the browser test reads it
  document.body.dataset.sides = JSON.stringify(sidesOnScreen());   // and where each side's structures stand
  return true;
}

// An approximate layer turned on or off (brief 5.3): its surface is fetched when first turned on; while any is on,
// the caption stands on the screen and the section is off. A surface not received leaves the layer off, with why.
async function toggleApproximate(p, on) {
  const gen = view.gen;
  view.approx[p.study_key] = on;
  if (on && !view.faces[p.study_key]) {
    try {
      const buf = await api(`/api/views/${p.view_id}/${p.sha256}`);
      if (gen !== view.gen) return;
      const mesh = faceMesh(buf, p.matrix, APPROXIMATE_OPACITY);
      view.faces[p.study_key] = mesh;
      view.scene.add(mesh);
    } catch (e) {
      if (gen !== view.gen) return;
      view.approx[p.study_key] = false;
      setStatus(`${t("viewer_layer_failed")}: ${errorText(e)}`, true);
      if (RELOAD_ON.includes(e.code)) { await reload(errorText(e)); return; }
    }
  }
  if (view.faces[p.study_key]) view.faces[p.study_key].visible = Boolean(view.approx[p.study_key]);
  applySection();
  applyCaption();
  renderLeft();
}

const approximateOn = () => state.scene.placed.filter((p) => view.approx[p.study_key]);

// What stands on the screen with the data (brief 5.3, 8): «наближено — не для вимірів» while an approximate layer is
// on, «власна система скану — не суміщено» for a scan shown alone, «масштаб не перевірено» with either when so.
function applyCaption() {
  const node = $("caption");
  const words = [];
  let shown = [];
  if (state.alone) {
    words.push(t("viewer_alone_caption"));
    shown = state.scene.alone.filter((a) => a.study_key === state.alone);
  } else if (state.scene && state.scene.state === "patient_frame" && !view.failed) {
    shown = approximateOn();
    if (shown.length) words.push(t("approximate_not_for_measurement"));
  }
  // a scale the teeth contradict is said as such; one a clinician declared and the teeth do not confirm, as such;
  // one without a reference, in the glossary's approved words - only a verified scale is millimetres
  if (shown.some((x) => x.scale === "mismatch")) words.push(t("face_scale_mismatch"));
  if (shown.some((x) => x.scale === "declared")) words.push(t("face_scale_declared"));
  if (shown.some((x) => x.scale === "unverified")) words.push(t("scale_unverified"));
  node.textContent = words.join(" · ");
  node.hidden = words.length === 0;
  document.body.dataset.caption = words.join(" · ");                          // the browser test reads these
  const on = state.alone || !state.scene ? [] : approximateOn();
  document.body.dataset.approx = JSON.stringify(on.map((p) => p.study_key));
  // how each approximate layer that is on is drawn: its material's opacity and whether it is drawn as transparent
  document.body.dataset.approxDrawn = JSON.stringify(on.map((p) => {
    const m = view.faces[p.study_key];
    return m ? [m.material.opacity, m.material.transparent, m.visible] : null;
  }));
  document.body.dataset.alone = state.alone;
}

// One face scan by itself, in its own frame: the scanner's axes, so no side is marked, no section, nothing measured.
async function showAlone(key) {
  state.alone = state.scene.alone.some((a) => a.study_key === key) ? key : "";
  view.drawn = null;                       // the scene is drawn anew either way
  try {
    if (await drawScene()) setStatus("");
  } catch (e) {
    setStatus(errorText(e), true);
  }
}

async function drawAlone() {
  const a = state.scene.alone.find((x) => x.study_key === state.alone);
  const gen = ++view.gen;
  clearScene();
  view.drawn = null;
  view.failed = false;
  renderSchema();
  renderLeft();
  applyCaption();
  document.body.dataset.drawn = "0";
  delete document.body.dataset.sides;
  try {
    const buf = await api(`/api/views/${a.view_id}/${a.sha256}`);
    if (gen !== view.gen) return false;
    view.aloneMesh = faceMesh(buf, null, 1.0);
    view.scene.add(view.aloneMesh);
  } catch (e) {
    if (gen !== view.gen) return false;
    clearScene();
    renderSchema(true);
    renderLeft();
    setStatus(`${t("viewer_scene_failed")}: ${errorText(e)}`, true);
    if (RELOAD_ON.includes(e.code)) await reload(errorText(e));
    return false;
  }
  view.scene.updateMatrixWorld(true);
  view.box = new Box3().setFromObject(view.aloneMesh);
  fitCamera();
  applySection();
  applyCaption();
  document.body.dataset.drawn = "1";
  return true;
}

// Where the patient's own right and left structures stand on the screen (the mean x of their centres, -1 … 1):
// dental-ct names them (the right sinus, the teeth of quadrants 1 and 4, 5 and 8). Seen from the front, the right
// stands left of the left (brief 5.4: never mirrored).
function sidesOnScreen() {
  view.scene.updateMatrixWorld(true);      // the camera where fitCamera put it, every group's transform applied
  const out = { right: [], left: [] };
  for (const m of view.meshes) {
    const u = m.userData;
    const quadrant = /^(?:tooth|pulp)_([1-8])[0-9]$/.exec(u.structure);
    const side = u.structure === "sinus_right" || (quadrant && "1458".includes(quadrant[1])) ? "right"
      : u.structure === "sinus_left" || (quadrant && "2367".includes(quadrant[1])) ? "left" : null;
    if (!side) continue;
    const c = new Box3().setFromObject(m).getCenter(new Vector3()).project(view.camera);
    out[side].push(c.x);
  }
  const mean = (xs) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null);
  return { right: mean(out.right), left: mean(out.left) };
}

function fitCamera() {
  if (!view.box || view.box.isEmpty()) return;
  const center = view.box.getCenter(new Vector3());
  const size = view.box.getSize(new Vector3()).length();
  view.camera.near = size / 200;
  view.camera.far = size * 20;
  view.camera.position.copy(center).add(new Vector3(0, -1.9 * size, 0.15 * size));    // from the front (LPS: -y)
  view.camera.updateProjectionMatrix();
  view.controls.target.copy(center);
  view.controls.update();
}

// The clinician's choice for each layer (shown or not, its opacity): kept across drawings and languages; the groups and
// materials follow it.
function layerState(name) {
  if (!view.layers[name]) view.layers[name] = { visible: true, opacity: LAYER_STYLE[name].opacity };
  return view.layers[name];
}

// A lens chooses the scene's layers its questions look at (brief 6: «добір шарів»); no lens, or one not shown: every
// layer. The clinician may still switch any layer; a lens changes nothing of the case.
function applyLensLayers() {
  const v = state.lens && state.lenses ? state.lenses.lenses.find((x) => x.lens === state.lens) : null;
  for (const name of Object.keys(LAYER_STYLE)) {
    setLayer(name, !v || v.state !== "shown" || v.layers.includes(name), layerState(name).opacity);
  }
}

function setLayer(name, visible, opacity) {
  Object.assign(layerState(name), { visible, opacity });
  applyLayer(name);
}

function applyLayer(name) {
  const st = layerState(name);
  if (view.groups[name]) view.groups[name].visible = st.visible;
  const m = view.materials[name];
  if (!m) return;
  m.opacity = st.opacity;
  m.transparent = st.opacity < 1;
  m.depthWrite = st.opacity >= 1;
  m.needsUpdate = true;
}

function applySection() {
  // with an approximate layer on, or a scan shown alone, there is no section (brief 5.3): the choice is put back to
  // «без перерізу» and says why
  const blocked = Boolean(state.alone) || (state.scene && approximateOn().length > 0);
  const select = $("section-axis");
  if (blocked) select.value = "off";
  select.disabled = blocked;
  $("section-note").textContent = !blocked ? "" : t(state.alone ? "viewer_section_off_alone" : "viewer_section_off_approximate");
  $("section-note").hidden = !blocked;
  const axis = select.value;
  const pos = $("section-pos");
  pos.disabled = axis === "off" || !view.box;
  const planes = axis === "off" || !view.box ? [] : [view.plane];
  if (planes.length) {
    const i = { lr: "x", ap: "y", si: "z" }[axis];
    const lo = view.box.min[i];
    const hi = view.box.max[i];
    const at = lo + (hi - lo) * (pos.value / 1000);
    view.plane.normal.set(i === "x" ? -1 : 0, i === "y" ? -1 : 0, i === "z" ? -1 : 0);
    view.plane.constant = at;
  }
  for (const m of Object.values(view.materials)) { m.clippingPlanes = planes; m.needsUpdate = true; }
  // with an approximate layer on, or a scan alone, the section is off (no plane): a face scan is never cut
  for (const m of Object.values(view.faces)) { m.material.clippingPlanes = planes; m.material.needsUpdate = true; }
}

function placeSideLabels() {
  const right = $("side-right");
  const left = $("side-left");
  const show = state.scene && state.scene.state === "patient_frame" && view.box && !view.box.isEmpty()
    && !state.alone;                     // a scan alone stands in the scanner's own axes: no side is marked
  right.hidden = left.hidden = !show;
  if (!show) return;
  const c = view.box.getCenter(new Vector3());
  const w = view.box.max.x - view.box.min.x;
  const rect = view.renderer.domElement.getBoundingClientRect();
  // LPS: the patient's right is -x, the left +x (the scene is never mirrored: brief 5.4)
  for (const [node, x, term] of [[right, view.box.min.x - 0.08 * w, "viewer_side_right"],
    [left, view.box.max.x + 0.08 * w, "viewer_side_left"]]) {
    const p = new Vector3(x, c.y, c.z).project(view.camera);
    node.textContent = t(term);
    node.style.left = `${((p.x + 1) / 2) * rect.width}px`;
    node.style.top = `${((1 - p.y) / 2) * rect.height}px`;
  }
}

function pick(e) {
  const rect = view.renderer.domElement.getBoundingClientRect();
  const ray = new Raycaster();
  ray.setFromCamera(new Vector2(((e.clientX - rect.left) / rect.width) * 2 - 1, -((e.clientY - rect.top) / rect.height) * 2 + 1), view.camera);
  const cut = $("section-axis").value !== "off";
  const hit = ray.intersectObjects(view.meshes.filter((m) => m.parent.visible), false)
    .find((h) => !cut || view.plane.distanceToPoint(h.point) >= 0);      // a point the section hides is not picked
  const box = $("picked");
  if (!hit) { box.hidden = true; return; }
  const u = hit.object.userData;
  const kind = /^pulp_/.test(u.structure) ? "pulp" : "tooth";
  const name = u.layer === "teeth" ? (u.fdi !== null ? `${t("structure_" + kind)} ${u.fdi}` : t(`structure_${kind}_no_number`))
    : t("structure_" + u.structure);
  box.replaceChildren(el("strong", { text: name }), " ", tag(t("layer_" + u.layer)),
    el("div", { class: "muted", text: `${state.scene.study_key} · ${state.scene.result_id}` }),
    el("div", {}, reportButtons(state.scene.result_id)),
    el("button", { type: "button", text: t("viewer_close"), onclick: () => { box.hidden = true; } }));
  box.hidden = false;
}

// Without 3D data of the patient there is no avatar: a drawing of two arches, not of this patient (brief 5.7).
function renderSchema(failed = false) {
  const holder = $("schema");
  if (failed) view.failed = true;
  const schema = view.failed || !state.scene || (state.scene.state !== "patient_frame" && !state.alone);
  holder.hidden = !schema;
  $("canvas").hidden = schema;
  if (!schema) return;
  const NS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "0 0 400 300");
  for (const [base, dir] of [[140, -1], [160, 1]]) {          // the upper arch opens downwards, the lower upwards
    for (let i = 0; i < 16; i += 1) {
      const a = Math.PI * (0.08 + 0.84 * (i / 15));
      const e = document.createElementNS(NS, "ellipse");
      e.setAttribute("cx", String(200 + 150 * Math.cos(a)));
      e.setAttribute("cy", String(base + dir * 95 * Math.sin(a)));
      e.setAttribute("rx", "9");
      e.setAttribute("ry", "12");
      e.setAttribute("fill", "#fff");
      e.setAttribute("stroke", "#9aa3ad");
      svg.append(e);
    }
  }
  holder.replaceChildren(svg, el("div", { class: "schema-caption", text: t("viewer_schema") }));
  document.body.dataset.drawn = "0";
}

boot();
