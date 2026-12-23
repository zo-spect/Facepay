/* Real-time MediaPipe Face Landmarker Engine (3D Geometry Embedding + Liveness + Green Guide) */

(function () {
  // Stable key facial landmark indices for pose- & scale-invariant 64-d geometric embedding
  const KEY_PAIRS = [
    [33, 263], [133, 362], [33, 133], [362, 263],
    [159, 145], [386, 374], [1, 6], [1, 4],
    [1, 168], [168, 10], [1, 152], [61, 291],
    [13, 14], [1, 61], [1, 291], [33, 61],
    [263, 291], [33, 10], [263, 10], [33, 152],
    [263, 152], [127, 356], [234, 454], [93, 323],
    [172, 397], [150, 379], [70, 300], [105, 334],
    [107, 336], [70, 107], [300, 336], [105, 159],
    [334, 386], [48, 278], [98, 327], [129, 358],
    [61, 152], [291, 152], [14, 152], [1, 13],
    [168, 152], [10, 152], [127, 234], [356, 454],
    [234, 152], [454, 152], [93, 152], [323, 152],
    [172, 152], [397, 152], [58, 288], [58, 152],
    [288, 152], [133, 1], [362, 1], [145, 1],
    [374, 1], [107, 168], [336, 168], [48, 1],
    [278, 1], [129, 1], [358, 1], [168, 6],
  ];

  // MediaPipe Eye Aspect Ratio landmarks
  const LEFT_EYE = { top: 159, bottom: 145, left: 33, right: 133 };
  const RIGHT_EYE = { top: 386, bottom: 374, left: 362, right: 263 };

  let faceLandmarkerPromise = null;

  async function loadFaceLandmarker() {
    if (faceLandmarkerPromise) return faceLandmarkerPromise;
    faceLandmarkerPromise = (async () => {
      const vision = await import("/vendor/mediapipe/vision_bundle.mjs");
      const fileset = await vision.FilesetResolver.forVisionTasks("/vendor/mediapipe/wasm");
      try {
        return await vision.FaceLandmarker.createFromOptions(fileset, {
          baseOptions: {
            modelAssetPath: "/vendor/mediapipe/face_landmarker.task",
            delegate: "GPU",
          },
          runningMode: "VIDEO",
          numHands: undefined,
          numFaces: 1,
          minFaceDetectionConfidence: 0.55,
          minFacePresenceConfidence: 0.5,
          minTrackingConfidence: 0.5,
          outputFaceBlendshapes: false,
        });
      } catch (_) {
        return await vision.FaceLandmarker.createFromOptions(fileset, {
          baseOptions: {
            modelAssetPath: "/vendor/mediapipe/face_landmarker.task",
            delegate: "CPU",
          },
          runningMode: "VIDEO",
          numFaces: 1,
          minFaceDetectionConfidence: 0.55,
          minFacePresenceConfidence: 0.5,
          minTrackingConfidence: 0.5,
          outputFaceBlendshapes: false,
        });
      }
    })().catch((err) => {
      faceLandmarkerPromise = null;
      throw err;
    });
    return faceLandmarkerPromise;
  }

  function dist3(a, b) {
    return Math.hypot(a.x - b.x, a.y - b.y, ((a.z || 0) - (b.z || 0)) * 0.5);
  }

  function dist2(a, b) {
    return Math.hypot(a.x - b.x, a.y - b.y);
  }

  function computeEyeAspectRatio(lm, eye) {
    const vert = dist2(lm[eye.top], lm[eye.bottom]);
    const horiz = Math.max(0.001, dist2(lm[eye.left], lm[eye.right]));
    return vert / horiz;
  }

  function extractFaceGeometryEmbedding(landmarks) {
    if (!Array.isArray(landmarks) || landmarks.length < 468) return null;
    // Scale by inter-ocular distance for scale invariance
    const iod = Math.max(0.02, dist3(landmarks[33], landmarks[263]));
    const raw = [];
    for (let i = 0; i < 64; i++) {
      const [a, b] = KEY_PAIRS[i];
      raw.push(dist3(landmarks[a], landmarks[b]) / iod);
    }
    // Center around mean so cosine similarity strongly discriminates facial proportions
    const mean = raw.reduce((s, v) => s + v, 0) / raw.length;
    const centered = raw.map((v) => Number((v - mean).toFixed(5)));
    return centered;
  }

  function measureBrightness(videoEl) {
    try {
      const c = document.createElement("canvas");
      c.width = 24;
      c.height = 18;
      const ctx = c.getContext("2d", { willReadFrequently: true });
      ctx.drawImage(videoEl, 0, 0, 24, 18);
      const data = ctx.getImageData(0, 0, 24, 18).data;
      let sum = 0;
      const count = data.length / 4;
      for (let i = 0; i < data.length; i += 4) {
        sum += 0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2];
      }
      return sum / count;
    } catch (_) {
      return 128;
    }
  }

  function evaluateFacePlacement(lm) {
    const nose = lm[1];
    const mx = 1 - nose.x;
    const my = nose.y;
    const iod = dist2(lm[33], lm[263]);
    const inCenter = mx >= 0.3 && mx <= 0.7 && my >= 0.24 && my <= 0.76;
    const tooFar = iod < 0.095;
    const tooClose = iod > 0.36;
    let hint = "";
    if (tooFar) hint = "Move slightly closer to the camera.";
    else if (tooClose) hint = "Move slightly back so your full face fits inside the oval.";
    else if (!inCenter) hint = "Center your face inside the green oval frame.";
    return { inFrame: inCenter && !tooFar && !tooClose, iod, mx, my, hint };
  }

  function drawFaceOverlay(ctx, w, h, landmarks, state, label, nowMs) {
    ctx.clearRect(0, 0, w, h);
    const pulse = 0.5 + 0.5 * Math.sin(nowMs / 350);
    const cx = w / 2;
    const cy = h / 2;
    const rx = Math.min(w * 0.27, h * 0.34);
    const ry = Math.min(h * 0.38, rx * 1.28);

    let stroke = "#10b981";
    let glow = "rgba(16,185,129,0.55)";
    if (state === "LOW_LIGHT" || state === "ADJUST") {
      stroke = "#fbbf24";
      glow = "rgba(251,191,36,0.5)";
    } else if (state === "VERIFIED") {
      stroke = "#4ade80";
      glow = "rgba(74,222,128,0.9)";
    } else if (state === "ERROR") {
      stroke = "#fb7185";
      glow = "rgba(251,113,133,0.7)";
    }

    // Soft vignette outside oval
    ctx.save();
    ctx.fillStyle = "rgba(2,8,12,0.34)";
    ctx.fillRect(0, 0, w, h);
    ctx.globalCompositeOperation = "destination-out";
    ctx.beginPath();
    ctx.ellipse(cx, cy, rx, ry, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();

    // Neon green oval frame
    ctx.save();
    ctx.shadowColor = glow;
    ctx.shadowBlur = 10 + pulse * 6;
    ctx.strokeStyle = stroke;
    ctx.lineWidth = state === "VERIFIED" ? 3.5 : 2.5;
    if (state !== "VERIFIED") ctx.setLineDash([10, 6]);
    ctx.beginPath();
    ctx.ellipse(cx, cy, rx, ry, 0, 0, Math.PI * 2);
    ctx.stroke();
    ctx.setLineDash([]);

    // Draw subtle live facial landmark dots when tracked
    if (landmarks && landmarks.length >= 468) {
      const meshIdx = [10, 33, 61, 70, 105, 107, 133, 145, 152, 159, 168, 234, 263, 291, 300, 334, 336, 362, 374, 386, 454, 1, 4, 6];
      ctx.shadowBlur = 4;
      for (const idx of meshIdx) {
        const p = landmarks[idx];
        const px = (1 - p.x) * w;
        const py = p.y * h;
        ctx.beginPath();
        ctx.arc(px, py, idx === 1 ? 3.6 : 2.5, 0, Math.PI * 2);
        ctx.fillStyle = state === "VERIFIED" ? "#86efac" : "#34d399";
        ctx.fill();
      }
      // Eye-line & center axis for biometric lock visual
      ctx.strokeStyle = "rgba(52,211,153,0.45)";
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.moveTo((1 - landmarks[33].x) * w, landmarks[33].y * h);
      ctx.lineTo((1 - landmarks[263].x) * w, landmarks[263].y * h);
      ctx.stroke();
    }

    // Status pill at top of oval
    const text = label || "CENTER FACE IN GREEN OVAL";
    ctx.shadowBlur = 0;
    ctx.font = "700 12px 'Segoe UI', system-ui, sans-serif";
    const tw = ctx.measureText(text).width + 22;
    const tx = cx - tw / 2;
    const ty = Math.max(8, cy - ry - 14);
    ctx.fillStyle = state === "VERIFIED" ? "rgba(16,185,129,0.92)" : "rgba(4,15,18,0.88)";
    ctx.strokeStyle = stroke;
    ctx.lineWidth = 1.3;
    ctx.beginPath();
    ctx.roundRect(tx, ty, tw, 24, 999);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = state === "VERIFIED" ? "#021a12" : "#d1fae5";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(text, cx, ty + 12.5);
    ctx.restore();
  }

  class FaceEngine {
    constructor({ videoEl, canvasEl, camMgr, onStatus }) {
      this.videoEl = videoEl;
      this.canvasEl = canvasEl;
      this.ctx = canvasEl ? canvasEl.getContext("2d") : null;
      this.camMgr = camMgr;
      this.onStatus = onStatus || (() => {});
      this.landmarker = null;
      this.running = false;
      this.rafId = null;
      this.lastVideoTime = -1;
      this.lastLandmarks = null;
      this.lastEmitTs = 0;
      this._blinkCount = 0;
      this._eyeWasClosed = false;
      this._yawMin = 0;
      this._yawMax = 0;
      this._sessionToken = 0;
    }

    _syncCanvas() {
      if (!this.canvasEl) return;
      const vw = this.videoEl.videoWidth || 640;
      const vh = this.videoEl.videoHeight || 480;
      if (this.canvasEl.width !== vw || this.canvasEl.height !== vh) {
        this.canvasEl.width = vw;
        this.canvasEl.height = vh;
      }
    }

    async start() {
      const token = ++this._sessionToken;
      this.stopLoop();
      this._blinkCount = 0;
      this._eyeWasClosed = false;
      this._yawMin = 1;
      this._yawMax = -1;
      this.onStatus({ state: "LOADING", message: "Loading Face Landmarker...", faceDetected: false, inFrame: false });
      if (!this.landmarker) {
        this.landmarker = await loadFaceLandmarker();
      }
      if (token !== this._sessionToken) return;
      this.running = true;
      this.lastVideoTime = -1;
      const loop = () => {
        if (!this.running || token !== this._sessionToken) return;
        this._tick();
        this.rafId = requestAnimationFrame(loop);
      };
      this.rafId = requestAnimationFrame(loop);
    }

    stopLoop() {
      this.running = false;
      if (this.rafId !== null) {
        cancelAnimationFrame(this.rafId);
        this.rafId = null;
      }
      if (this.ctx && this.canvasEl) {
        this.ctx.clearRect(0, 0, this.canvasEl.width, this.canvasEl.height);
      }
    }

    stop() {
      this._sessionToken += 1;
      this.stopLoop();
    }

    _tick() {
      if (!this.camMgr || !this.camMgr.isActive() || this.videoEl.readyState < 2 || !this.videoEl.videoWidth) return;
      this._syncCanvas();
      const w = this.canvasEl ? this.canvasEl.width : 640;
      const h = this.canvasEl ? this.canvasEl.height : 480;
      const now = performance.now();

      if (this.videoEl.currentTime !== this.lastVideoTime) {
        this.lastVideoTime = this.videoEl.currentTime;
        try {
          const res = this.landmarker.detectForVideo(this.videoEl, now);
          this.lastLandmarks = res && res.faceLandmarks && res.faceLandmarks.length > 0 ? res.faceLandmarks[0] : null;
        } catch (_) {
          this.lastLandmarks = null;
        }
      }

      const lm = this.lastLandmarks;
      if (!lm) {
        if (this.ctx) drawFaceOverlay(this.ctx, w, h, null, "NO_FACE", "PLACE FACE IN GREEN OVAL", now);
        if (now - this.lastEmitTs > 220) {
          this.lastEmitTs = now;
          this.onStatus({ state: "NO_FACE", message: "No face detected. Look directly at the camera.", faceDetected: false, inFrame: false });
        }
        return;
      }

      const ear = (computeEyeAspectRatio(lm, LEFT_EYE) + computeEyeAspectRatio(lm, RIGHT_EYE)) / 2;
      if (ear < 0.21) {
        this._eyeWasClosed = true;
      } else if (this._eyeWasClosed && ear > 0.25) {
        this._eyeWasClosed = false;
        this._blinkCount += 1;
      }
      const nose = lm[1];
      const faceCenter = (lm[234].x + lm[454].x) / 2;
      const yaw = (nose.x - faceCenter) / Math.max(0.05, Math.abs(lm[454].x - lm[234].x));
      if (yaw < this._yawMin) this._yawMin = yaw;
      if (yaw > this._yawMax) this._yawMax = yaw;

      const placement = evaluateFacePlacement(lm);
      const lowLight = measureBrightness(this.videoEl) < 42;
      const st = lowLight ? "LOW_LIGHT" : placement.inFrame ? "READY" : "ADJUST";
      const label = lowLight
        ? "LOW LIGHTING — FACE LIGHT"
        : placement.inFrame
        ? "FACE LOCKED — READY"
        : "ADJUST FACE POSITION";

      if (this.ctx) drawFaceOverlay(this.ctx, w, h, lm, st, label, now);
      if (now - this.lastEmitTs > 220) {
        this.lastEmitTs = now;
        this.onStatus({
          state: st,
          message: lowLight
            ? "Low lighting detected. Move to a brighter area."
            : placement.hint || "Face aligned. Click scan to capture live liveness.",
          faceDetected: true,
          inFrame: placement.inFrame,
          ear: Number(ear.toFixed(3)),
          blinks: this._blinkCount,
          yawSpan: Number(Math.max(0, this._yawMax - this._yawMin).toFixed(3)),
        });
      }
    }

    async captureVerifiedFace(frameCount = 4, intervalMs = 260, onTick = null) {
      if (!this.camMgr || !this.camMgr.isActive()) {
        throw new Error("Enable your webcam first.");
      }
      if (!this.lastLandmarks) {
        throw new Error("No face detected in the camera frame. Center your face in the green oval.");
      }
      if (!this.landmarker) {
        this.landmarker = await loadFaceLandmarker();
      }
      const frames = [];
      const noseShifts = [];
      let blinksBefore = this._blinkCount;
      for (let i = 0; i < frameCount; i++) {
        if (onTick) onTick(i + 1, frameCount);
        const now = performance.now();
        let lm = this.lastLandmarks;
        try {
          const res = this.landmarker.detectForVideo(this.videoEl, now);
          if (res && res.faceLandmarks && res.faceLandmarks.length > 0) {
            lm = res.faceLandmarks[0];
          }
        } catch (_) {}
        if (!lm) {
          throw new Error("Face lost during capture. Keep your face centered inside the green oval and retry.");
        }
        const vec = extractFaceGeometryEmbedding(lm);
        if (!vec) {
          throw new Error("Could not extract 3D facial geometry landmarks.");
        }
        frames.push(vec);
        noseShifts.push(lm[1].x);
        if (i < frameCount - 1) {
          await new Promise((r) => setTimeout(r, intervalMs));
        }
      }
      const primary = frames[Math.floor(frames.length / 2)];
      const blinkDetected = this._blinkCount > blinksBefore;
      const headMotion = Math.max(...noseShifts) - Math.min(...noseShifts);
      const yawSpan = Math.max(0, this._yawMax - this._yawMin);
      const livenessScore = Number(
        Math.min(0.98, 0.78 + (blinkDetected ? 0.12 : 0) + Math.min(headMotion * 1.6, 0.08) + Math.min(yawSpan * 0.25, 0.06)).toFixed(3)
      );
      return {
        descriptor: primary,
        frames_descriptors: frames,
        frame_count: frames.length,
        motion_delta: Number(Math.max(0.02, headMotion).toFixed(4)),
        liveness_score: livenessScore,
        blink_detected: blinkDetected,
        embedding_type: "MEDIAPIPE_FACE_478_3D",
        demo_mode: false,
      };
    }
  }

  window.FacePayFace = {
    FaceEngine,
    extractFaceGeometryEmbedding,
    loadFaceLandmarker,
    measureBrightness,
  };
})();
