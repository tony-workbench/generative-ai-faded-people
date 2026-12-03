// Watches the camera and says whether a person is standing on the floor mark, facing the wall.
// Face detection runs in this browser. No camera picture leaves it until a face has been held on the mark.

// The detector is served from this page's own folder (see vendor/mediapipe/README.md), not from another site.
const VISION = new URL("./vendor/mediapipe/", import.meta.url).href;
const FACE_MODEL = VISION + "blaze_face_short_range.tflite";
const LOAD_MS = 30000;

const within = (promise, ms) => Promise.race([promise, new Promise((_, fail) => setTimeout(() => fail(new Error("slow")), ms))]);

// Returns at once. `camera` says how far the start has got; `here` turns true once someone is on the mark.
export function watch(video, { zone, near, holdMs, goneMs }) {
  const state = { camera: "starting", here: false, face: null, onMark: false, video };
  const MISS_MS = 450;   // the detector may lose a face for a frame or two without the three seconds starting over
  start().catch(() => {});
  return state;

  async function start() {
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ video: { width: { ideal: 1280 }, height: { ideal: 720 } }, audio: false });
      video.srcObject = stream;
      await video.play();
    } catch {
      state.camera = "no camera, or permission was refused";
      return;
    }
    let detector;
    try {
      const { FaceDetector } = await within(import(`${VISION}vision_bundle.mjs`), LOAD_MS);
      const files = { wasmLoaderPath: VISION + "vision_wasm_internal.js", wasmBinaryPath: VISION + "vision_wasm_internal.wasm" };
      detector = await within(FaceDetector.createFromOptions(files, { baseOptions: { modelAssetPath: FACE_MODEL }, runningMode: "VIDEO" }), LOAD_MS);
    } catch {
      state.camera = "the face detector could not be loaded";
      for (const track of stream.getTracks()) track.stop();   // the camera is no use without it
      return;
    }
    state.camera = "on";
    let stopped = false;
    for (const track of stream.getVideoTracks()) track.addEventListener("ended", () => { stopped = true; });
    let since = 0, lost = 0, missed = 0;
    setInterval(() => {
      const now = performance.now();
      const w = video.videoWidth, h = video.videoHeight;
      let faces = [];
      if (stopped) state.camera = "the camera stopped; reload the page";
      else if (video.readyState >= 2 && w && h) {
        try {
          faces = detector.detectForVideo(video, now).detections.map(({ boundingBox: b }) =>
            ({ x: b.originX / w, y: b.originY / h, w: b.width / w, h: b.height / h }));
        } catch { /* one bad frame counts as nobody */ }
      }
      // The largest face on the mark wins; a larger face beside the camera does not hide it.
      const onMark = (f) => Math.abs(f.x + f.w / 2 - 0.5) <= zone / 2 && f.h >= near;
      const bySize = (a, b) => b.h - a.h;
      state.face = faces.filter(onMark).sort(bySize)[0] || faces.sort(bySize)[0] || null;
      state.onMark = !!state.face && onMark(state.face);
      if (state.onMark) {
        lost = 0;
        missed = 0;
        since ||= now;
        if (now - since >= holdMs) state.here = true;
      } else {
        missed ||= now;
        if (now - missed >= MISS_MS) since = 0;
        lost ||= now;
        if (now - lost >= goneMs) state.here = false;
      }
    }, 150);
  }
}

// The person as the wall sees them: an upright 3:4 picture cut from the camera frame around their face.
// Call it only while a face is on the mark (state.onMark), so the picture is never centred on a passer-by.
export function picture(state, canvas) {
  const video = state.video, vw = video.videoWidth, vh = video.videoHeight;
  const cw = Math.min(vw, vh * canvas.width / canvas.height);
  const centre = (state.face ? state.face.x + state.face.w / 2 : 0.5) * vw;
  const left = Math.max(0, Math.min(vw - cw, centre - cw / 2));
  canvas.getContext("2d").drawImage(video, left, 0, cw, vh, 0, 0, canvas.width, canvas.height);
  return canvas;
}
