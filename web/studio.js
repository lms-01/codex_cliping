"use strict";

const byId = id => document.getElementById(id);
const video = byId("video");
const vertical = byId("vertical");
const portrait = byId("portrait");
const previewParent = portrait.parentElement;
const expandPreview = byId("expand-preview");
const previewDialog = byId("preview-dialog");
const previewPlay = byId("preview-play");
const previewScrub = byId("preview-scrub");
const previewSize = byId("preview-size");
const captionPreview = byId("caption-preview");
const captionAnchor = byId("caption-anchor");
const captionGenerator = byId("caption-generator");
const form = {
  start: byId("clip-in"), end: byId("clip-out"), crop: byId("crop"),
  font: byId("font"), size: byId("size"), color: byId("color"),
  outline: byId("outline"), outline_color: byId("outline-color"), position: byId("position"),
  x: byId("caption-x"), y: byId("caption-y"),
};
const styleFields = ["font", "size", "color", "outline", "outline_color"];
const positionFields = ["position", "x", "y"];
const positions = { top: 16, middle: 50, bottom: 84 };
const clipControls = [form.start, form.end, form.crop, byId("add-cue"), byId("import-srt")];
const exportButton = byId("export");
const downloads = new Map();
const rendering = new Set();
const generating = new Set();
let project;
let clip;
let view = 0;
let noticeTimer;
let uploadBusy = false;
let stopAt = null;

function saved(key, fallback) {
  try { return JSON.parse(localStorage.getItem(key)) ?? fallback; }
  catch { return fallback; }
}

function store(key, value) {
  try { localStorage.setItem(key, JSON.stringify(value)); }
  catch { showNotice("Your browser could not save these edits locally."); }
}

const preset = saved("clip-studio-style", {});
for (const key of [...styleFields, "position"]) {
  if (preset[key] !== undefined) form[key].value = preset[key];
}
captionGenerator.checked = saved("clip-studio-auto-captions", true);

function captionStyle() {
  return Object.fromEntries([...styleFields, ...positionFields].map(key => [
    key, form[key].type === "number" ? form[key].valueAsNumber : form[key].value,
  ]));
}

function time(seconds) {
  const ticks = Math.max(0, Math.floor((seconds || 0) * 10));
  const minutes = Math.floor(ticks / 600).toString().padStart(2, "0");
  return minutes + ":" + String(Math.floor(ticks / 10) % 60).padStart(2, "0") + "." + ticks % 10;
}

function el(tag, name, content) {
  const node = document.createElement(tag);
  if (name) node.className = name;
  if (content !== undefined) node.textContent = content;
  return node;
}

function status(message, percent) {
  byId("status").textContent = message;
  const meter = byId("progress");
  meter.hidden = percent === undefined;
  if (!meter.hidden) meter.value = percent;
}

function showNotice(message) {
  const node = byId("notice");
  clearTimeout(noticeTimer);
  node.textContent = message;
  node.hidden = false;
  noticeTimer = setTimeout(() => { node.hidden = true; }, 7000);
}

async function api(path, options) {
  const response = await fetch(path, options);
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.error || "The studio could not complete that request.");
  }
  return response.json();
}

async function jobResult(endpoint, job) {
  let result;
  do {
    await new Promise(resolve => setTimeout(resolve, 800));
    result = await api(endpoint + "/" + job);
  } while (result.status === "processing");
  if (result.status !== "ready") throw new Error(result.message);
  return result;
}

function path(id = project.id) {
  return "/api/projects/" + id;
}

async function library(selected) {
  const list = await api("/api/projects");
  const select = byId("projects");
  const previous = selected ?? select.value;
  select.replaceChildren(new Option("Untitled project", ""));
  for (const item of list) select.add(new Option(item.name, item.id));
  if (list.some(item => item.id === previous)) select.value = previous;
  return list;
}

function setMedia(record) {
  video.pause();
  vertical.pause();
  for (const element of [video, vertical]) {
    if (record) element.src = path(record.id) + "/source";
    else {
      element.removeAttribute("src");
      element.load();
    }
    element.hidden = !record;
  }
  byId("poster").hidden = Boolean(record);
  byId("empty-monitor").hidden = Boolean(record);
  byId("empty-vertical").hidden = Boolean(record);
  byId("play").disabled = !record;
  byId("scrub").disabled = !record;
  byId("scrub").max = record?.duration || 1;
  byId("scrub").value = 0;
  byId("duration").textContent = time(record?.duration);
  byId("clock").textContent = time(0);
  byId("crop-frame").hidden = !record;
  byId("playhead").hidden = !record;
  stopAt = null;
}

function drawProjects(record) {
  project = record;
  clip = undefined;
  const ready = record?.status === "ready";
  byId("source-name").textContent = record?.name || "No source";
  byId("source-name").title = record?.name || "";
  byId("help").textContent = record?.warning || "Your recordings and exports stay on this computer.";
  setMedia(ready ? record : null);
  drawWave();
  selectClip(ready ? record.clips[0] : undefined);
}

async function openProject(id) {
  const current = ++view;
  drawProjects();
  store("clip-studio-project", id);
  if (!id) {
    status("Ready to import");
    return;
  }
  status("Opening recording", 0);
  try {
    let result = await api(path(id));
    while (current === view && ["processing", "queued"].includes(result.status)) {
      byId("source-name").textContent = result.name;
      status(result.message, result.progress);
      await new Promise(resolve => setTimeout(resolve, 800));
      if (current !== view) return;
      result = await api(path(id));
    }
    if (current !== view) return;
    drawProjects(result);
    status(result.status === "ready" ? "Clips ready" : "Analysis failed");
    if (result.status === "error") showNotice(result.message);
    if (result.warning) showNotice(result.warning);
  } catch (error) {
    if (current === view) {
      status("Recording unavailable");
      showNotice(error.message);
    }
  }
}

function upload(file) {
  if (!file || uploadBusy) return;
  if (!/\.(mp4|mov|mkv|webm|avi|m4v|ts|flv)$/i.test(file.name) || !file.size || file.size > 30 * 1024 ** 3) {
    showNotice("Choose an MP4, MOV, MKV, WebM, AVI, M4V, TS, or FLV recording under 30 GB.");
    return;
  }
  uploadBusy = true;
  ++view;
  drawProjects();
  byId("projects").disabled = true;
  document.querySelectorAll("[data-upload]").forEach(button => { button.disabled = true; });
  status("Importing recording", 0);
  const xhr = new XMLHttpRequest();
  xhr.open("POST", "/api/projects?name=" + encodeURIComponent(file.name) +
    "&captions=" + (captionGenerator.checked ? "on" : "off"));
  xhr.setRequestHeader("X-Clip-Studio", "1");
  xhr.responseType = "json";
  xhr.upload.onprogress = event => {
    if (event.lengthComputable) status("Importing recording", (event.loaded / event.total) * 100);
  };
  xhr.onloadend = async () => {
    uploadBusy = false;
    byId("projects").disabled = false;
    document.querySelectorAll("[data-upload]").forEach(button => { button.disabled = false; });
    if (xhr.status === 202) {
      const id = xhr.response.id;
      try { await library(id); } catch (error) { showNotice(error.message); }
      openProject(id);
    } else {
      status("Import failed");
      showNotice(xhr.response?.error || "The recording could not be uploaded.");
    }
  };
  xhr.send(file);
}

function editKey(selected = clip) { return project.id + "-" + selected.id; }

function saveEdit(selected = clip, key = selected && editKey(selected)) {
  if (!selected) return;
  store("clip-studio-edit-" + key, {
    start: selected.start, end: selected.end, crop: selected.crop, captions: selected.captions,
    placement: selected.placement, generated: selected.generated,
  });
}

function visibleCues() {
  return clip?.captions.filter(cue => captionGenerator.checked || !cue.automatic) || [];
}

async function ensureCaptions() {
  if (!captionGenerator.checked || !clip || clip.generated || (project.auto_captions !== false && !project.warning)) return;
  const key = editKey();
  if (generating.has(key)) return;
  const selected = clip;
  const endpoint = path();
  const { start, end } = selected;
  generating.add(key);
  drawCues();
  try {
    const { job } = await api(endpoint + "/captions", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Clip-Studio": "1" },
      body: JSON.stringify({ start, end }),
    });
    const result = await jobResult(endpoint, job);
    const active = clip && key === editKey();
    const target = active ? clip : { ...selected, ...saved("clip-studio-edit-" + key, {}) };
    if (target.start !== start || target.end !== end) return;
    target.generated = true;
    target.captions.push(...result.captions.map(cue => ({ ...cue, automatic: true })));
    target.captions.sort((a, b) => a.start - b.start);
    saveEdit(target, key);
    downloads.delete(key);
  } catch (error) { showNotice(error.message); }
  finally {
    generating.delete(key);
    if (clip && key === editKey()) {
      drawCues();
      drawCaptionTrack();
      updateFrame();
      syncExport();
    }
  }
}

function drawClips() {
  const list = byId("clip-list");
  const clips = project?.clips || [];
  byId("clip-count").textContent = clips.length + (clips.length === 1 ? " clip" : " clips");
  byId("empty-bin").hidden = Boolean(clips.length);
  list.replaceChildren();
  for (const item of clips) {
    const button = el("button", "clip");
    button.type = "button";
    button.setAttribute("aria-pressed", String(item.id === clip?.id));
    const thumbnail = el("img");
    thumbnail.src = path() + "/clip-" + item.id + ".jpg";
    thumbnail.alt = "";
    const text = el("span");
    const edited = item.id === clip?.id ? clip : saved("clip-studio-edit-" + editKey(item), item);
    text.append(el("strong", "", item.title), el("small", "", time(edited.start) + " · " + Math.round(edited.end - edited.start) + "s"));
    button.append(thumbnail, text);
    button.addEventListener("click", () => {
      selectClip(item);
      list.children[item.id - 1]?.focus();
    });
    list.append(button);
  }
}

function selectClip(item) {
  stopAt = null;
  video.pause();
  clip = item ? structuredClone(item) : undefined;
  if (clip) {
    const originalCues = clip.captions;
    Object.assign(clip, saved("clip-studio-edit-" + editKey(item), {}));
    for (const cue of clip.captions) {
      cue.automatic ??= originalCues.some(original =>
        original.start === cue.start && original.end === cue.end && original.text === cue.text);
    }
  }
  for (const input of clipControls) input.disabled = !clip;
  expandPreview.disabled = !clip;
  form.start.value = clip?.start ?? "";
  form.end.value = clip?.end ?? "";
  form.start.max = form.end.max = project?.duration || 0;
  form.crop.value = clip?.crop ?? 50;
  form.position.value = clip?.placement?.position || preset.position || "bottom";
  form.x.value = clip?.placement?.x ?? 50;
  form.y.value = clip?.placement?.y ?? positions[form.position.value] ?? 84;
  byId("selection").textContent = clip ? "Clip " + String(clip.id).padStart(2, "0") : "No clip selected";
  byId("output-title").textContent = clip?.title || "No clip selected";
  drawClips();
  drawCues();
  drawCaptionTrack();
  drawCrop();
  updateFrame();
  syncExport();
  if (clip && video.readyState >= 1) seek(clip.start);
  ensureCaptions();
}

function syncExport() {
  const key = clip ? editKey() : "";
  exportButton.disabled = !clip || rendering.has(key);
  exportButton.textContent = rendering.has(key) ? "Rendering…" : "Export MP4";
  const download = byId("download");
  download.hidden = !downloads.has(key);
  if (!download.hidden) download.href = downloads.get(key);
}

function updateEdit() {
  if (clip) downloads.delete(editKey());
  saveEdit();
  drawCaptionTrack();
  drawCrop();
  updateFrame();
  syncExport();
}

function seek(value) {
  if (!project?.duration || video.readyState < 1) return;
  video.currentTime = Math.min(project.duration, Math.max(0, value));
  if (vertical.readyState >= 1) vertical.currentTime = video.currentTime;
  updateFrame();
}

function updateFrame() {
  const position = video.currentTime || 0;
  byId("clock").textContent = time(position);
  byId("scrub").value = position;
  if (project?.duration) byId("playhead").style.left = 100 * position / project.duration + "%";
  if (previewDialog.open && clip) {
    const duration = clip.end - clip.start;
    const elapsed = Math.min(duration, Math.max(0, position - clip.start));
    previewScrub.max = duration;
    previewScrub.value = elapsed;
    byId("preview-clock").textContent = time(elapsed) + " / " + time(duration);
  }
  const active = visibleCues().filter(cue => cue.start <= position && cue.end > position && cue.text);
  captionPreview.replaceChildren();
  for (const [index, cue] of active.entries()) {
    if (index) captionPreview.append("\n");
    const chars = Array.from(cue.text);
    let cursor = 0;
    for (const mark of cue.highlights || []) {
      captionPreview.append(chars.slice(cursor, mark.start).join(""));
      const span = el("span", "", chars.slice(mark.start, mark.end).join(""));
      span.style.color = mark.color;
      captionPreview.append(span);
      cursor = mark.end;
    }
    captionPreview.append(chars.slice(cursor).join(""));
  }
}

function drawCrop() {
  const crop = Number(form.crop.value);
  byId("crop-value").textContent = crop + "%";
  vertical.style.objectPosition = crop + "% 50%";
  const style = captionStyle();
  const usePricedown = style.font === "Pricedown Black";
  captionPreview.style.fontFamily = usePricedown ? '"Clip Studio Pricedown", Impact, sans-serif' : '"' + style.font + '", sans-serif';
  captionPreview.style.fontWeight = usePricedown ? "normal" : "bold";
  captionPreview.style.fontSize = ((style.size || 56) / 10.8) + "cqw";
  captionPreview.style.color = style.color;
  captionPreview.style.webkitTextStroke = (2 * (style.outline || 0) / 10.8) + "cqw " + style.outline_color;
  captionPreview.style.paintOrder = "stroke fill";
  captionPreview.dataset.position = style.position;
  captionPreview.dataset.movable = Boolean(clip);
  const custom = style.position === "custom";
  for (const node of [captionPreview, captionAnchor]) {
    node.style.left = custom ? style.x + "%" : "";
    node.style.top = custom ? style.y + "%" : "";
  }
  captionAnchor.hidden = !custom || !clip;
  byId("caption-x-label").hidden = byId("caption-y-label").hidden = !custom;
  if (!video.videoWidth) return;
  const stage = byId("stage");
  const scale = Math.min(stage.clientWidth / video.videoWidth, stage.clientHeight / video.videoHeight);
  const width = video.videoWidth * scale;
  const height = video.videoHeight * scale;
  const cropWidth = Math.min(width, height * 9 / 16);
  const cropHeight = Math.min(height, width * 16 / 9);
  const frame = byId("crop-frame");
  frame.style.width = cropWidth + "px";
  frame.style.height = cropHeight + "px";
  frame.style.left = (stage.clientWidth - width) / 2 + (width - cropWidth) * crop / 100 + "px";
  frame.style.top = (stage.clientHeight - cropHeight) / 2 + (height - cropHeight) / 2 + "px";
}

function drawWave() {
  const wave = byId("wave");
  const ruler = byId("ruler");
  const track = byId("timeline-source");
  wave.replaceChildren();
  ruler.replaceChildren();
  track.replaceChildren();
  if (project?.status !== "ready") return;
  for (let tick = 0; tick < 6; tick++) ruler.append(el("span", "", time(project.duration * tick / 5)));
  const samples = project.wave.map(level => {
    const bar = el("i");
    bar.style.height = (8 + level * 92) + "%";
    return bar;
  });
  wave.append(...samples);
  const clips = [...project.clips].sort((a, b) => a.start - b.start);
  for (let index = 0; index < 8; index++) {
    const item = clips[Math.min(clips.length - 1, Math.floor(index * clips.length / 8))];
    const thumb = el("img", "dim");
    thumb.src = path() + "/clip-" + item.id + ".jpg";
    thumb.alt = "";
    track.append(thumb);
  }
}

function drawCaptionTrack() {
  const track = byId("caption-track");
  track.replaceChildren();
  if (!clip) return;
  const length = project.duration;
  for (const cue of visibleCues()) {
    if (!cue.text || cue.start >= clip.end || cue.end <= clip.start) continue;
    const start = Math.max(clip.start, cue.start);
    const end = Math.min(clip.end, cue.end);
    const tag = el("span", "", cue.text);
    tag.title = cue.text;
    tag.style.left = 100 * start / length + "%";
    tag.style.width = 100 * (end - start) / length + "%";
    track.append(tag);
  }
}

function drawCues() {
  const list = byId("cue-list");
  list.replaceChildren();
  const cues = visibleCues();
  if (!cues.length) {
    const message = !clip ? "Select a clip to edit captions." : generating.has(editKey()) ?
      "Generating captions…" : "Add your own captions or import an SRT.";
    list.append(el("p", "", message));
    return;
  }
  for (const [index, cue] of cues.entries()) {
    const row = el("div", "cue");
    const field = el("textarea");
    field.value = cue.text;
    field.rows = 2;
    field.maxLength = 500;
    field.setAttribute("aria-label", "Caption " + (index + 1));
    field.addEventListener("focus", () => { if (video.paused) seek(cue.start); });
    field.addEventListener("input", () => {
      cue.highlights = remapHighlights(cue.text, field.value, cue.highlights || []);
      cue.text = field.value;
      updateEdit();
    });
    row.append(field);
    for (const [key, label] of [["start", "Start (source s)"], ["end", "End (source s)"]]) {
      const wrap = el("label", "", label);
      const input = el("input");
      input.type = "number";
      input.min = 0;
      input.max = project.duration;
      input.step = .001;
      input.value = cue[key];
      input.addEventListener("change", () => {
        const value = input.valueAsNumber;
        if (!input.checkValidity() || !Number.isFinite(value) ||
            (key === "start" ? value >= cue.end : value <= cue.start)) {
          input.value = cue[key];
          showNotice("Set a caption end after its start and within the recording.");
          return;
        }
        cue[key] = value;
        seek(cue.start);
        updateEdit();
      });
      wrap.append(input);
      row.append(wrap);
    }
    const remove = el("button", "", "×");
    remove.type = "button";
    remove.setAttribute("aria-label", "Remove caption " + (index + 1));
    remove.addEventListener("click", () => {
      clip.captions.splice(clip.captions.indexOf(cue), 1);
      drawCues();
      updateEdit();
      (list.children[Math.min(index, list.children.length - 1)]?.querySelector("textarea") || byId("add-cue")).focus();
    });
    row.append(remove);
    const wordTools = el("div", "cue-highlights");
    const highlight = el("button", "", "Color selection");
    highlight.type = "button";
    highlight.addEventListener("click", () => {
      const start = Array.from(field.value.slice(0, field.selectionStart)).length;
      const end = Array.from(field.value.slice(0, field.selectionEnd)).length;
      if (start === end) return showNotice("Select a word in this caption, then choose Color selection.");
      const kept = (cue.highlights || []).filter(mark => mark.end <= start || mark.start >= end);
      if (kept.length >= 50) return showNotice("Each caption allows up to 50 highlights.");
      cue.highlights = [...kept, { start, end, color: byId("highlight-color").value }]
        .sort((a, b) => a.start - b.start);
      seek(cue.start);
      updateEdit();
    });
    const clear = el("button", "", "Clear highlights");
    clear.type = "button";
    clear.addEventListener("click", () => { cue.highlights = []; updateEdit(); });
    wordTools.append(highlight, clear);
    row.append(wordTools);
    list.append(row);
  }
}

function remapHighlights(previous, next, highlights) {
  const before = Array.from(previous);
  const after = Array.from(next);
  let left = 0;
  while (left < before.length && left < after.length && before[left] === after[left]) left++;
  let right = 0;
  while (right < before.length - left && right < after.length - left &&
      before[before.length - 1 - right] === after[after.length - 1 - right]) right++;
  const shift = after.length - before.length;
  return highlights.filter(mark => mark.end <= left || mark.start >= before.length - right)
    .map(mark => mark.end <= left ? mark : { ...mark, start: mark.start + shift, end: mark.end + shift });
}

function readSrt(text, target) {
  const timestamp = /(\d{2,}):([0-5]\d):([0-5]\d)[,.](\d{3})/g;
  const parse = match => Number(match[1]) * 3600 + Number(match[2]) * 60 + Number(match[3]) + Number(match[4]) / 1000;
  const cues = text.replace(/^\uFEFF/, "").replace(/\r\n?/g, "\n").trim().split(/\n[ \t]*\n/).map(block => {
    const lines = block.split("\n");
    const index = /^\d+$/.test(lines[0].trim()) ? 1 : 0;
    const timing = lines[index] || "";
    const matches = [...timing.matchAll(timestamp)];
    if (!timing.includes("-->") || matches.length !== 2) throw new Error("This SRT has an invalid timestamp.");
    return { start: target.start + parse(matches[0]), end: target.start + parse(matches[1]),
      text: lines.slice(index + 1).join("\n").trim() };
  });
  const inside = cues.filter(cue => cue.text && cue.start < target.end).map(cue => ({
    ...cue, end: Math.min(cue.end, target.end),
  }));
  if (!inside.length || inside.length > 500 || inside.some(cue => cue.end <= cue.start || cue.text.length > 500)) {
    throw new Error("Import an SRT with up to 500 valid captions that fit this clip.");
  }
  return inside;
}

async function togglePlayback() {
  if (!video.paused) {
    video.pause();
    return;
  }
  try {
    if (previewDialog.open && clip && (video.currentTime < clip.start || video.currentTime >= clip.end)) seek(clip.start);
    stopAt = clip && video.currentTime >= clip.start && video.currentTime < clip.end ? clip.end : null;
    await video.play();
  } catch { showNotice("The source could not be played in this browser."); }
}

function playbackButtons(playing) {
  for (const [button, label] of [[byId("play"), "source"], [previewPlay, "clip"]]) {
    button.textContent = playing ? "❚❚" : "▶";
    button.setAttribute("aria-label", (playing ? "Pause " : "Play ") + label);
  }
}

function syncVertical() {
  if (vertical.readyState >= 1) vertical.currentTime = video.currentTime;
  if (!video.paused) vertical.play().catch(() => {});
}

byId("play").addEventListener("click", togglePlayback);
previewPlay.addEventListener("click", togglePlayback);
previewScrub.addEventListener("input", () => {
  const elapsed = previewScrub.valueAsNumber;
  if (elapsed >= clip.end - clip.start) video.pause();
  seek(clip.start + elapsed);
});
function resizePreview() {
  previewDialog.style.setProperty("--preview-scale", previewSize.valueAsNumber / 100);
  byId("preview-percent").textContent = previewSize.value + "%";
}

previewSize.value = saved("clip-studio-preview-size", 100);
resizePreview();
previewSize.addEventListener("input", resizePreview);
previewSize.addEventListener("change", () => store("clip-studio-preview-size", previewSize.valueAsNumber));
expandPreview.addEventListener("click", () => {
  byId("expanded-portrait").append(portrait);
  previewDialog.showModal();
  if (video.currentTime < clip.start || video.currentTime >= clip.end) seek(clip.start);
  if (!video.paused) stopAt = clip.end;
  syncVertical();
  updateFrame();
});
byId("close-preview").addEventListener("click", () => previewDialog.close());
previewDialog.addEventListener("close", () => {
  previewParent.prepend(portrait);
  syncVertical();
  expandPreview.focus();
});
video.addEventListener("loadedmetadata", () => {
  drawCrop();
  if (clip) seek(clip.start);
});
vertical.addEventListener("loadedmetadata", syncVertical);
video.addEventListener("play", () => {
  playbackButtons(true);
  vertical.play().catch(() => {});
});
video.addEventListener("pause", () => {
  playbackButtons(false);
  vertical.pause();
});
video.addEventListener("seeked", () => {
  if (vertical.readyState >= 1) vertical.currentTime = video.currentTime;
  updateFrame();
});
video.addEventListener("timeupdate", () => {
  if (stopAt !== null && video.currentTime >= stopAt) {
    video.pause();
    if (previewDialog.open) seek(stopAt);
    stopAt = null;
  }
  if (vertical.readyState >= 1 && Math.abs(vertical.currentTime - video.currentTime) > .28) {
    vertical.currentTime = video.currentTime;
  }
  updateFrame();
});
video.addEventListener("error", () => {
  if (video.getAttribute("src")) showNotice("The source preview could not be played in this browser.");
});
new ResizeObserver(drawCrop).observe(byId("stage"));

byId("scrub").addEventListener("input", event => {
  stopAt = null;
  seek(event.target.valueAsNumber);
});
for (const key of ["start", "end"]) {
  function applyTrim(event) {
    const start = form.start.valueAsNumber;
    const end = form.end.valueAsNumber;
    if (!Number.isFinite(start) || !Number.isFinite(end) ||
        start < 0 || end > project.duration + .0005 || end - start < Math.min(.05, project.duration) - .0001) {
      if (event.type === "change") {
        form.start.value = clip.start;
        form.end.value = clip.end;
        showNotice("Set a clip end after its start and within the recording.");
      }
      return;
    }
    if (start === clip.start && Math.min(end, project.duration) === clip.end) return;
    clip.start = start;
    clip.end = Math.min(end, project.duration);
    video.pause();
    seek(clip.start);
    updateEdit();
    drawClips();
    ensureCaptions();
  }
  form[key].addEventListener("input", applyTrim);
  form[key].addEventListener("change", applyTrim);
}
form.crop.addEventListener("input", () => { clip.crop = form.crop.valueAsNumber; updateEdit(); });
for (const key of styleFields) {
  form[key].addEventListener("input", drawCrop);
  form[key].addEventListener("change", () => {
    if (!form[key].checkValidity() || (form[key].type === "number" && !Number.isFinite(form[key].valueAsNumber))) {
      form[key].value = saved("clip-studio-style", {})[key] ?? form[key].defaultValue;
      drawCrop();
      return;
    }
    store("clip-studio-style", { ...preset, ...Object.fromEntries(styleFields.map(key => [key, captionStyle()[key]])) });
    downloads.clear();
    drawCrop();
    syncExport();
    if (form.font.value === "Pricedown Black") {
      document.fonts.load('16px "Clip Studio Pricedown"')
        .catch(() => showNotice("Install Pricedown Black in Windows to use it in the preview."));
    }
  });
}
captionGenerator.addEventListener("change", () => {
  store("clip-studio-auto-captions", captionGenerator.checked);
  downloads.clear();
  drawCues();
  drawCaptionTrack();
  updateFrame();
  syncExport();
  ensureCaptions();
});

function updatePlacement() {
  const { position, x, y } = captionStyle();
  if (clip) {
    clip.placement = { position, x, y };
    updateEdit();
  } else {
    if (position !== "custom") {
      preset.position = position;
      store("clip-studio-style", { ...preset, ...captionStyle() });
    }
    drawCrop();
  }
}

form.position.addEventListener("change", () => {
  if (form.position.value !== "custom") {
    form.x.value = 50;
    form.y.value = positions[form.position.value];
  }
  updatePlacement();
});
for (const key of ["x", "y"]) {
  form[key].addEventListener("input", () => {
    if (form[key].checkValidity() && Number.isFinite(form[key].valueAsNumber)) updatePlacement();
  });
  form[key].addEventListener("change", () => {
    if (!form[key].checkValidity() || !Number.isFinite(form[key].valueAsNumber)) {
      form[key].value = clip?.placement?.[key] ?? 50;
    }
    updatePlacement();
  });
}

function positionCaption(x, y) {
  const clamp = coordinate => Math.min(100, Math.max(0, Math.round(coordinate)));
  form.position.value = "custom";
  form.x.value = clamp(x);
  form.y.value = clamp(y);
  drawCrop();
}

for (const node of [captionPreview, captionAnchor]) {
  let drag;
  node.addEventListener("pointerdown", event => {
    if (!clip || event.button !== 0) return;
    const style = captionStyle();
    drag = { id: event.pointerId, left: event.clientX, top: event.clientY,
      x: style.position === "custom" ? style.x : 50,
      y: style.position === "custom" ? style.y : positions[style.position] };
    node.setPointerCapture(event.pointerId);
  });
  node.addEventListener("pointermove", event => {
    if (drag?.id !== event.pointerId) return;
    const box = portrait.getBoundingClientRect();
    positionCaption(drag.x + (event.clientX - drag.left) * 100 / box.width,
      drag.y + (event.clientY - drag.top) * 100 / box.height);
  });
  node.addEventListener("lostpointercapture", () => {
    if (drag) updatePlacement();
    drag = undefined;
  });
}
captionAnchor.addEventListener("keydown", event => {
  const delta = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key];
  if (!delta) return;
  event.preventDefault();
  const style = captionStyle();
  const step = event.shiftKey ? 5 : 1;
  positionCaption(style.x + delta[0] * step, style.y + delta[1] * step);
  updatePlacement();
});
byId("add-cue").addEventListener("click", () => {
  if (clip.captions.length >= 500) return showNotice("Each clip can contain up to 500 captions.");
  const start = Math.min(Math.max(video.currentTime, clip.start), Math.max(clip.start, clip.end - .05));
  clip.captions.push({ start: Number(start.toFixed(3)), end: Math.min(start + 2.5, clip.end), text: "" });
  drawCues();
  updateEdit();
  byId("cue-list").lastElementChild.querySelector("textarea").focus();
});
byId("import-srt").addEventListener("click", () => byId("subtitle-file").click());
byId("subtitle-file").addEventListener("change", async event => {
  const file = event.target.files[0];
  event.target.value = "";
  const selected = clip;
  if (!file || !selected) return;
  try {
    if (file.size > 500_000) throw new Error("Choose an SRT file under 500 KB.");
    const captions = readSrt(await file.text(), selected);
    if (selected !== clip) return;
    if (clip.captions.length + captions.length > 500) throw new Error("Each clip can contain up to 500 captions.");
    clip.captions.push(...captions);
    clip.captions.sort((a, b) => a.start - b.start);
    drawCues();
    updateEdit();
    showNotice("Imported " + captions.length + (captions.length === 1 ? " caption." : " captions."));
  } catch (error) { showNotice(error.message); }
});

exportButton.addEventListener("click", async () => {
  if (!clip) return;
  if ([...styleFields, ...positionFields].some(key => !form[key].reportValidity())) return;
  const key = editKey();
  const endpoint = path();
  const payload = JSON.stringify({ ...clip, captions: visibleCues(), style: captionStyle() });
  rendering.add(key);
  downloads.delete(key);
  syncExport();
  showNotice("Rendering the clip. You can keep editing.");
  try {
    const { job } = await api(endpoint + "/export", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Clip-Studio": "1" },
      body: payload,
    });
    const result = await jobResult(endpoint, job);
    downloads.set(key, endpoint + "/" + result.file);
    showNotice("Export ready. Choose Download MP4 to save it.");
  } catch (error) { showNotice(error.message); }
  finally {
    rendering.delete(key);
    syncExport();
  }
});

const fileInput = byId("upload");
document.querySelectorAll("[data-upload]").forEach(button => button.addEventListener("click", () => fileInput.click()));
fileInput.addEventListener("change", () => {
  upload(fileInput.files[0]);
  fileInput.value = "";
});
const drop = byId("drop-target");
drop.addEventListener("dragover", event => { event.preventDefault(); drop.classList.add("drag"); });
drop.addEventListener("dragleave", event => { if (!drop.contains(event.relatedTarget)) drop.classList.remove("drag"); });
drop.addEventListener("drop", event => {
  event.preventDefault();
  drop.classList.remove("drag");
  upload(event.dataTransfer.files[0]);
});
byId("projects").addEventListener("change", event => openProject(event.target.value));
const previous = saved("clip-studio-project", "");
library(previous).then(items => {
  if (!uploadBusy && items.some(item => item.id === previous)) openProject(previous);
}).catch(error => showNotice(error.message));
