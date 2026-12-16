// Faded People. A model keeps redrawing its own last picture of a person. With nobody there the errors pile up
// and the person breaks into fragments. When someone stands on the mark, their live picture is mixed in at every
// step and they grow back out of what is left of the last person.

import { watch, picture } from "./presence.js";

const query = new URLSearchParams(location.search);
const number = (name, fallback) => (query.has(name) && isFinite(+query.get(name)) ? +query.get(name) : fallback);

const WIDTH = 768, HEIGHT = 1024;
const MIX = 0.3;                      // share of the live person mixed into the picture at each step
const REST = number("rest", 150);     // steps without a person after which the model stops being called
const PAUSE = number("pause", 1000);  // ms between redraws when live
const PACE = number("pace", 2200);    // ms per frame of the recorded run
const KEEP = 240;                     // pictures kept in memory; past that, every second one is dropped

const wall = document.getElementById("wall");
const left = document.getElementById("left");
const right = document.getElementById("right");
const sleep = (ms) => new Promise((done) => setTimeout(done, ms));

const chain = [];       // { url, here, n }: n counts generations since the last person
let alone = 0;          // generations since the last person
let wasHere = false;
let lastHere = 0;       // when a person was last on the mark, ms; 0 until the first one
let resting = false;
let recorded = false;
let failed = false;     // the page could not load its pictures

function add(url, here) {
  if (here) {
    alone = 0;
    lastHere = Date.now();
    chain.push({ url, here: true, n: 0 });
  } else {
    if (wasHere) {
      // The person has left. Their last picture becomes generation 0 of a new row.
      for (const old of chain.splice(0, chain.length - 1)) release(old.url);
      chain[0] = { ...chain[0], here: false, n: 0 };
    }
    if (chain.length) alone += 1;   // the very first picture is generation 0
    chain.push({ url, here: false, n: alone });
  }
  wasHere = here;
  if (chain.length > KEEP) {
    for (let i = chain.length - 2; i > 0; i -= 2) release(chain.splice(i, 1)[0].url);
  }
  draw();
}

function release(url) {
  if (url.startsWith("blob:")) URL.revokeObjectURL(url);
}

// Slots across the wall: generation 0 on the left, now on the right, the rest spread evenly between.
function slots() {
  const tall = wall.clientHeight || 1;
  if (matchMedia("(max-width: 700px) and (orientation: portrait)").matches) return 6;   // two columns of three, see style.css
  return Math.max(6, Math.min(12, Math.round(wall.clientWidth / (tall * 0.45))));
}

function draw() {
  const count = slots(), filled = Math.min(count, chain.length);
  while (wall.children.length > count) wall.lastChild.remove();
  while (wall.children.length < count) {
    const slot = document.createElement("div");
    slot.className = "slot";
    slot.append(document.createElement("img"), document.createElement("span"));
    wall.append(slot);
  }
  for (let i = 0; i < count; i++) {
    const slot = wall.children[i], img = slot.firstChild;
    if (i >= filled) {   // the row has not reached this far yet
      img.hidden = true;
      img.removeAttribute("src");
      img.alt = "";
      delete img.dataset.url;
      slot.lastChild.textContent = "";
      slot.classList.remove("now");
      continue;
    }
    const frame = chain[filled === 1 ? 0 : Math.round(i * (chain.length - 1) / (filled - 1))];
    if (img.dataset.url !== frame.url) {
      img.hidden = false;
      img.dataset.url = frame.url;
      img.src = frame.url;
      img.alt = frame.here ? "A person standing in front of the wall" : `The model's picture of them, generation ${frame.n}`;
      slot.classList.remove("now");
      if (i === filled - 1) { void slot.offsetWidth; slot.classList.add("now"); }
    }
    img.hidden = false;
    slot.lastChild.textContent = frame.here ? "here" : String(frame.n);
  }
  say();
}

function ago(ms) {
  const s = Math.floor(ms / 1000);
  if (s < 60) return `${s} s`;
  if (s < 3600) return `${Math.floor(s / 60)} min ${s % 60} s`;
  return `${Math.floor(s / 3600)} h ${Math.floor(s % 3600 / 60)} min`;
}

function say() {
  if (failed) {
    left.textContent = "The pictures did not load. Check the connection and reload the page.";
    right.textContent = "";
    return;
  }
  const tag = recorded ? "Recorded run. " : "";
  if (presence && presence.camera !== "on" && presence.camera !== "starting") {   // nobody can step in until this is fixed
    left.textContent = `The camera is not working: ${presence.camera}.`;
    right.textContent = resting ? "resting" : `generation ${alone} without a person`;
    return;
  }
  if (wasHere) {
    left.textContent = tag + "Someone is here.";
    right.textContent = "being drawn back";
    return;
  }
  left.textContent = tag + (lastHere
    ? `The last person stood here ${ago(Date.now() - lastHere)} ago.`
    : "Nobody has stood here yet. The person on the wall was invented by a model.");
  right.textContent = resting ? `generation ${alone}, resting until someone steps in` : `generation ${alone} without a person`;
}

window.addEventListener("resize", draw);
setInterval(say, 1000);

// ---- recorded run: the same wall, fed from pictures made earlier with the same model and settings ----

async function playRecorded() {
  recorded = true;
  const run = await (await fetch("recorded/run.json")).json();
  for (let round = 0; ; round++) {
    for (const [index, part] of run.parts.entries()) {
      // After the first round the run starts from the picture the last part ended on, so its own first one is skipped.
      for (const name of part.frames.slice(round && !index ? 1 : 0)) {
        add(`recorded/${name}`, part.here);
        await sleep(PACE);
      }
    }
  }
}

// ---- live: the model redraws the picture, and the camera decides whether a person is mixed in ----

const current = Object.assign(document.createElement("canvas"), { width: WIDTH, height: HEIGHT });
const person = Object.assign(document.createElement("canvas"), { width: WIDTH, height: HEIGHT });
const pen = current.getContext("2d");

const jpeg = (canvas) => new Promise((done) => canvas.toBlob(done, "image/jpeg", 0.92));

async function redraw(blob) {
  const reply = await fetch("redraw", { method: "POST", body: blob, headers: { "X-Faded-People": "1", "Content-Type": "image/jpeg" },
    signal: AbortSignal.timeout(200_000) });   // the server itself gives up after three tries of 60 s
  if (reply.status === 422) return null;   // the model's content check stopped every try; the picture stays as it is
  if (!reply.ok) {
    const why = await reply.json().then((body) => body.error, () => "");
    throw new Error(why || String(reply.status));
  }
  return reply.blob();
}

// Draws a picture file onto the wall's canvas.
async function paint(blob) {
  const bitmap = await createImageBitmap(blob);
  pen.drawImage(bitmap, 0, 0, WIDTH, HEIGHT);
  bitmap.close();
}

async function playLive() {
  await paint(await (await fetch("recorded/a00.jpg")).blob());
  add(URL.createObjectURL(await jpeg(current)), false);
  let unattended = 0;   // steps tried since a person was last here, whether or not the model answered
  for (;;) {
    const here = presence.here;
    unattended = here ? 0 : unattended + 1;
    if (!here && unattended > REST) {
      if (!resting) { resting = true; say(); }
      await sleep(500);
      continue;
    }
    resting = false;
    // The camera's picture is used only while a face is on the mark right now. In the two seconds after a person
    // steps off they still count as here, but nothing more is taken from the camera.
    if (here && presence.onMark) {
      pen.globalAlpha = MIX;
      pen.drawImage(picture(presence, person), 0, 0);
      pen.globalAlpha = 1;
    }
    try {
      const out = await redraw(await jpeg(current));
      model = out ? "live" : "live; the content check stopped the last picture";
      if (out) {
        await paint(out);
        add(URL.createObjectURL(out), here);
      }
    } catch (error) {
      model = `not answering (${error.message}); trying again`;
      await sleep(3000);
    }
    await sleep(PAUSE);
  }
}

// ---- setup panel ----

const setup = document.getElementById("setup");
const zoneBox = document.getElementById("zone");
const faceBox = document.getElementById("face");

let presence = null;    // the camera watcher, once it is running
let model = "checking";

function cameraState() {
  if (recorded) return "not used in the recorded run";
  return presence ? presence.camera : "starting";
}

function personState() {
  if (!presence) return "–";
  if (presence.here) return "on the mark, being drawn";
  if (presence.onMark) return "on the mark, hold still";
  return presence.face ? "seen, not on the mark" : "nobody";
}

function refreshSetup() {
  if (setup.hidden) return;
  document.getElementById("s-model").textContent = model;
  document.getElementById("s-camera").textContent = cameraState();
  document.getElementById("s-person").textContent = personState();
  const v = presence?.video;   // the view takes the camera's own shape, so the lines and the box sit where the face is
  if (v?.videoWidth) document.getElementById("view").style.aspectRatio = `${v.videoWidth} / ${v.videoHeight}`;
  const f = presence?.face;
  faceBox.style.display = f ? "block" : "none";
  if (f) Object.assign(faceBox.style, { left: `${f.x * 100}%`, top: `${f.y * 100}%`, width: `${f.w * 100}%`, height: `${f.h * 100}%` });
}

setInterval(refreshSetup, 200);
document.addEventListener("keydown", (event) => {
  if (event.ctrlKey || event.metaKey || event.altKey) return;   // the browser's own shortcuts
  if (event.key === "Escape") setup.hidden = true;
  if (event.key === "s" || event.key === "S") { setup.hidden = !setup.hidden; refreshSetup(); }
  if (event.key === "f" || event.key === "F") {
    const change = document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen?.();
    change?.catch(() => {});   // the browser said no; the wall goes on in its window
  }
});

async function start() {
  const zone = number("zone", 0.4);   // width of the strip in the middle of the camera frame a face must be in
  const near = number("near", 0.12);  // smallest face height, as a share of the frame, that counts as on the mark
  Object.assign(zoneBox.style, { left: `${(0.5 - zone / 2) * 100}%`, right: `${(0.5 - zone / 2) * 100}%` });
  let live = false, server = true;
  try {
    const state = await (await fetch("state")).json();
    live = state.live === true && !query.has("recorded");
    server = !state.static;   // web/state is the answer a plain file host gives: no server behind the page
  } catch { server = false; /* a plain file server without that file: recorded */ }
  if (!live) {
    model = !server || query.has("recorded") ? "playing the recorded run" : "no key on the server, playing the recorded run";
    setup.classList.add("recorded");   // no camera in the recorded run, so the panel leaves its view out
    return playRecorded();
  }
  model = "live";
  presence = watch(document.getElementById("camera"), { zone, near, holdMs: 3000, goneMs: 2000 });
  return playLive();
}

start().catch(() => { failed = true; say(); });
