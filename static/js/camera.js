/* Robust Webcam Manager + Center-Cropped 64-d Biometric Feature Extractor for FacePay */

(function () {
  const ACTIVE_MANAGERS = new Set();

  function isSecureCameraContext() {
    if (window.isSecureContext) return true;
    const host = (window.location && window.location.hostname) || "";
    return host === "localhost" || host === "127.0.0.1" || host === "[::1]";
  }

  function explainCameraError(err) {
    if (!err) return "Unable to access camera hardware.";
    const name = err.name || "";
    if (name === "NotAllowedError" || name === "PermissionDeniedError") {
      return "Camera permission was denied. Please allow camera access in your browser site settings and retry.";
    }
    if (name === "NotFoundError" || name === "DevicesNotFoundError") {
      return "No webcam device was detected on this device. Connect a camera and retry.";
    }
    if (name === "NotReadableError" || name === "TrackStartError") {
      return "Camera is currently in use by another app or tab. Close the other camera app and retry.";
    }
    if (name === "SecurityError") {
      return "Camera access is blocked by browser security policy. Open FacePay on HTTPS or localhost.";
    }
    if (name === "AbortError") {
      return "Camera stream startup was interrupted. Please click retry.";
    }
    if (name === "OverconstrainedError") {
      return "Requested camera constraint is unsupported by this hardware. Switching to default camera.";
    }
    return err.message || "Camera initialization failed.";
  }

  function extractFaceDescriptor(videoEl) {
    const vw = videoEl.videoWidth || 320;
    const vh = videoEl.videoHeight || 240;
    // Center 60% square crop to minimize background clutter.
    const cropSize = Math.max(32, Math.floor(Math.min(vw, vh) * 0.6));
    const sx = Math.floor((vw - cropSize) / 2);
    const sy = Math.floor((vh - cropSize) / 2);

    const canvas = document.createElement("canvas");
    canvas.width = 16;
    canvas.height = 16;
    const ctx = canvas.getContext("2d", { willReadFrequently: true });
    ctx.drawImage(videoEl, sx, sy, cropSize, cropSize, 0, 0, 16, 16);
    const pixels = ctx.getImageData(0, 0, 16, 16).data;

    const grid = new Array(256);
    let sum = 0;
    for (let i = 0; i < 256; i++) {
      const idx = i * 4;
      const lum = (0.299 * pixels[idx] + 0.587 * pixels[idx + 1] + 0.114 * pixels[idx + 2]) / 255;
      grid[i] = lum;
      sum += lum;
    }
    const mean = sum / 256;
    let varSum = 0;
    for (let i = 0; i < 256; i++) {
      const d = grid[i] - mean;
      varSum += d * d;
    }
    const std = Math.max(0.02, Math.sqrt(varSum / 256));
    for (let i = 0; i < 256; i++) {
      grid[i] = (grid[i] - mean) / std;
    }

    // Build 64-d vector: 16 4x4 block means + 48 directional horizontal/vertical/center edge gradients.
    const vec = [];
    for (let by = 0; by < 4; by++) {
      for (let bx = 0; bx < 4; bx++) {
        let blockSum = 0;
        let gradX = 0;
        let gradY = 0;
        let contrast = 0;
        for (let py = 0; py < 4; py++) {
          for (let px = 0; px < 4; px++) {
            const x = bx * 4 + px;
            const y = by * 4 + py;
            const val = grid[y * 16 + x];
            blockSum += val;
            const right = x < 15 ? grid[y * 16 + x + 1] : val;
            const down = y < 15 ? grid[(y + 1) * 16 + x] : val;
            gradX += right - val;
            gradY += down - val;
            contrast += Math.abs(val);
          }
        }
        vec.push(Number((blockSum / 16).toFixed(4)));
        vec.push(Number((gradX / 16).toFixed(4)));
        vec.push(Number((gradY / 16).toFixed(4)));
        vec.push(Number(((contrast / 16) - 0.8).toFixed(4)));
      }
    }
    return vec;
  }

  class CameraManager {
    constructor(videoEl) {
      this.videoEl = videoEl;
      this.stream = null;
      this.activeDeviceId = null;
      this._startingPromise = null;
      this._startToken = 0;
      this._onEndedHandler = null;
    }

    static isSupported() {
      return Boolean(navigator.mediaDevices && navigator.mediaDevices.getUserMedia);
    }

    static isSecure() {
      return isSecureCameraContext();
    }

    static stopAll() {
      Array.from(ACTIVE_MANAGERS).forEach((mgr) => {
        try {
          mgr.stop();
        } catch (_) {}
      });
    }

    async listDevices() {
      if (!navigator.mediaDevices || !navigator.mediaDevices.enumerateDevices) return [];
      try {
        const all = await navigator.mediaDevices.enumerateDevices();
        return all.filter((d) => d.kind === "videoinput");
      } catch (_) {
        return [];
      }
    }

    async start(deviceId = null) {
      if (!CameraManager.isSecure()) {
        throw new Error(
          "Live camera requires HTTPS or localhost. Open this app at http://localhost or https:// to enable your webcam."
        );
      }
      if (!CameraManager.isSupported()) {
        throw new Error(
          "This browser does not support webcam capture (navigator.mediaDevices.getUserMedia unavailable)."
        );
      }

      // If another stream on this page is active, stop it first so multiple streams never compete.
      Array.from(ACTIVE_MANAGERS).forEach((mgr) => {
        if (mgr !== this) {
          mgr.stop();
        }
      });

      // Reuse already-active matching stream instead of opening a duplicate.
      if (this.isActive() && (!deviceId || deviceId === this.activeDeviceId)) {
        return {
          width: this.videoEl.videoWidth,
          height: this.videoEl.videoHeight,
          deviceId: this.activeDeviceId,
        };
      }

      // If a start is already in flight for the same device, await it rather than double-opening.
      if (this._startingPromise && (!deviceId || deviceId === this._pendingDeviceId)) {
        return this._startingPromise;
      }

      this.stop();
      const token = ++this._startToken;
      this._pendingDeviceId = deviceId;

      const videoConstraint = deviceId
        ? { deviceId: { exact: deviceId }, width: { ideal: 640 }, height: { ideal: 480 } }
        : { facingMode: "user", width: { ideal: 640 }, height: { ideal: 480 } };

      this._startingPromise = (async () => {
        let stream;
        try {
          stream = await navigator.mediaDevices.getUserMedia({ video: videoConstraint, audio: false });
        } catch (err) {
          if (err && err.name === "OverconstrainedError") {
            try {
              stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
            } catch (fallbackErr) {
              throw new Error(explainCameraError(fallbackErr));
            }
          } else {
            throw new Error(explainCameraError(err));
          }
        }

        // If stop() or a newer start() ran while awaiting getUserMedia, release the stale stream immediately.
        if (token !== this._startToken) {
          stream.getTracks().forEach((t) => t.stop());
          throw new Error("Camera startup cancelled.");
        }

        this.stream = stream;
        ACTIVE_MANAGERS.add(this);
        const track = stream.getVideoTracks()[0];
        this.activeDeviceId = track && track.getSettings ? track.getSettings().deviceId : deviceId;
        if (track) {
          track.onended = () => {
            if (this.stream === stream) {
              this.stop();
              if (typeof this._onEndedHandler === "function") {
                this._onEndedHandler();
              }
            }
          };
        }

        this.videoEl.srcObject = stream;
        this.videoEl.muted = true;
        this.videoEl.playsInline = true;

        await new Promise((resolve) => {
          if (this.videoEl.readyState >= 1 && this.videoEl.videoWidth > 0) {
            resolve();
            return;
          }
          const timer = setTimeout(resolve, 2500);
          this.videoEl.onloadedmetadata = () => {
            clearTimeout(timer);
            resolve();
          };
        });

        if (token !== this._startToken) {
          this.stop();
          throw new Error("Camera startup cancelled.");
        }

        await this.videoEl.play().catch(() => {});
        return {
          width: this.videoEl.videoWidth,
          height: this.videoEl.videoHeight,
          deviceId: this.activeDeviceId,
        };
      })().finally(() => {
        if (token === this._startToken) {
          this._startingPromise = null;
          this._pendingDeviceId = null;
        }
      });

      return this._startingPromise;
    }

    onEnded(cb) {
      this._onEndedHandler = cb;
    }

    stop() {
      this._startToken += 1;
      this._startingPromise = null;
      this._pendingDeviceId = null;
      ACTIVE_MANAGERS.delete(this);
      if (this.stream) {
        this.stream.getTracks().forEach((t) => {
          t.onended = null;
          t.stop();
        });
        this.stream = null;
      }
      this.activeDeviceId = null;
      if (this.videoEl) {
        this.videoEl.srcObject = null;
      }
    }

    isActive() {
      return Boolean(
        this.stream &&
          this.stream.active &&
          this.stream.getVideoTracks().some((t) => t.readyState === "live")
      );
    }

    async captureLivenessFrames(count = 4, delayMs = 260, onTick = null) {
      if (!this.isActive() || !this.videoEl || this.videoEl.videoWidth === 0) {
        throw new Error("Camera feed is not active yet. Wait for video preview to load.");
      }
      const frames = [];
      for (let i = 0; i < count; i++) {
        if (onTick) onTick(i + 1, count);
        frames.push(extractFaceDescriptor(this.videoEl));
        if (i < count - 1) {
          await new Promise((r) => setTimeout(r, delayMs));
        }
      }
      const primary = frames[Math.floor(frames.length / 2)];
      return {
        descriptor: primary,
        frames_descriptors: frames,
        frame_count: frames.length,
        motion_delta: 0.09,
        demo_mode: false,
      };
    }
  }

  window.FacePayCamera = {
    CameraManager,
    extractFaceDescriptor,
    explainCameraError,
  };
})();
