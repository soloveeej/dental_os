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
// face_state_<state>, face_scale_<state>, face_pair_<kind>.
const LAYER_STYLE = {
  teeth: { color: 0xf1ead8, opacity: 1.0, metalness: 0.0, roughness: 0.55 },
  bone: { color: 0xd8d2c4, opacity: 0.5, metalness: 0.0, roughness: 0.8 },
  sinuses: { color: 0x7fa7d6, opacity: 0.45, metalness: 0.0, roughness: 0.7 },
  airway: { color: 0x8fd3d0, opacity: 0.35, metalness: 0.0, roughness: 0.7 },
  restorations: { color: 0xc9b26b, opacity: 1.0, metalness: 0.4, roughness: 0.4 },
  face: { color: 0xd9c7b8, opacity: 0.55, metalness: 0.0, roughness: 0.9 },
};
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
  open: {}, reloading: false, reloads: 0, sceneAsked: 0, alone: "",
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
  [state.session, state.doc, state.queue] = await Promise.all([api("/api/session"), api("/api/case"),
    api("/api/queue")]);
  renderAll();
  await loadScene();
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
  const lens = $("lens");
  lens.replaceChildren(el("option", { text: t("viewer_lens_none") }));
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
    // a face scan whose link is geometric is a layer as the others, with its bounds' mark (brief 5.5)
    for (const p of sc.placed.filter((x) => x.level === "geometric")) {
      const st = layerState("face");
      const box = el("input", { type: "checkbox", checked: st.visible, "aria-label": t("layer_face") });
      box.addEventListener("change", () => setLayer("face", box.checked, st.opacity));
      layers.append(el("div", {}, box, " ", faceWords(p), tag(t("limits_not_validated"), "warn")));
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
  const offered = !state.alone && !view.failed && sc.state === "patient_frame"
    ? sc.placed.filter((p) => p.level !== "geometric") : [];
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
  for (const name of ["queue", "results", "decisions"]) $("pane-" + name).hidden = state.tab !== name;
  if (!state.doc) return;
  if (state.tab === "queue") renderQueue();
  if (state.tab === "results") renderResults();
  if (state.tab === "decisions") renderDecisions();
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
      tag(subjectText(d)), tag(t("answer_" + d.answer), CONFIRMING.includes(d.answer) ? "ok" : "stop"),
      tag(t("decision_state_" + d.state), d.state === "applied" ? "ok" : "warn"),
      d.state === "stale" && STOPS.includes(d.answer) ? tag(t("viewer_stale_still_stops"), "stop") : null),
      d.note ? el("div", { class: "notice", text: d.note }) : null);
    if (state.session.may_decide) {
      box.append(el("button", { type: "button", text: t("viewer_revoke"), onclick: () => openEvidence(box, d.kind, d.subject, "revoke") }));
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
  const style = LAYER_STYLE.face;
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
  const geometric = sc.placed.filter((p) => p.level === "geometric");
  try {
    const [fetched, faces] = await Promise.all([
      Promise.all(sc.layers.flatMap((layer) => layer.surfaces.map((s) =>
        api(`/api/views/${s.view_id}/${s.sha256}`).then((buf) => ({ layer: layer.layer, s, buf }))))),
      Promise.all(geometric.map((p) => api(`/api/views/${p.view_id}/${p.sha256}`).then((buf) => ({ p, buf }))))]);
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
    for (const { p, buf } of faces) {          // a face scan with a geometric link: a layer as the others
      const mesh = faceMesh(buf, p.matrix, layerState("face").opacity);
      mesh.visible = layerState("face").visible;
      view.faces[p.study_key] = mesh;
      view.scene.add(mesh);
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
  for (const m of Object.values(view.faces)) view.box.expandByObject(m);    // a face drawn in place is a layer too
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

const approximateOn = () => state.scene.placed.filter((p) => p.level !== "geometric" && view.approx[p.study_key]);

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
    shown = shown.concat(state.scene.placed.filter((p) => p.level === "geometric" && layerState("face").visible));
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

function setLayer(name, visible, opacity) {
  Object.assign(layerState(name), { visible, opacity });
  applyLayer(name);
}

function applyLayer(name) {
  const st = layerState(name);
  if (view.groups[name]) view.groups[name].visible = st.visible;
  if (name === "face") {           // the face scans drawn in place by a geometric link: shown or not, together
    for (const p of state.scene.placed.filter((x) => x.level === "geometric")) {
      if (view.faces[p.study_key]) view.faces[p.study_key].visible = st.visible;
    }
    applyCaption();
    return;
  }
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
  // a face scan drawn in place by a geometric link is cut as the other layers are; with an approximate one on, or a
  // scan alone, there is no plane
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
