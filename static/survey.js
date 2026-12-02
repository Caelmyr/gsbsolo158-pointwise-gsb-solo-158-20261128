"use strict";

const element = id => document.getElementById(id);
const state = { workspaces: [], captures: [], survey: null, current: null, spots: [], tools: {}, points: [], pixel: null, results: [], active: null, tab: "measure", batch: null };
const labels = {
  minimum_cover:"Required coverage", min_coverage:"Required scale support",
  minimum_support:"Required image support", blue_trace_threshold:"Blue trace-cue threshold",
  half_width_mm:"Sample half-width (mm)", spacing_mm:"Station spacing (mm)",
  min_change:"Minimum crossing contrast", shift_x:"Horizontal shift (px)", shift_y:"Vertical shift (px)",
  second_shift_x:"Second photo horizontal shift (px)", second_shift_y:"Second photo vertical shift (px)",
  metal_light:"Metal light cutoff", minimum_tooth_pixels:"Minimum tooth pixels",
  dye_cutoff:"Red witness cutoff", nominal_pitch_um:"Reference pitch (µm)",
  tip_row:"Tip row, original image", root_row:"Root row, original image",
  maximum_bore_light:"Bore light ceiling", minimum_rim_light:"Minimum rim light",
  descriptor:"Image cue", radius:"Sampling radius (px)", gain_limit:"Maximum channel gain",
  max_conflict:"Maximum luminance difference", delta_light:"Luminance change limit",
  footprint_px:"Search footprint (px)", minimum_pixels:"Minimum pixels", reference_area_mm2:"Known area (mm²)",
  magenta_floor:"Copper tone colour cue", cyan_floor:"Cyan contrast", threshold_margin:"Cue ambiguity",
  minimum_clearance_mm:"Minimum image margin (mm)", maximum_blue_trace_cue:"Maximum blue trace cue",
  grid_unit:"Oil unit per grid", half_grid:"Half-grid allowance (grids)", target_oil:"Target oil per tooth",
  p_min:"Pressure factor lower", p_max:"Pressure factor upper", x_min:"Tongue position lower", x_max:"Tongue position upper",
  lock_side:"Locked guaranteed branch", mark_rgb_tolerance:"Mark RGB euclid tolerance",
  mark_channel_tolerance:"Mark RGB channel tolerance", lock_x:"Locked tongue x (optional)",
};
const oilStatusText = {signed:"签收 · Verify signed", rejected:"退回 · Rejected", pending:"待补 · Pending supplement"};
const oilSideText = {left:"左齿面 left (x)", right:"右齿面 right (1−x)", both:"两边 both"};
const palettes = {
  relief:"linear-gradient(90deg,#1a2632,#315856,#769071,#d2bd83,#fcf0ca)",
  icefire:"linear-gradient(90deg,#0a2953,#61b4de,#f5f6f1,#bb3a45,#5b0a21)",
  gray:"linear-gradient(90deg,#161719,#f8f8f8)",
  moss:"linear-gradient(90deg,#0a181a,#167053,#abc069,#f9efa7)",
};
const tabs = ["measure", "results", "exchange"];

const fetchJSON = async (url, opts = {}) => {
  const response = await fetch(url, opts);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "The request did not complete.");
  return data;
};
const json = (body, method = "POST") => ({ method, headers: {"Content-Type":"application/json"}, body: JSON.stringify(body) });
const capURL = (id, suffix) => "/api/captures/" + id + "/" + suffix;
const resURL = (id, suffix = "") => "/api/results/" + id + (suffix ? "/" + suffix : "");
const surveyURL = (suffix = "") => "/api/workspaces/" + state.survey.id + (suffix ? "/" + suffix : "");
const operation = () => element("operation").value;
const op = () => state.tools[operation()];
const make = (tag, text, className) => {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
};
const itemLabel = (key) => labels[key] || key.replaceAll("_", " ");
const valueLabel = value => value === null || value === undefined ? "—" : typeof value === "boolean" ? (value ? "Yes" : "No") : typeof value === "object" ? JSON.stringify(value) : String(value);
const err = error => notice(error.message, true);

function notice(value, error = false) {
  element("notice").textContent = value;
  element("notice").classList.toggle("error", error);
}
function longDate(value) {
  const date = new Date(value);
  return Number.isNaN(date.valueOf()) ? String(value) : date.toLocaleString([], {hour12:false});
}
function option(value, title) {
  const item = make("option", title);
  item.value = value;
  return item;
}
function settings(values) {
  return new URLSearchParams(values).toString();
}
function setTools(tools) {
  state.tools = tools;
  const groups = new Map();
  const options = [];
  for (const [id, tool] of Object.entries(tools)) {
    if (!groups.has(tool.group)) {
      const group = make("optgroup");
      group.label = tool.group;
      groups.set(tool.group, group);
      options.push(group);
    }
    groups.get(tool.group).append(option(id, tool.title));
  }
  const selector = element("operation");
  selector.replaceChildren(...options);
  if (tools["tooth-ledger"]) selector.value = "tooth-ledger";
}
async function listSurveys() {
  const data = await fetchJSON("/api/workspaces");
  state.workspaces = data.workspaces;
  const picker = element("survey-select");
  picker.replaceChildren(option("", "Choose a survey"), ...data.workspaces.map(item => option(item.id, item.title)));
  if (state.survey) picker.value = state.survey.id;
}
async function loadSurvey(id, selected) {
  const data = await fetchJSON("/api/workspaces/" + id);
  state.survey = data.workspace;
  state.captures = data.captures;
  state.current = null;
  state.active = null;
  state.spots = [];
  element("survey-select").value = id;
  element("survey-title").textContent = data.workspace.title;
  element("survey-location").textContent = data.workspace.location || "Local survey";
  element("upload-capture").disabled = false;
  element("saved-detail").hidden = true;
  resetMarks();
  paintCaptures();
  if (state.captures.length) {
    await selectCapture(state.captures.find(item => item.id === selected) || state.captures[0]);
  } else {
    element("figure").hidden = true;
    element("empty-view").hidden = false;
    element("capture-name").textContent = "Inspection scan viewer";
    element("capture-info").textContent = "Upload the first inspection scan image for this survey.";
    updateFields();
  }
  await listFindings();
  remember();
}
function remember() {
  if (state.survey) localStorage.setItem("gearproof-last", JSON.stringify({survey:state.survey.id,capture:state.current?.id}));
}
function paintCaptures() {
  const current = state.current?.id;
  const list = state.captures.map(item => {
    const button = make("button", undefined, "capture-button");
    button.type = "button";
    button.setAttribute("aria-pressed", String(item.id === current));
    const preview = make("img");
    preview.alt = "";
    preview.loading = "lazy";
    preview.src = capURL(item.id, "view.png") + "?view=original";
    const desc = make("span");
    const name = make("strong", item.measurement.name);
    const timestamp = make("small", item.measurement.captured_at.substring(11,16) + " UTC · " + item.width + "×" + item.height);
    desc.append(name, timestamp);
    button.append(preview, desc);
    button.addEventListener("click", () => selectCapture(item).catch(err));
    return button;
  });
  element("capture-list").replaceChildren(...list);
}
async function selectCapture(item) {
  state.current = item;
  resetMarks();
  paintCaptures();
  element("capture-name").textContent = item.measurement.name;
  const stock = item.measurement.specimen_kind === "unrecorded" ? "" : " · " + item.measurement.specimen_kind;
  const light = item.measurement.light_mode === "unrecorded" ? "" : " · " + item.measurement.light_mode + stock;
  element("capture-info").textContent = longDate(item.measurement.captured_at) + light + " · " + item.measurement.mm_per_pixel + " mm/px · " + Math.round(item.valid_fraction * 100) + "% valid" + (item.measurement.synthetic ? " · Synthetic exercise" : "");

  element("empty-view").hidden = true;
  element("figure").hidden = false;
  updateFields();
  showTab("measure");
  await Promise.all([paintView(), listSpots()]);
  remember();
}
async function paintView() {
  const item = state.current;
  if (!item) return;
  const view = element("view-style").value;
  const palette = element("palette").value;
  const response = await fetch(capURL(item.id,"view.png") + "?" + settings({view,palette}));
  if (!response.ok) throw new Error("The selected frame could not be displayed.");
  const blob = await response.blob();
  if (state.current?.id !== item.id || view !== element("view-style").value || palette !== element("palette").value) return;
  const image = element("capture-image");
  const fresh = URL.createObjectURL(blob);
  if (image.dataset.blob) URL.revokeObjectURL(image.dataset.blob);
  image.dataset.blob = fresh;
  image.src = fresh;
  const lower = response.headers.get("X-Display-Lower"), upper = response.headers.get("X-Display-Upper");
  element("scale-left").textContent = lower === null ? (view === "support" ? "Detector support" : "Original image") : lower + " luminance";
  element("scale-right").textContent = upper === null ? "" : upper;
  element("gradient").hidden = lower === null;
  element("gradient").style.background = palettes[palette];
  drawOverlay();
}
function resetMarks() {
  state.points = [];
  state.pixel = null;
  element("clear-marks").disabled = true;
  element("save-spot").disabled = true;
  element("point-reading").textContent = "";
  element("marks-status").textContent = "";
  drawOverlay();
}
function drawOverlay() {
  const canvas = element("overlay");
  const active = state.current;
  if (!active) return;
  canvas.width = active.width;
  canvas.height = active.height;
  const context = canvas.getContext("2d");
  context.clearRect(0, 0, canvas.width, canvas.height);
  if (!state.points.length) return;
  const coords = state.points;
  context.strokeStyle = "#ecf4c2";
  context.fillStyle = "#e9d48d55";
  context.lineWidth = Math.max(1, canvas.width / 450);
  context.beginPath();
  context.moveTo(coords[0][0], coords[0][1]);
  for (const [x,y] of coords.slice(1)) context.lineTo(x,y);
  if (op()?.drawing === "polygon" && coords.length >= 3) {
    context.closePath();
    context.fill();
  }
  context.stroke();
  for (const [x,y] of coords) {
    context.fillStyle = "#faeec7";
    context.beginPath();
    context.arc(x,y,Math.max(2,canvas.width / 200),0,2*Math.PI);
    context.fill();
  }
}
function pointer(event) {
  const bounds = element("overlay").getBoundingClientRect();
  const item = state.current;
  if (!item || !bounds.width || !bounds.height) return null;
  const x = Math.max(0, Math.min(item.width - 1, Math.floor((event.clientX - bounds.left) * item.width / bounds.width)));
  const y = Math.max(0, Math.min(item.height - 1, Math.floor((event.clientY - bounds.top) * item.height / bounds.height)));
  return [x,y];
}
async function pick(event) {
  const item = state.current;
  const mark = pointer(event);
  if (!mark || !item) return;
  state.pixel = mark;
  if (op().drawing !== "none") {
    if ((op().drawing === "pair" && state.points.length === 2) || op().drawing === "point") state.points = [];
    if (state.points.length < 24) state.points.push(mark);
    element("clear-marks").disabled = !state.points.length;
    element("marks-status").textContent = state.points.length + (state.points.length === 1 ? " mark" : " marks");
    drawOverlay();
  }
  const observed = await fetchJSON(capURL(item.id,"read") + "?" + settings({x:mark[0],y:mark[1]}));
  if (state.current?.id !== item.id || state.pixel !== mark) return;
  element("point-reading").textContent = "Pixel " + mark.join(", ") + " · " + (observed.centre_rgb === null ? "Unmeasured" : "RGB " + observed.centre_rgb.join(" / "));
  element("save-spot").disabled = !observed.valid;
}
async function listSpots() {
  const item = state.current;
  if (!item) {
    element("spots").replaceChildren();
    return;
  }
  const data = await fetchJSON(capURL(item.id,"spots"));
  if (state.current?.id !== item.id) return;
  state.spots = data.spots;
  const sheet = element("spot-contact");
  sheet.hidden = !state.spots.length;
  sheet.href = capURL(item.id,"spot-sheet.png");
  element("spots").replaceChildren(...data.spots.map(spot => {
    const marker = make("div", spot.title, "spot-item");
    marker.append(make("small", spot.x + ", " + spot.y + " · " + "RGB " + valueLabel(spot.observed.median_rgb)));
    return marker;
  }));
}
function configureField(key, initial) {
  const label = make("label", itemLabel(key), "field");
  const options = {descriptor:["blue_trace","copper_tone","shade"], model:["translation","rigid","affine"], palette:Object.keys(palettes), lock_side:["left","right"]};
  const entry = options[key] ? make("select") : make("input");
  if (options[key]) {
    for (const value of options[key]) {
      const item = option(value, key === "lock_side" ? (value === "left" ? "left · 保左齿面，锁 x≈0.70" : "right · 保右齿面，锁 x≈0.30") : value);
      entry.append(item);
    }
  }
  if (typeof initial === "number") {
    entry.type = "number";
    entry.step = "any";
  }
  entry.value = initial;
  entry.dataset.parameter = key;
  label.append(entry);
  return label;
}
function updateFields() {
  const tool = op();
  if (!tool) return;
  const instructions = {
    polygon:"Click three or more vertices to draw a measurement area. No marks selects the full frame.",
    line:"Click along the trace to add vertices. No marks uses the suggested line.",
    pair:"Click the two required locations on the image.",
    point:"Choose the measured source pixel.",
    none:"Click a pixel for a RGB reading.",
  };
  element("drawing-instructions").textContent = instructions[tool.drawing];
  if (operation() === "oil-distribution-order") {
    element("drawing-instructions").textContent =
      "GP-158 三尺沿原行 36/51/66、原列 20–137；台号标 (21,86)、供油标记 (138,86) 已按教学台内置。" +
      "选好保支路后直接 Preview 核对 13/13/102 等读数，再 Save finding 存成可反复用的分油单；" +
      "回照在 Saved findings 的分油单里 Verify finding。";
  }
  element("parameter-fields").replaceChildren(...Object.entries(tool.defaults).map(([field, value]) => configureField(field,value)));
  element("advanced").value = "";
  updateSavedToothField();
  const examples = {
    overlap: {tiles:[{x:0,y:0},{x:25,y:3}]},
    classify:{training:[{land:"blue_trace",points:[[36,58],[52,58],[52,74],[36,74]]},
                        {land:"copper_tone",points:[[253,58],[272,58],[272,74],[253,74]]}]},
    scale:{references:[{points:[[30,278],[62,278]],length_mm:.64}]},
    "tooth-ledger":{points:[[48,61],[416,61],[416,113],[48,113]],tip_row:82,root_row:102},
    "tooth-profile":{points:[[48,61],[416,61],[416,113],[48,113]],tip_row:82,root_row:102},
    "root-pitch":{points:[[48,61],[416,61],[416,113],[48,113]],tip_row:82,root_row:102},
    "witness-check":{points:[[84,102],[108,102]]},
  };
  element("advanced").placeholder = JSON.stringify(examples[operation()] || {});
  configureControlPatches(state.current?.measurement.synthetic && examples[operation()]);
  const others = state.captures.filter(item => item.id !== state.current?.id);
  const extra = element("other-captures");
  if (tool.maximum === 2) {
    const choice = make("select");
    choice.id = "secondary";
    choice.append(option("","Choose a capture"), ...others.map(x => option(x.id,x.measurement.name)));
    const label = make("label","Second capture");
    label.append(choice);
    extra.replaceChildren(label);
  } else if (tool.maximum > 2) {
    const listing = make("div", undefined, "check-list");
    for (const item of others) {
      const label = make("label", item.measurement.name, "check");
      const check = make("input");
      check.value = item.id;
      check.type = "checkbox";
      check.className = "timed-choice";
      label.prepend(check);
      listing.append(label);
    }
    extra.replaceChildren(make("p","Additional captures"), listing);
  } else {
    extra.replaceChildren();
  }
  element("preview").disabled = !state.current;
  element("save").disabled = !state.current;
  element("analysis-result").hidden = true;
}
function configureControlPatches(example) {
  const container = element("control-patches");
  container.replaceChildren();
  container.hidden = !example;
  if (!example) return;
  const demo = make("button", "Load exercise positions");
  demo.type = "button";
  demo.addEventListener("click", () => {
    element("advanced").value = JSON.stringify(example,null,2);
    element("clear-marks").click();
    notice("Exercise positions loaded.");
  });
  container.append(demo);
}

function updateSavedToothField() {
  const active = operation() === "witness-check";
  const field = element("saved-tooth-field");
  field.hidden = !active;
  if (!active) return;
  const select = element("saved-tooth");
  const previous = select.value;
  const available = state.results.filter(item => item.operation === "tooth-ledger" && item.report.guidance);
  select.replaceChildren(option("", "Use the current line"), ...available.map(item => {
    const root = item.report.guidance.root;
    return option(item.id, item.report.captures[0].name + " · row " + root.row
      + " / columns " + root.left + "–" + root.right);
  }));
  if (available.some(item => item.id === previous)) select.value = previous;
}

function useSavedTooth(params) {
  const id = element("saved-tooth").value;
  if (!id) return;
  const item = state.results.find(result => result.id === id);
  const source = state.captures.find(capture => capture.id === item?.captures[0]);
  const tooth = item?.report.guidance;
  const current = state.current;
  if (!source || !tooth || tooth.grid[0] !== current.height || tooth.grid[1] !== current.width
      || Math.abs(source.measurement.mm_per_pixel/current.measurement.mm_per_pixel-1) > .005
      || source.measurement.orientation !== current.measurement.orientation) {
    throw new Error("Choose a section and witness with the same grid, pixel spacing and orientation.");
  }
  params.tooth = tooth;
}

function inputForMeasurement(save) {
  const selected = state.current;
  const tool = op();
  if (!selected) throw new Error("Choose a capture first.");
  const captures = [selected.id];
  if (tool.maximum === 2 && element("secondary")?.value) captures.push(element("secondary").value);
  if (tool.maximum > 2) captures.push(...Array.from(document.querySelectorAll(".timed-choice:checked")).map(item => item.value));
  if (captures.length < tool.minimum) throw new Error("Select at least " + tool.minimum + " captures.");
  const params = {};
  for (const input of document.querySelectorAll("[data-parameter]")) {
    if (!input.value) continue;
    params[input.dataset.parameter] = input.type === "number" ? Number(input.value) : input.value;
  }
  const custom = element("advanced").value.trim();
  if (custom || ["overlap","classify","scale"].includes(operation())) {
    const advanced = JSON.parse(custom || element("advanced").placeholder);
    if (!advanced || typeof advanced !== "object" || Array.isArray(advanced)) throw new Error("Advanced parameters must be a JSON object.");
    Object.assign(params, advanced);
  }
  if (state.points.length) {
    if (tool.drawing === "pair" && state.points.length !== 2) throw new Error("Mark two locations on the image.");
    if (tool.drawing === "line" && state.points.length < 2) throw new Error("Mark at least two profile points.");
    if (tool.drawing === "polygon" && state.points.length < 3) throw new Error("Mark at least three polygon vertices.");
    if (tool.drawing === "pair") params.markers = state.points;
    else if (tool.drawing === "point") [params.x,params.y] = state.points[0];
    else if (tool.drawing !== "none") params.points = state.points;
  }
  if (operation() === "witness-check") useSavedTooth(params);
  return { operation:operation(), captures, params, save };
}
function metrics(target, statistics) {
  const stats = make("div",undefined,"metrics");
  for (const [name,value] of Object.entries(statistics || {})) {
    const metric = make("div", undefined, "metric");
    metric.append(make("strong",valueLabel(value)), make("small",itemLabel(name)));
    stats.append(metric);
  }
  target.replaceChildren(stats);
}
function profileChart(item) {
  const values =  item.blue_trace_cue || item.reference_blue_trace_cue || item.luminance;
  if (!Array.isArray(values)) return null;
  const finite = values.filter(x => x !== null);
  if (!finite.length) return null;
  const canvas = make("canvas",undefined,"profile-chart");
  canvas.width = 360;
  canvas.height = 120;
  const draw = canvas.getContext("2d");
  const min = Math.min(...finite), max = Math.max(...finite);
  draw.strokeStyle = "#a9e5ae";
  draw.lineWidth = 1.7;
  draw.beginPath();
  let pen = false;
  for (const [index,value] of values.entries()) {
    if (value === null) {pen = false; continue;}
    const x = 8 + index / Math.max(1, values.length - 1) * 344;
    const y = 109 - (value - min) / Math.max(0.01,max - min) * 98;
    if (!pen) draw.moveTo(x,y);
    else draw.lineTo(x,y);
    pen = true;
  }
  draw.stroke();
  return canvas;
}
function reportData(target, report) {
  const result = [];
  if (report.legend) result.push(make("p",report.legend));
  if (report.decision?.reason) result.push(make("p",report.decision.reason));
  if (report.profile) {
    const profile = profileChart(report.profile);
    if (profile) result.push(profile);
  }
  for (const [key, rows] of Object.entries(report)) {
    if (key === "captures" || !Array.isArray(rows) || !rows.length || Array.isArray(rows[0]) || typeof rows[0] !== "object") continue;
    const detail = make("details",undefined,"data-block");
    const summary = make("summary",itemLabel(key) + " · " + rows.length);
    const content = make("div",undefined,"table-scroll");
    const table = make("table");
    const header = make("tr");
    const cols = Object.keys(rows[0]);
    header.append(...cols.map(name => make("th",itemLabel(name))));
    table.append(header);
    for (const row of rows.slice(0, 120)) {
      const tr = make("tr");
      tr.append(...cols.map(name => make("td",valueLabel(row[name]))));
      table.append(tr);
    }
    content.append(table);
    detail.append(summary,content);
    result.push(detail);
  }
  target.replaceChildren(...result);
}
async function measure(save) {
  const body = inputForMeasurement(save);
  notice(save ? "Saving finding…" : "Measuring…");
  element("save").disabled = element("preview").disabled = true;
  try {
    const response = await fetchJSON(surveyURL("measure"), json(body));
    const report = response.report;
    element("analysis-result").hidden = false;
    element("analysis-title").textContent = report.title;
    metrics(element("analysis-stats"), report.statistics);
    reportData(element("analysis-details"), report);
    notice(save ? "Finding saved." : "Measurement complete.");
    if (save) {
      await listFindings();
      await showFinding(response.id);
      showTab("results");
    }
  } finally {
    element("save").disabled = element("preview").disabled = !state.current;
  }
}
function showTab(key) {
  state.tab = key;
  for (const tab of tabs) {
    element(tab + "-panel").hidden = tab !== key;
    if (tab === key) element(tab + "-tab").setAttribute("aria-current", "page");
    else element(tab + "-tab").removeAttribute("aria-current");
  }
}
async function listFindings() {
  if (!state.survey) return;
  const data = await fetchJSON(surveyURL("results"));
  state.results = data.results;
  element("result-count").textContent = data.results.length || "";
  paintFindings();
  updateSavedToothField();
}
function paintFindings() {
  const choices = state.results.map(item => {
    const button = make("button",item.title + (item.review ? " · " + item.review.status : ""));
    button.setAttribute("aria-pressed", String(item.id === state.active?.id));
    button.addEventListener("click", () => showFinding(item.id).catch(err));
    return button;
  });
  element("saved-list").replaceChildren(...choices.length ? choices : [make("p","No findings have been saved.")]);
  element("exchange-items").replaceChildren(...state.results.map(item => {
    const label = make("label",item.title,"check");
    const checkbox = make("input");
    checkbox.type = "checkbox";
    checkbox.value = item.id;
    label.prepend(checkbox);
    return label;
  }));
}
async function showFinding(id) {
  const [data, layers] = await Promise.all([fetchJSON(resURL(id)),fetchJSON(resURL(id,"layers"))]);
  state.active = data;
  element("saved-detail").hidden = false;
  element("saved-title").textContent = data.report.title;
  element("saved-info").textContent = longDate(data.created_at) + " · " + data.report.unit + " · " + data.report.captures.map(cap => cap.name).join(", ");
  element("result-layer").replaceChildren(option("none","Measurements only"), ...layers.layers.map(layer => option(layer,itemLabel(layer))));
  if (layers.layers.includes(data.report.default_layer)) element("result-layer").value = data.report.default_layer;
  element("table-choice").replaceChildren(...data.tables.map(table => option(table,itemLabel(table))));
  element("eligible").textContent = data.review.eligibility.reason;
  element("verify-result").disabled = !data.review.eligibility.eligible;
  element("status-history").replaceChildren(...data.review.history.map(row => make("p",row.status + " · " + row.reviewer + " · " + longDate(row.recorded_at) + (row.note ? " · " + row.note : ""))));
  metrics(element("saved-stats"), data.report.statistics);
  reportData(element("saved-data"), data.report);
  updateEvidenceLinks();
  paintFindings();
  initOilPanel(data);
}
function updateEvidenceLinks() {
  const id = state.active?.id;
  if (!id) return;
  const layer = element("result-layer").value;
  const selected = {layer};
  element("saved-image").src = resURL(id,"view.png") + "?" + settings(selected);
  element("download-plate").href = resURL(id,"plate.png") + "?" + settings(selected);
  element("download-grid").href = resURL(id,"grid.csv");
  element("download-table").href = resURL(id,"table.csv") + "?" + settings({name:element("table-choice").value});
}
async function review(status) {
  const data = state.active;
  if (!data) return;
  const payload = {
    status, revision:data.review.decision?.revision || 0, reviewer:element("reviewer").value,
    note:element("review-note").value,
  };
  await fetchJSON(resURL(data.id,"review"),json(payload));
  await listFindings();
  await showFinding(data.id);
  notice("Inspection decision saved.");
}
async function saveBundle() {
  if (!state.survey) return;
  const ids = Array.from(element("exchange-items").querySelectorAll(":checked")).map(input => input.value);
  if (!ids.length) throw new Error("Mark the findings to include first.");
  const response = await fetch(surveyURL("exchange"), json({results:ids,include_captures:element("with-original").checked}));
  if (!response.ok) throw new Error((await response.json()).error);
  await saveDownload(response,"gearproof-evidence.zip");
}
async function saveDownload(response, name) {
  const anchor = make("a");
  const href = URL.createObjectURL(await response.blob());
  anchor.href = href;
  anchor.download = name;
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(href),3000);
}
const on = (id,event,handler) => element(id).addEventListener(event,handler);
const click = (id,action) => on(id,"click",() => Promise.resolve().then(action).catch(err));
const submit = (id,action) => on(id,"submit",ev => {ev.preventDefault(); Promise.resolve().then(action).catch(err);});
on("overlay","pointermove",ev => {
  const point = pointer(ev);
  if (point) element("cursor-position").textContent = "x " + point[0] + " · y " + point[1];
});
on("overlay","click",ev => pick(ev).catch(err));
on("capture-image","load",drawOverlay);
on("operation","change",() => {resetMarks(); updateFields();});
on("survey-select","change",ev => {if (ev.target.value) loadSurvey(ev.target.value).catch(err);});
on("view-style","change",() => paintView().catch(err));
on("palette","change",() => paintView().catch(err));
on("result-layer","change",updateEvidenceLinks);
on("table-choice","change",updateEvidenceLinks);
click("clear-marks",resetMarks);
click("open-demo",async () => {
  notice("Opening the surface plate…");
  const survey = await fetchJSON("/api/workspaces/demo",json({}));
  await listSurveys();
  await loadSurvey(survey.id);
  notice("Demo strip ready.");
});
click("new-survey",() => element("survey-dialog").showModal());
click("upload-capture",() => element("upload-dialog").showModal());
click("save-spot",() => element("spot-dialog").showModal());
for (const key of tabs) click(key + "-tab",() => showTab(key));
for (const button of document.querySelectorAll("[data-close]")) button.addEventListener("click",() => element(button.dataset.close).close());
click("preview",() => measure(false));
click("save",() => measure(true));
click("retake-result",() => review("retake"));
click("reproduce-result",async () => {
  if (!state.active) return;
  const data = await fetchJSON(resURL(state.active.id,"reproduce"),json({}));
  notice(data.match ? "The rerun matches the saved report and all measurement planes." : "One or more saved measurements differ from a rerun.", !data.match);
});
click("export-exchange",saveBundle);
click("export-field-sheet",async () => {
  if (!state.survey) return;
  const ids = Array.from(element("exchange-items").querySelectorAll(":checked")).map(input => input.value);
  if (!ids.length) throw new Error("Mark the findings to include first.");
  const response = await fetch(surveyURL("field-sheet.pdf"),json({results:ids}));
  if (!response.ok) throw new Error((await response.json()).error);
  await saveDownload(response,"gearproof-field-sheet.pdf");
});
on("oil-return-source","change",applyOilSourceMode);
on("oil-return-capture","change",() => loadOilReturnPreview().catch(error => oilNotice(error.message,true)));
on("oil-return-photo","change",() => loadOilReturnPreview().catch(error => oilNotice(error.message,true)));
on("oil-return-image","load",sizeOilCanvas);
on("oil-return-canvas","click",event => { const point = oilPointer(event); if (point) oilPick(point); });
on("oil-mark-bench","click",() => setOilActiveMark("bench"));
on("oil-mark-supply","click",() => setOilActiveMark("supply"));
for (const id of ["oil-bench-x","oil-bench-y","oil-supply-x","oil-supply-y"]) on(id,"input",drawOilOverlay);
click("oil-verify-run",runOilVerify);
click("open-oil-demo",openOilDemo);
submit("batch-form",async () => {
  if (!state.survey) throw new Error("Open the target survey first.");
  const form = element("batch-form");
  const data = await fetchJSON(surveyURL("intake/preview"),{method:"POST",body:new FormData(form)});
  state.batch = {survey:state.survey.id, file:form.elements.bundle.files[0], checksum:data.checksum};
  element("batch-verification").replaceChildren(
    make("p",data.title + " · " + data.count + " capture(s)"),
    ...data.captures.map(item => make("p",item.name + " · " + item.measured_pixels + " measured pixels"))
  );
  element("batch-commit").disabled = false;
});
click("batch-commit",async () => {
  const form = element("batch-form");
  const batch = state.batch;
  if (!state.survey || !batch || batch.survey !== state.survey.id || batch.file !== form.elements.bundle.files[0]) {
    throw new Error("Preview the selected capture archive in this survey first.");
  }
  const body = new FormData(form);
  body.set("checksum",batch.checksum);
  const data = await fetchJSON(surveyURL("intake/commit"),{method:"POST",body});
  await loadSurvey(state.survey.id);
  element("batch-commit").disabled = true;
  notice(data.previously_imported ? "This capture archive was previously imported." : "Capture archive imported.");
});
submit("survey-form",async () => {
  const form = element("survey-form");
  const survey = await fetchJSON("/api/workspaces",json(Object.fromEntries(new FormData(form))));
  element("survey-dialog").close();
  form.reset();
  await listSurveys();
  await loadSurvey(survey.id);
});
submit("upload-form",async () => {
  if (!state.survey) return;
  const form = element("upload-form");
  const item = await fetchJSON(surveyURL("captures"),{method:"POST",body:new FormData(form)});
  element("upload-dialog").close();
  form.reset();
  await listSurveys();
  await loadSurvey(state.survey.id,item.id);
  notice("Capture saved.");
});
submit("spot-form",async () => {
  if (!state.current || !state.pixel) return;
  const form = element("spot-form");
  const body = Object.fromEntries(new FormData(form));
  [body.x,body.y] = state.pixel;
  await fetchJSON(capURL(state.current.id,"spots"),json(body));
  element("spot-dialog").close();
  form.reset();
  await listSpots();
});
submit("review-form",() => review("verified"));
submit("check-exchange",async () => {
  const form = element("check-exchange");
  const response = await fetchJSON("/api/exchange/verify",{method:"POST",body:new FormData(form)});
  element("restore-exchange").hidden = !response.originals.every(item => item.original_included);
  element("exchange-verification").replaceChildren(
    make("p",response.survey + " · " + response.results.length + " findings · all declared checksums verified."),
    ...response.originals.map(item => make("p",item.name + " · " + (item.original_included ? "Original plane checked" : "Reference only")))
  );
});
click("restore-exchange",async () => {
  const form = element("check-exchange");
  const data = await fetchJSON("/api/exchange/restore",{method:"POST",body:new FormData(form)});
  await listSurveys();
  await loadSurvey(data.survey.id);
  notice("Restored " + data.results + " findings for independent review.");
});
/* ---------------- Oil distribution order (分油单) ---------------- */
const oil = { activeMark: "bench", source: "capture", objectURL: null, order: null };

function oilNotice(text, error = false) {
  const node = element("oil-verify-notice");
  node.textContent = text;
  node.classList.toggle("error", error);
}
function oilCoord(id) {
  const value = Number(element(id).value);
  return Number.isFinite(value) ? value : null;
}
function oilCard(title, value, sub) {
  const card = make("div", undefined, "oil-card");
  card.append(make("strong", value), make("small", title + (sub ? " · " + sub : "")));
  return card;
}
function renderOilSummary(report) {
  const decision = report.decision || {};
  const stats = report.statistics || {};
  const promised = (decision.promised_sides || []).map(side => oilSideText[side] || side).join(" / ");
  const target = decision.target_oil ?? stats.target_oil ?? 0.25;
  const worst = stats.worst_promised_oil ?? decision.guarantees?.[decision.promised_sides?.[0]]?.worst_amount;
  const cards = [
    oilCard("Locked tongue x · 锁定实位", Number(decision.lock_x ?? "—").toFixed(2), "range 0.20–0.80"),
    oilCard("Promised branch · 承诺支路", promised || "—", "target " + target + " units"),
    oilCard("Worst promised oil · 全压力最坏", worst === undefined ? "—" : Number(worst).toFixed(4), "P min 0.85"),
    oilCard("Original grids L/R/B", [stats.left_grids, stats.right_grids, stats.bypass_grids].join(" / "), "1 grid = 0.01"),
    oilCard("Joint adoption · 联立采用", "x " + stats.joint_tongue_x + " · P " + stats.pressure_factor_P, "one x, one P"),
    oilCard("Both guaranteed · 两边都保", decision.both_guaranteed ? "Yes" : "No — single lock", "full envelope"),
  ];
  const rationale = make("div", decision.rationale_zh || report.commitment?.rationale_zh || "", "oil-rationale");
  const target2 = element("oil-order-summary");
  target2.replaceChildren(...cards, rationale);
}
function initOilPanel(data) {
  const panel = element("oil-order-panel");
  const isOil = data.operation === "oil-distribution-order" && data.report?.order_kind === "oil-distribution-order";
  panel.hidden = !isOil;
  if (!isOil) return;
  oil.order = data;
  renderOilSummary(data.report);
  element("oil-sheet-link").href = resURL(data.id, "oil-sheet.png");
  const select = element("oil-return-capture");
  select.replaceChildren(option("", "Choose an imported return photo…"),
    ...state.captures.map(item => option(item.id, item.measurement.name + " · " + item.width + "×" + item.height)));
  const marks = data.report.geometry?.marks || {};
  element("oil-bench-x").value = marks.bench?.point?.[0] ?? 21;
  element("oil-bench-y").value = marks.bench?.point?.[1] ?? 86;
  element("oil-supply-x").value = marks.supply?.point?.[0] ?? 138;
  element("oil-supply-y").value = marks.supply?.point?.[1] ?? 86;
  if (!element("oil-reviewer").value) element("oil-reviewer").value = element("reviewer").value || "";
  element("oil-verify-result").replaceChildren();
  oilNotice("");
  setOilActiveMark("bench");
  applyOilSourceMode();
  loadOilHistory(data.id);
}
function setOilActiveMark(key) {
  oil.activeMark = key;
  element("oil-mark-bench").classList.toggle("active", key === "bench");
  element("oil-mark-supply").classList.toggle("active", key === "supply");
  drawOilOverlay();
}
function applyOilSourceMode() {
  oil.source = element("oil-return-source").value;
  element("oil-capture-choice").hidden = oil.source !== "capture";
  element("oil-upload-choice").hidden = oil.source !== "upload";
  loadOilReturnPreview().catch(err => oilNotice(err.message, true));
}
async function loadOilReturnPreview() {
  const img = element("oil-return-image");
  const hint = element("oil-viewer-hint");
  if (oil.source === "upload") {
    const file = element("oil-return-photo").files[0];
    if (!file) {
      img.removeAttribute("src");
      element("oil-return-canvas").width = 0; element("oil-return-canvas").height = 0;
      drawOilOverlay();
      hint.textContent = "Choose a return photo to read its three rulers.";
      return;
    }
    if (oil.objectURL) URL.revokeObjectURL(oil.objectURL);
    oil.objectURL = URL.createObjectURL(file);
    img.src = oil.objectURL;
    hint.textContent = "Local preview · " + file.name + " — click the bench and supply marks.";
    return;
  }
  const cid = element("oil-return-capture").value;
  if (!cid) {
    img.removeAttribute("src");
    element("oil-return-canvas").width = 0; element("oil-return-canvas").height = 0;
    drawOilOverlay();
    hint.textContent = "Choose an imported return photo to read its three rulers.";
    return;
  }
  const item = state.captures.find(capture => capture.id === cid);
  const response = await fetch(capURL(cid, "view.png") + "?view=original");
  if (!response.ok) throw new Error("The return photo could not be displayed.");
  const blob = await response.blob();
  if (oil.objectURL) URL.revokeObjectURL(oil.objectURL);
  oil.objectURL = URL.createObjectURL(blob);
  img.src = oil.objectURL;
  hint.textContent = (item?.measurement.name || cid) + " · " + (item ? item.width + "×" + item.height : "") +
    " — click the two identity marks (coordinates prefilled from the order).";
}
function sizeOilCanvas() {
  const img = element("oil-return-image");
  const canvas = element("oil-return-canvas");
  if (img.naturalWidth && img.naturalHeight) {
    canvas.width = img.naturalWidth;
    canvas.height = img.naturalHeight;
  }
  drawOilOverlay();
}
function drawOilOverlay() {
  const canvas = element("oil-return-canvas");
  const img = element("oil-return-image");
  if (!canvas.width || !img.naturalWidth) return;
  const context = canvas.getContext("2d");
  context.clearRect(0, 0, canvas.width, canvas.height);
  const geometry = oil.order?.report?.geometry;
  if (geometry) {
    const colours = { left: "#7fd0ff", right: "#ffd479", bypass: "#b6f0a8" };
    context.lineWidth = Math.max(1, canvas.width / 158);
    context.font = Math.max(7, canvas.width / 22) + "px sans-serif";
    for (const spec of geometry.rulers || []) {
      const y = spec.row;
      context.strokeStyle = colours[spec.key] || "#ffffff";
      context.beginPath();
      context.moveTo(spec.zero[0], y + 0.5);
      context.lineTo(spec.col_end, y + 0.5);
      context.stroke();
      context.fillStyle = colours[spec.key] || "#ffffff";
      context.fillText(spec.key, spec.col_end - 26, y - 2);
    }
  }
  const marks = [
    ["bench", Number(element("oil-bench-x").value), Number(element("oil-bench-y").value), "#44609e"],
    ["supply", Number(element("oil-supply-x").value), Number(element("oil-supply-y").value), "#e29e28"],
  ];
  for (const [key, x, y, colour] of marks) {
    if (!Number.isFinite(x) || !Number.isFinite(y)) continue;
    context.strokeStyle = colour;
    context.lineWidth = Math.max(1.5, canvas.width / 120);
    context.beginPath();
    context.arc(x, y, Math.max(3, canvas.width / 40), 0, Math.PI * 2);
    context.stroke();
    context.fillStyle = colour;
    context.beginPath();
    context.arc(x, y, Math.max(1.5, canvas.width / 90), 0, Math.PI * 2);
    context.fill();
    if (oil.activeMark === key) {
      context.strokeStyle = "#ffffff";
      context.beginPath();
      context.arc(x, y, Math.max(5, canvas.width / 26), 0, Math.PI * 2);
      context.stroke();
    }
  }
}
function oilPointer(event) {
  const canvas = element("oil-return-canvas");
  const img = element("oil-return-image");
  const bounds = canvas.getBoundingClientRect();
  if (!bounds.width || !img.naturalWidth) return null;
  const x = Math.max(0, Math.min(img.naturalWidth - 1, Math.floor((event.clientX - bounds.left) * img.naturalWidth / bounds.width)));
  const y = Math.max(0, Math.min(img.naturalHeight - 1, Math.floor((event.clientY - bounds.top) * img.naturalHeight / bounds.height)));
  return [x, y];
}
function oilPick(point) {
  const key = oil.activeMark;
  element("oil-" + key + "-x").value = point[0];
  element("oil-" + key + "-y").value = point[1];
  drawOilOverlay();
  setOilActiveMark(key === "bench" ? "supply" : "bench");
}
function oilTable(columns, rows) {
  const table = make("table", undefined, "oil-check-table");
  const head = make("tr");
  for (const col of columns) head.append(make("th", col.title));
  table.append(head);
  for (const row of rows.slice(0, 60)) {
    const tr = make("tr");
    for (const col of columns) {
      const cell = make("td");
      const value = col.render ? col.render(row) : row[col.key];
      if (value instanceof Node) cell.append(value);
      else cell.textContent = value === null || value === undefined ? "—" : String(value);
      if (col.className) cell.className = col.className(row);
      tr.append(cell);
    }
    table.append(tr);
  }
  return table;
}
function verdictBadge(status) {
  const badge = make("span", oilStatusText[status] || status, "oil-badge " + status);
  return badge;
}
function renderOilVerdict(verdict, record) {
  const target = element("oil-verify-result");
  target.replaceChildren();
  const box = make("div", undefined, "oil-verdict " + verdict.status);
  box.append(verdictBadge(verdict.status), make("p", verdict.headline, "oil-headline"));
  if (verdict.pending_reasons?.length) box.append(make("p", "待补原因：" + verdict.pending_reasons.join("；"), "oil-warn"));
  if (verdict.rejection_reasons?.length) box.append(make("p", "退回项：" + verdict.rejection_reasons.join("；"), "oil-bad"));

  const marks = verdict.checks?.marks || {};
  if (Object.keys(marks).length) {
    box.append(make("h4", "两标 RGB 核对（原始照片实标）"));
    box.append(oilTable([
      { title: "Mark", key: "label" },
      { title: "Clicked", render: row => row.used_point.join(",") },
      { title: "Original RGB", render: row => (row.reference?.centre_rgb || row.reference?.median_rgb || []).join("/") },
      { title: "This photo RGB", render: row => (row.current?.centre_rgb || row.current?.median_rgb || []).join("/") },
      { title: "ΔE / maxCh", render: row => `${row.comparison.euclidean ?? "—"} / ${row.comparison.max_channel ?? "—"}` },
      { title: "Result", className: row => row.comparison.match ? "oil-ok" : "oil-bad",
        render: row => row.comparison.match ? "match" : "MISMATCH" },
    ], Object.values(marks)));
  }

  const rulers = verdict.checks?.rulers || [];
  if (rulers.length) {
    box.append(make("h4", "三条尺本次重读（实际红段与空格）"));
    box.append(oilTable([
      { title: "Ruler", key: "label" },
      { title: "Row", key: "row" },
      { title: "Red grids", key: "grids" },
      { title: "Oil", key: "recorded_oil" },
      { title: "Half-grid interval", render: row => `[${row.amount_interval?.[0]}, ${row.amount_interval?.[1]}]` },
      { title: "First empty col", render: row => row.first_empty?.col ?? "—" },
      { title: "First empty signal", render: row => row.first_empty?.signal ?? "—" },
      { title: "Read", className: row => row.determinate ? "oil-ok" : "oil-warn",
        render: row => row.determinate ? "determinate" : (row.problem || "indeterminate") },
    ], rulers));
  }

  const joint = verdict.checks?.joint;
  if (joint) {
    const fit = joint.fit;
    const region = joint.compatible || {};
    box.append(make("h4", "三尺联立（同一 x、同一 P）"));
    box.append(make("p",
      `Compatible x ∈ [${region.x_range?.[0] ?? "—"}, ${region.x_range?.[1] ?? "—"}], ` +
      `P ∈ [${region.p_range?.[0] ?? "—"}, ${region.p_range?.[1] ?? "—"}]; ` +
      (fit ? `joint fit x=${fit.x}, P=${fit.P}, residual cost=${fit.cost}. ` : "") +
      (region.feasible ? "single reality exists." : "NO shared (x, P) — evidence conflict."),
      region.feasible ? "oil-ok" : "oil-bad"));
    const commitment = verdict.checks?.commitment || {};
    if (Object.keys(commitment).length) {
      box.append(oilTable([
        { title: "Promised branch", key: "side_zh" },
        { title: "Target", key: "target_oil" },
        { title: "Recorded oil", key: "recorded_oil" },
        { title: "Worst compatible", key: "worst_compatible_model_amount" },
        { title: "Every reality meets", className: row => row.meets_commitment_for_every_compatible_reality ? "oil-ok" : "oil-bad",
          render: row => row.meets_commitment_for_every_compatible_reality ? "YES" : "NO" },
      ], Object.values(commitment)));
    }
    const position = verdict.checks?.installed_position;
    if (position) {
      box.append(make("p",
        `Order lock x=${position.order_lock_x}；this photo actual x≈${position.actual_x_fit ?? "—"}, ` +
        `P≈${position.actual_P_fit ?? "—"}（现场允许在 ${position.allowed_x_range?.[0]}–${position.allowed_x_range?.[1]} 内换舌位，` +
        `本次实况只由本次照片读出）。`, "oil-viewer-hint"));
    }
  }
  if (record?.reviewer) {
    box.append(make("p", `Recorded by ${record.reviewer} · ${longDate(record.created_at || verdict.analyzed_at)}`, "oil-viewer-hint"));
  }
  target.append(box);
}
async function runOilVerify() {
  if (!state.active || state.active.operation !== "oil-distribution-order") return;
  const reviewer = element("oil-reviewer").value.trim() || element("reviewer").value.trim();
  if (!reviewer) {
    oilNotice("Enter inspector initials before recording the verification.", true);
    element("oil-reviewer").focus();
    return;
  }
  const bench = [oilCoord("oil-bench-x"), oilCoord("oil-bench-y")];
  const supply = [oilCoord("oil-supply-x"), oilCoord("oil-supply-y")];
  if (bench.some(v => v === null) || supply.some(v => v === null)) {
    oilNotice("Set both mark coordinates (click the marks or type integers).", true);
    return;
  }
  const note = element("oil-note").value;
  const button = element("oil-verify-run");
  button.disabled = true;
  oilNotice("Re-reading this return photo and checking marks / three rulers / commitment…");
  try {
    let payloadData;
    if (oil.source === "upload") {
      const file = element("oil-return-photo").files[0];
      if (!file) throw new Error("Choose the return photo file first.");
      const form = new FormData();
      form.append("photo", file);
      const support = element("oil-return-support").files[0];
      if (support) form.append("support", support);
      form.append("reviewer", reviewer);
      form.append("note", note);
      form.append("bench_point", JSON.stringify(bench));
      form.append("supply_point", JSON.stringify(supply));
      const response = await fetch(resURL(state.active.id, "oil-verify"), { method: "POST", body: form });
      payloadData = await response.json();
      if (!response.ok) throw new Error(payloadData.error || "The verification request failed.");
    } else {
      const captureId = element("oil-return-capture").value;
      if (!captureId) throw new Error("Choose an imported return capture first (or switch to upload).");
      payloadData = await fetchJSON(resURL(state.active.id, "oil-verify"),
        json({ capture_id: captureId, reviewer, note, bench_point: bench, supply_point: supply }));
    }
    renderOilVerdict(payloadData.verdict, payloadData.verification);
    oilNotice(payloadData.verdict.status_zh + "：" + payloadData.verdict.headline,
      payloadData.verdict.status !== "signed");
    await loadOilHistory(state.active.id);
  } catch (error) {
    oilNotice(error.message, true);
  } finally {
    button.disabled = false;
  }
}
async function loadOilHistory(resultId) {
  const host = element("oil-verify-history");
  host.replaceChildren();
  try {
    const data = await fetchJSON(resURL(resultId, "oil-verifications"));
    if (!data.verifications.length) {
      host.append(make("p", "No return verification recorded for this order yet.", "oil-viewer-hint"));
      return;
    }
    for (const record of data.verifications) {
      const item = make("button", undefined, "oil-history-item");
      item.type = "button";
      const head = make("div", undefined, "oil-hist-head");
      head.append(verdictBadge(record.status),
        make("strong", record.reviewer || "—"),
        make("small", longDate(record.created_at)));
      const detail = make("small", (record.note ? record.note + " · " : "") +
        (record.verdict?.headline || ""));
      item.append(head, detail);
      item.addEventListener("click", () => {
        host.querySelectorAll(".oil-history-item").forEach(node => node.setAttribute("aria-pressed", "false"));
        item.setAttribute("aria-pressed", "true");
        renderOilVerdict(record.verdict, record);
        element("oil-verify-result").scrollIntoView({ behavior: "smooth", block: "nearest" });
      });
      host.append(item);
    }
  } catch (error) {
    host.append(make("p", "History could not be loaded: " + error.message, "oil-bad"));
  }
}
async function openOilDemo() {
  notice("Opening the GP-158 oil bench…");
  const survey = await fetchJSON("/api/workspaces/oil-demo", json({}));
  await listSurveys();
  await loadSurvey(survey.id);
  notice("GP-158 oil bench ready: select “分油单 · Three-ruler oil order” in Contact witness and Save finding.");
}

async function boot() {
  const toolData = await fetchJSON("/api/tools");
  setTools(toolData.tools);
  updateFields();
  await listSurveys();
  let recent = null;
  try { recent = JSON.parse(localStorage.getItem("gearproof-last")); } catch {}
  if (recent?.survey && state.workspaces.some(item => item.id === recent.survey)) await loadSurvey(recent.survey,recent.capture);
}
boot().catch(err);