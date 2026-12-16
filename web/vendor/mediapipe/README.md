# MediaPipe face detector

The files the wall's face detector needs, kept here so the page loads nothing from another site.

| File | From | SHA-256 |
|---|---|---|
| `vision_bundle.mjs` | npm `@mediapipe/tasks-vision` 0.10.14 | `e77f281f9619150d937023c355bae170e9120e3b9e43f1e23a2a7bee07197669` |
| `vision_wasm_internal.js` | the same package, `wasm/` | `9440cf0cc0cea21800e31581ec32aeedcc5fbf9df4509796bbc7d3f99e52ab9c` |
| `vision_wasm_internal.wasm` | the same package, `wasm/` | `f82a8e6c05e08a44cc9f9e7ec5f845935bcbb1b1500ebe8c2f4812fb4e2917dc` |
| `blaze_face_short_range.tflite` | `storage.googleapis.com/mediapipe-models/face_detector/blaze_face_short_range/float16/1/` | `b4578f35940bf5a1a655214a1cce5cab13eba73c1297cd78e1a04c2380b0152f` |

The files are unchanged copies. `tests/test_server.py` checks them against these values.

MediaPipe is by Google and is licensed under the Apache License 2.0: see [LICENSE](LICENSE).
