/* Real-time MediaPipe PalmPay Engine (Left/Right Hand Detection + 64-d Palm Geometry + Green Guide) */

(function () {
  const PALM_BONES = [
    [0, 1], [1, 2], [2, 5],
    [0, 5], [5, 9], [9, 13], [13, 17], [17, 0],
    [0, 9], [0, 13], [2, 9], [1, 17],
  ];

  // Canonical landmark pairs forming a pose- & scale-invariant 64-d palm-print geometry signature
  const PALM_PAIRS = [
    [0, 1], [0, 2], [0, 5], [0, 9], [0, 13], [0, 17],
    [1, 2], [1, 5], [1, 9], [1, 13], [1, 17],
    [2, 5], [2, 9], [2, 13], [2, 17],
    [5, 9], [5, 13], [5, 17],
    [9, 13], [9, 17], [13, 17],
    [0, 6], [0, 10], [0, 14], [0, 18],
    [5, 6], [9, 10], [13, 14], [17, 18],
    [6, 10], [10, 14], [14, 18], [6, 18],
    [2, 6], [2, 10], [1, 6], [1, 10],
    [5, 10], [9, 6], [9, 14], [13, 10], [13, 18], [17, 14],
    [6, 14], [10, 18], [5, 14], [17, 10],
    [0, 3], [2, 3], [3, 5], [3, 9], [3, 13], [3, 17],
    [1, 3], [5, 18], [17, 6], [2, 14], [2, 18],
    [6, 9], [10, 13], [14, 17], [5, 13], [9, 17], [1, 14],
  ];

  function dist2(a, b) {
    return Math.hypot(a.x - b.x, a.y - b.y);
  }

  function extractPalmGeometryEmbedding(landmarks) {
    if (!Array.isArray(landmarks) || landmarks.length !== 21) return null;
    const palmScale = Math.max(0.04, dist2(landmarks[0], landmarks[9]));
    const raw = [];
    for (let i = 0; i < 64; i++) {
      const [a, b] = PALM_PAIRS[i];
      raw.push(dist2(landmarks[a], landmarks[b]) / palmScale);
    }
    const mean = raw.reduce((s, v) => s + v, 0) / raw.length;
    return raw.map((v) => Number((v - mean).toFixed(5)));
  }

  function isPalmOpenEnough(landmarks) {
    const wrist = landmarks[0];
    const scale = Math.max(0.04, dist2(wrist, landmarks[9]));
    const tips = [8, 12, 16, 20];
    const pips = [6, 10, 14, 18];
    let extendedCount = 0;
    for (let i = 0; i < tips.length; i++) {
      if (dist2(wrist, landmarks[tips[i]]) > dist2(wrist, landmarks[pips[i]]) * 1.06) {
        extendedCount += 1;
      }
    }
    const width = dist2(landmarks[5], landmarks[17]) / scale;
    return extendedCount >= 3 && width > 0.35;
  }

  function drawPalmOverlay(ctx, w, h, landmarks, handedness, ready, verified, nowMs) {
    ctx.clearRect(0, 0, w, h);
    const pulse = 0.5 + 0.5 * Math.sin(nowMs / 320);
    const padX = Math.round(w * 0.22);
    const padY = Math.round(h * 0.14);
    const bw = w - padX * 2;
    const bh = h - padY * 2;
    const color = verified ? "#4ade80" : ready ? "#34d399" : "#22d3ee";

    ctx.save();
    ctx.strokeStyle = color;
    ctx.lineWidth = verified ? 3.4 : 2.4;
    ctx.shadowColor = ready || verified ? "rgba(52,211,153,0.75)" : "rgba(34,211,238,0.45)";
    ctx.shadowBlur = 10 + pulse * 5;
    if (!verified) ctx.setLineDash([8, 6]);
    ctx.beginPath();
    ctx.roundRect(padX, padY, bw, bh, 18);
    ctx.stroke();
    ctx.setLineDash([]);

    if (landmarks && landmarks.length === 21) {
      ctx.lineWidth = 2.8;
      ctx.strokeStyle = verified ? "#4ade80" : "#34d399";
      for (const [a, b] of PALM_BONES) {
        ctx.beginPath();
        ctx.moveTo((1 - landmarks[a].x) * w, landmarks[a].y * h);
        ctx.lineTo((1 - landmarks[b].x) * w, landmarks[b].y * h);
        ctx.stroke();
      }
      for (const idx of [0, 1, 2, 5, 9, 13, 17]) {
        const p = landmarks[idx];
        ctx.beginPath();
        ctx.arc((1 - p.x) * w, p.y * h, 4.5, 0, Math.PI * 2);
        ctx.fillStyle = verified ? "#bbf7d0" : "#6ee7b7";
        ctx.fill();
      }
    }

    const label = verified
      ? `${handedness ? handedness.toUpperCase() + " " : ""}PALM VERIFIED`
      : ready
      ? `${handedness ? handedness.toUpperCase() + " " : ""}PALM DETECTED`
      : "SHOW OPEN PALM IN FRAME";
    ctx.shadowBlur = 0;
    ctx.font = "700 11px 'Segoe UI', system-ui, sans-serif";
    const tw = ctx.measureText(label).width + 18;
    const tx = w / 2 - tw / 2;
    const ty = Math.max(6, padY - 12);
    ctx.fillStyle = verified ? "rgba(16,185,129,0.92)" : "rgba(4,15,18,0.88)";
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.3;
    ctx.beginPath();
    ctx.roundRect(tx, ty, tw, 22, 999);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = verified ? "#021a12" : "#d1fae5";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(label, w / 2, ty + 11.5);
    ctx.restore();
  }

  class PalmEngine {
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
      this.lastHand = null;
      this.lastHandedness = null;
      this.lastMotion = 0;
      this.prevWrist = null;
      this.verified = false;
      this.holdStartMs = null;
      this._sessionToken = 0;
    }

    async start() {
      const token = ++this._sessionToken;
      this.stopLoop();
      this.verified = false;
      this.holdStartMs = null;
      if (!window.FacePayGesture || !window.FacePayGesture.preload) {
        throw new Error("Hand Landmarker module not loaded.");
      }
      this.landmarker = await window.FacePayGesture.preload();
      if (token !== this._sessionToken) return;
      this.running = true;
      this.lastVideoTime = -1;
      const tick = () => {
        if (!this.running || token !== this._sessionToken) return;
        this._tick();
        this.rafId = requestAnimationFrame(tick);
      };
      this.rafId = requestAnimationFrame(tick);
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
      const vw = this.videoEl.videoWidth || 640;
      const vh = this.videoEl.videoHeight || 480;
      if (this.canvasEl && (this.canvasEl.width !== vw || this.canvasEl.height !== vh)) {
        this.canvasEl.width = vw;
        this.canvasEl.height = vh;
      }
      const now = performance.now();
      if (this.videoEl.currentTime !== this.lastVideoTime) {
        this.lastVideoTime = this.videoEl.currentTime;
        try {
          const res = this.landmarker.detectForVideo(this.videoEl, now);
          if (res && res.landmarks && res.landmarks.length > 0) {
            this.lastHand = res.landmarks[0];
            // Mirror handedness for selfie-flipped video
            const rawCat =
              res.handednesses && res.handednesses[0] && res.handednesses[0][0]
                ? res.handednesses[0][0].categoryName
                : null;
            this.lastHandedness = rawCat === "Left" ? "Right" : rawCat === "Right" ? "Left" : rawCat;
            if (this.prevWrist) {
              this.lastMotion = dist2(this.prevWrist, this.lastHand[0]);
            }
            this.prevWrist = { x: this.lastHand[0].x, y: this.lastHand[0].y };
          } else {
            this.lastHand = null;
            this.lastHandedness = null;
          }
        } catch (_) {}
      }

      const open = Boolean(this.lastHand && isPalmOpenEnough(this.lastHand));
      if (open && !this.verified) {
        if (this.holdStartMs === null) this.holdStartMs = now;
      } else if (!open) {
        this.holdStartMs = null;
      }
      const progress = this.holdStartMs ? Math.min(1, (now - this.holdStartMs) / 900) : 0;
      if (this.ctx) {
        drawPalmOverlay(this.ctx, vw, vh, this.lastHand, this.lastHandedness, open, this.verified, now);
      }
      this.onStatus({
        handDetected: Boolean(this.lastHand),
        palmOpen: open,
        handedness: this.lastHandedness,
        progress,
        motion: this.lastMotion,
        verified: this.verified,
        descriptor: open ? extractPalmGeometryEmbedding(this.lastHand) : null,
      });
    }

    capturePalmSnapshot() {
      if (!this.lastHand || !isPalmOpenEnough(this.lastHand)) {
        throw new Error("Show your open left or right palm clearly inside the green frame.");
      }
      const descriptor = extractPalmGeometryEmbedding(this.lastHand);
      if (!descriptor) throw new Error("Unable to extract palm geometry signature.");
      this.verified = true;
      return {
        descriptor,
        handedness: this.lastHandedness || "UNKNOWN",
        embedding_type: "MEDIAPIPE_PALM_64D",
        motion: Number(this.lastMotion.toFixed(4)),
      };
    }
  }

  window.FacePayPalm = {
    PalmEngine,
    extractPalmGeometryEmbedding,
    isPalmOpenEnough,
  };
})();
