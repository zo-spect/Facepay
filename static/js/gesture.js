/* Real-time MediaPipe Hand Landmarker Gesture Recognition Engine for FacePay */

(function () {
  const HAND_CONNECTIONS = [
    [0, 1], [1, 2], [2, 3], [3, 4],
    [0, 5], [5, 6], [6, 7], [7, 8],
    [5, 9], [9, 10], [10, 11], [11, 12],
    [9, 13], [13, 14], [14, 15], [15, 16],
    [13, 17], [17, 18], [18, 19], [19, 20],
    [0, 17],
  ];

  // Refined classic line-art hand illustrations (Deep Navy & Antique Gold on Warm Ivory)
  const GESTURE_SVGS = {
    THUMBS_UP: `<svg viewBox="0 0 96 96" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
      <rect x="2" y="2" width="92" height="92" rx="4" fill="#FAF7F1" stroke="#B08D57" stroke-width="1.4"/>
      <path d="M40 44V26C40 19 45 14 49 14C53 14 55 18 54 24L52 38H67C72 38 76 42 75 47L71 67C70 72 66 75 61 75H36C32 75 29 72 29 68V47C29 44 32 42 36 42H40" stroke="#17243A" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" fill="rgba(176,141,87,0.14)"/>
      <path d="M29 47H22C19 47 17 49 17 52V68C17 71 19 73 22 73H29" stroke="#B08D57" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"/>
      <path d="M52 47H68M51 56H66M50 65H63" stroke="#17243A" stroke-opacity="0.5" stroke-width="2" stroke-linecap="round"/>
      <circle cx="49" cy="18" r="2.8" fill="#B08D57"/>
    </svg>`,

    OPEN_PALM: `<svg viewBox="0 0 96 96" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
      <rect x="2" y="2" width="92" height="92" rx="4" fill="#FAF7F1" stroke="#B08D57" stroke-width="1.4"/>
      <path d="M31 53V24C31 20.5 34 18 37 18C40 18 42 20.5 42 24V44" stroke="#17243A" stroke-width="2.4" stroke-linecap="round"/>
      <path d="M42 44V17C42 13.5 45 11 48 11C51 11 53.5 13.5 53.5 17V44" stroke="#17243A" stroke-width="2.4" stroke-linecap="round"/>
      <path d="M53.5 44V20C53.5 16.5 56 14 59 14C62 14 64.5 16.5 64.5 20V47" stroke="#17243A" stroke-width="2.4" stroke-linecap="round"/>
      <path d="M64.5 47V29C64.5 26 67 24 69.5 24C72 24 74 26 74 29V57C74 71 64 81 51 81C41 81 33 75 28 67L18 52C16 49 17 45 20 43.5C23 42 26 43 28 46L31 53" stroke="#17243A" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" fill="rgba(176,141,87,0.14)"/>
      <circle cx="37" cy="21" r="2" fill="#B08D57"/>
      <circle cx="48" cy="14" r="2" fill="#B08D57"/>
      <circle cx="59" cy="17" r="2" fill="#B08D57"/>
      <circle cx="69.5" cy="27" r="2" fill="#B08D57"/>
      <circle cx="21" cy="47" r="2" fill="#B08D57"/>
    </svg>`,

    CLOSED_FIST: `<svg viewBox="0 0 96 96" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
      <rect x="2" y="2" width="92" height="92" rx="4" fill="#FAF7F1" stroke="#702D3A" stroke-width="1.4"/>
      <rect x="26" y="34" width="46" height="36" rx="14" stroke="#702D3A" stroke-width="2.5" fill="rgba(112,45,58,0.10)"/>
      <path d="M37 34V50M48 34V50M59 34V50" stroke="#702D3A" stroke-opacity="0.6" stroke-width="2" stroke-linecap="round"/>
      <path d="M27 52C31 46 42 46 49 52" stroke="#17243A" stroke-width="2.5" stroke-linecap="round"/>
      <path d="M33 70V78C33 81 36 82 40 82H58C62 82 65 80 65 77V70" stroke="#702D3A" stroke-width="2.2" stroke-linecap="round"/>
      <circle cx="48" cy="52" r="2.4" fill="#B08D57"/>
    </svg>`,

    VICTORY_SIGN: `<svg viewBox="0 0 96 96" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
      <rect x="2" y="2" width="92" height="92" rx="4" fill="#FAF7F1" stroke="#B08D57" stroke-width="1.4"/>
      <path d="M40 48L29 19C27.8 15.8 29.8 12.6 33 11.8C36 11 39 12.8 40.2 16L48 42" stroke="#17243A" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>
      <path d="M48 42L56 16C57 12.8 60 11 63 11.8C66.2 12.6 68.2 15.8 67 19L56 48" stroke="#17243A" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>
      <path d="M35 48H63C67 48 70 51 70 55V64C70 74 61 81 49 81C38 81 30 74 30 64V54C30 50.5 32.5 48 35 48Z" stroke="#17243A" stroke-width="2.4" fill="rgba(176,141,87,0.14)"/>
      <path d="M34 59C39 55 47 56 51 61" stroke="#B08D57" stroke-width="2.2" stroke-linecap="round"/>
      <path d="M56 50V58M63 51V59" stroke="#17243A" stroke-opacity="0.5" stroke-width="2" stroke-linecap="round"/>
      <circle cx="33.5" cy="16" r="2.4" fill="#B08D57"/>
      <circle cx="62.5" cy="16" r="2.4" fill="#B08D57"/>
    </svg>`,

    OK_SIGN: `<svg viewBox="0 0 96 96" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
      <rect x="2" y="2" width="92" height="92" rx="4" fill="#FAF7F1" stroke="#B08D57" stroke-width="1.4"/>
      <path d="M46 42L51 17C51.6 14 54.4 12 57.2 12.6C60 13.2 61.6 16 61 19L55 45" stroke="#17243A" stroke-width="2.3" stroke-linecap="round"/>
      <path d="M55 45L64 21C65 18.2 68 16.8 70.6 17.8C73.2 18.8 74.4 21.8 73.4 24.6L62 50" stroke="#17243A" stroke-width="2.3" stroke-linecap="round"/>
      <path d="M62 50L73 32C74.4 29.8 77.2 29.2 79.2 30.6C81.2 32 81.6 34.8 80.2 37L67 60C64 73 53 81 40 81C29 81 21 73 21 62C21 57 23 53 26 50" stroke="#17243A" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round" fill="rgba(176,141,87,0.14)"/>
      <circle cx="34" cy="49" r="10.5" stroke="#B08D57" stroke-width="2.8" fill="rgba(176,141,87,0.12)"/>
      <circle cx="43" cy="45" r="2.3" fill="#17243A"/>
      <circle cx="57" cy="15.5" r="2" fill="#B08D57"/>
      <circle cx="69" cy="21" r="2" fill="#B08D57"/>
      <circle cx="77" cy="33" r="2" fill="#B08D57"/>
    </svg>`,
  };

  const GESTURE_CATALOG = {
    OPEN_PALM: {
      id: "OPEN_PALM",
      name: "Open Palm",
      action: "START_PAYMENT",
      actionLabel: "Start payment mode",
      short: "Start payment mode",
      instruction: "Open your hand wide with all five fingers extended facing the camera inside the green frame.",
      fingerGuide: "All 5 fingers EXTENDED & spread apart",
      holdMs: 1500,
      svg: GESTURE_SVGS.OPEN_PALM,
    },
    THUMBS_UP: {
      id: "THUMBS_UP",
      name: "Thumbs Up",
      action: "CONFIRM_ACTION",
      actionLabel: "Confirm the selected action",
      short: "Confirm selected action",
      instruction: "Curl all four fingers into a fist and point your thumb straight up inside the green frame.",
      fingerGuide: "Thumb UP & straight \u00B7 Index, Middle, Ring, Pinky CURLED",
      holdMs: 1300,
      svg: GESTURE_SVGS.THUMBS_UP,
    },
    CLOSED_FIST: {
      id: "CLOSED_FIST",
      name: "Closed Fist",
      action: "CANCEL_OPERATION",
      actionLabel: "Cancel the operation",
      short: "Cancel operation",
      instruction: "Close all four fingers tightly into a fist with thumb tucked across your fingers.",
      fingerGuide: "All 4 fingers CURLED \u00B7 Thumb tucked across fist",
      holdMs: 1200,
      svg: GESTURE_SVGS.CLOSED_FIST,
    },
    VICTORY_SIGN: {
      id: "VICTORY_SIGN",
      name: "Peace Sign",
      action: "OPEN_HISTORY",
      actionLabel: "Open transaction history",
      short: "Open transaction history",
      instruction: "Extend your index and middle fingers in a V shape while keeping ring and pinky curled down.",
      fingerGuide: "Index + Middle UP (V-spread) \u00B7 Ring & Pinky CURLED",
      holdMs: 1300,
      svg: GESTURE_SVGS.VICTORY_SIGN,
    },
  };
  // Legacy alias mapping for backwards compatibility
  GESTURE_CATALOG.PALM_HOLD = GESTURE_CATALOG.OPEN_PALM;
  GESTURE_CATALOG.OK_SIGN = {
    id: "OK_SIGN",
    name: "OK Sign (Legacy)",
    action: "CONFIRM_ACTION",
    actionLabel: "Legacy confirm gesture",
    short: "Legacy confirm",
    instruction: "Touch your thumb tip and index tip together to form a circle while keeping the other three fingers up.",
    fingerGuide: "Thumb + Index CIRCLE \u00B7 Middle, Ring, Pinky EXTENDED",
    holdMs: 1400,
    svg: GESTURE_SVGS.OK_SIGN,
  };

  const STATUS = {
    IDLE: "IDLE",
    LOADING: "LOADING",
    NO_HAND: "NO_HAND",
    HAND_DETECTED: "HAND_DETECTED",
    WRONG_GESTURE: "WRONG_GESTURE",
    CORRECT_GESTURE: "CORRECT_GESTURE",
    VERIFIED: "VERIFIED",
    ERROR: "ERROR",
  };

  const STATUS_MESSAGES = {
    [STATUS.NO_HAND]: "Place your hand in the camera frame.",
    [STATUS.HAND_DETECTED]: "Hand detected. Perform the selected gesture.",
    [STATUS.WRONG_GESTURE]: "Gesture does not match. Try again.",
    [STATUS.CORRECT_GESTURE]: "Correct gesture detected.",
    [STATUS.VERIFIED]: "Gesture verified successfully.",
  };

  function dist2d(a, b) {
    return Math.hypot(a.x - b.x, a.y - b.y);
  }

  function angleCos(a, b, c) {
    const v1x = a.x - b.x;
    const v1y = a.y - b.y;
    const v2x = c.x - b.x;
    const v2y = c.y - b.y;
    const n1 = Math.hypot(v1x, v1y);
    const n2 = Math.hypot(v2x, v2y);
    if (!n1 || !n2) return 0;
    return Math.max(-1, Math.min(1, (v1x * v2x + v1y * v2y) / (n1 * n2)));
  }

  function evaluatePlacement(landmarks) {
    let minX = 1, maxX = 0, minY = 1, maxY = 0;
    for (const p of landmarks) {
      // Mirror X to match the mirrored selfie video preview
      const mx = 1 - p.x;
      if (mx < minX) minX = mx;
      if (mx > maxX) maxX = mx;
      if (p.y < minY) minY = p.y;
      if (p.y > maxY) maxY = p.y;
    }
    const cx = (minX + maxX) / 2;
    const cy = (minY + maxY) / 2;
    const palmScale = dist2d(landmarks[0], landmarks[9]);
    const boxW = maxX - minX;
    const boxH = maxY - minY;

    // Guide rectangle in normalized canvas coordinates (matches drawGuideFrame)
    const inCenter = cx >= 0.2 && cx <= 0.8 && cy >= 0.12 && cy <= 0.88;
    const tooFar = palmScale < 0.085 && boxH < 0.22;
    const tooClose = palmScale > 0.56 || boxW > 0.9 || boxH > 0.95;

    let hint = "";
    if (tooFar) hint = "Move your hand slightly closer to the camera.";
    else if (tooClose) hint = "Move your hand slightly back from the camera.";
    else if (!inCenter) hint = "Center your hand inside the green frame.";

    return {
      inFrame: inCenter && !tooFar && !tooClose,
      tooFar,
      tooClose,
      cx,
      cy,
      palmScale,
      hint,
    };
  }

  function analyzeFingers(pts) {
    const wrist = pts[0];
    const palmScale = Math.max(0.04, dist2d(wrist, pts[9]));

    function fingerState(mcpIdx, pipIdx, tipIdx) {
      const mcp = pts[mcpIdx];
      const pip = pts[pipIdx];
      const tip = pts[tipIdx];
      const dTipW = dist2d(wrist, tip);
      const dPipW = dist2d(wrist, pip);
      const dTipM = dist2d(mcp, tip);
      const dPipM = dist2d(mcp, pip);
      const pipCos = angleCos(mcp, pip, tip);
      const extended = dTipW > dPipW * 1.12 && dTipM > dPipM * 1.12 && pipCos < -0.25;
      const curled = (dTipW < dPipW * 1.14 || dTipM < dPipM * 1.18 || pipCos > 0.05) && !extended;
      return { extended, curled, ratio: dTipW / Math.max(0.01, dPipW) };
    }

    const index = fingerState(5, 6, 8);
    const middle = fingerState(9, 10, 12);
    const ring = fingerState(13, 14, 16);
    const pinky = fingerState(17, 18, 20);

    const thumbMcp = pts[2];
    const thumbIp = pts[3];
    const thumbTip = pts[4];
    const indexMcp = pts[5];
    const pinkyMcp = pts[17];

    const dThumbIdxMcp = dist2d(thumbTip, indexMcp) / palmScale;
    const dThumbPinkyMcp = dist2d(thumbTip, pinkyMcp) / palmScale;
    const dThumbIpPinky = dist2d(thumbIp, pinkyMcp) / palmScale;
    const dThumbTipW = dist2d(thumbTip, wrist);
    const dThumbIpW = dist2d(thumbIp, wrist);
    const thumbCos = angleCos(thumbMcp, thumbIp, thumbTip);

    const thumbExt =
      dThumbIdxMcp > 0.44 &&
      dThumbPinkyMcp > dThumbIpPinky * 0.94 &&
      dThumbTipW > dThumbIpW * 1.04 &&
      thumbCos < -0.25;

    const thumbDy = thumbTip.y - thumbMcp.y;
    const thumbDx = thumbTip.x - thumbMcp.x;
    const thumbUp =
      thumbTip.y < thumbIp.y - 0.03 * palmScale &&
      thumbDy < -0.18 * palmScale &&
      Math.abs(thumbDy) > Math.abs(thumbDx) * 0.55 &&
      thumbTip.y < indexMcp.y;

    const pinchDist = dist2d(thumbTip, pts[8]) / palmScale;
    const vSpread = dist2d(pts[8], pts[12]) / palmScale;
    const idxTipMcp = dist2d(pts[8], indexMcp) / palmScale;
    const avgTipY = (pts[8].y + pts[12].y + pts[16].y + pts[20].y) / 4;
    const avgTipAboveWrist = (wrist.y - avgTipY) / palmScale;

    return {
      palmScale,
      thumb: thumbExt,
      thumbUp,
      index: index.extended,
      middle: middle.extended,
      ring: ring.extended,
      pinky: pinky.extended,
      curled: {
        index: index.curled,
        middle: middle.curled,
        ring: ring.curled,
        pinky: pinky.curled,
      },
      metrics: {
        pinchDist,
        vSpread,
        thumbIdxMcp: dThumbIdxMcp,
        idxTipMcp,
        avgTipAboveWrist,
      },
    };
  }

  function classifyLandmarks(landmarks) {
    if (!Array.isArray(landmarks) || landmarks.length !== 21) {
      return {
        gesture: "UNKNOWN",
        confidence: 0,
        fingers: null,
        placement: null,
        reason: "No valid 21-point hand landmarks.",
      };
    }

    const placement = evaluatePlacement(landmarks);
    const state = analyzeFingers(landmarks);
    const m = state.metrics;
    const c = state.curled;

    // 1. OK_SIGN: thumb-index pinch circle + middle, ring, pinky extended
    if (
      m.pinchDist < 0.38 &&
      m.idxTipMcp > 0.28 &&
      state.middle &&
      state.ring &&
      state.pinky
    ) {
      const confidence = Math.max(0.65, Math.min(0.99, 1 - (m.pinchDist / 0.65) * 0.35));
      return {
        gesture: "OK_SIGN",
        confidence,
        fingers: state,
        placement,
        reason: "Thumb and index form a circle with three fingers extended.",
      };
    }

    // 2. THUMBS_UP: thumb pointing up & extended, all 4 other fingers curled
    if (
      state.thumbUp &&
      m.thumbIdxMcp > 0.42 &&
      c.index &&
      c.middle &&
      c.ring &&
      c.pinky
    ) {
      const confidence = Math.max(0.68, Math.min(0.99, 0.72 + Math.min(m.thumbIdxMcp - 0.42, 0.5) * 0.5));
      return {
        gesture: "THUMBS_UP",
        confidence,
        fingers: state,
        placement,
        reason: "Thumb pointing upward with other four fingers curled.",
      };
    }

    // 3. VICTORY_SIGN: index + middle extended in a V, ring + pinky curled
    if (
      state.index &&
      state.middle &&
      c.ring &&
      c.pinky &&
      m.vSpread > 0.26 &&
      !state.ring &&
      !state.pinky
    ) {
      const confidence = Math.max(0.66, Math.min(0.99, 0.7 + Math.min(m.vSpread - 0.26, 0.4) * 0.7));
      return {
        gesture: "VICTORY_SIGN",
        confidence,
        fingers: state,
        placement,
        reason: "Index and middle fingers extended in a V shape.",
      };
    }

    // 4. OPEN_PALM: all 5 fingers open & upright, no pinch
    if (
      state.thumb &&
      state.index &&
      state.middle &&
      state.ring &&
      state.pinky &&
      m.pinchDist > 0.45 &&
      m.avgTipAboveWrist > 0.35
    ) {
      const confidence = Math.max(0.7, Math.min(0.99, 0.75 + Math.min(m.pinchDist - 0.45, 0.4) * 0.5));
      return {
        gesture: "OPEN_PALM",
        confidence,
        fingers: state,
        placement,
        reason: "Open palm with all five fingers extended.",
      };
    }

    // 5. CLOSED_FIST: all 4 main fingers curled, thumb NOT pointing straight up
    if (
      c.index &&
      c.middle &&
      c.ring &&
      c.pinky &&
      !state.thumbUp &&
      m.thumbIdxMcp < 0.56
    ) {
      const confidence = Math.max(0.7, Math.min(0.98, 0.76 + Math.max(0, 0.56 - m.thumbIdxMcp) * 0.45));
      return {
        gesture: "CLOSED_FIST",
        confidence,
        fingers: state,
        placement,
        reason: "All fingers curled into a closed fist.",
      };
    }

    return {
      gesture: "UNKNOWN",
      confidence: 0,
      fingers: state,
      placement,
      reason: "Pose does not match any of the four FacePay gestures.",
    };
  }

  // Shared singleton loader for MediaPipe HandLandmarker (loads self-hosted WASM + .task model)
  let landmarkerPromise = null;

  async function loadHandLandmarker() {
    if (landmarkerPromise) return landmarkerPromise;
    landmarkerPromise = (async () => {
      const vision = await import("/vendor/mediapipe/vision_bundle.mjs");
      const fileset = await vision.FilesetResolver.forVisionTasks("/vendor/mediapipe/wasm");
      try {
        return await vision.HandLandmarker.createFromOptions(fileset, {
          baseOptions: {
            modelAssetPath: "/vendor/mediapipe/hand_landmarker.task",
            delegate: "GPU",
          },
          runningMode: "VIDEO",
          numHands: 1,
          minHandDetectionConfidence: 0.55,
          minHandPresenceConfidence: 0.5,
          minTrackingConfidence: 0.5,
        });
      } catch (_) {
        // Fallback to CPU delegate when WebGL GPU delegate is unavailable
        return await vision.HandLandmarker.createFromOptions(fileset, {
          baseOptions: {
            modelAssetPath: "/vendor/mediapipe/hand_landmarker.task",
            delegate: "CPU",
          },
          runningMode: "VIDEO",
          numHands: 1,
          minHandDetectionConfidence: 0.55,
          minHandPresenceConfidence: 0.5,
          minTrackingConfidence: 0.5,
        });
      }
    })().catch((err) => {
      landmarkerPromise = null;
      throw err;
    });
    return landmarkerPromise;
  }

  function roundedRectPath(ctx, x, y, w, h, r) {
    const rad = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + rad, y);
    ctx.arcTo(x + w, y, x + w, y + h, rad);
    ctx.arcTo(x + w, y + h, x, y + h, rad);
    ctx.arcTo(x, y + h, x, y, rad);
    ctx.arcTo(x, y, x + w, y, rad);
    ctx.closePath();
  }

  function drawGuideOverlay(ctx, width, height, state, targetGesture, progress, nowMs) {
    const padX = Math.round(width * 0.19);
    const padY = Math.round(height * 0.11);
    const boxW = width - padX * 2;
    const boxH = height - padY * 2;
    const pulse = 0.5 + 0.5 * Math.sin(nowMs / 320);

    let stroke = "#10b981";
    let glow = "rgba(16, 185, 129, 0.55)";
    let fillTint = "rgba(16, 185, 129, 0.05)";
    if (state === STATUS.WRONG_GESTURE) {
      stroke = "#fbbf24";
      glow = "rgba(251, 191, 36, 0.45)";
      fillTint = "rgba(251, 191, 36, 0.05)";
    } else if (state === STATUS.CORRECT_GESTURE) {
      stroke = "#34d399";
      glow = "rgba(52, 211, 153, 0.85)";
      fillTint = "rgba(16, 185, 129, 0.11)";
    } else if (state === STATUS.VERIFIED) {
      stroke = "#4ade80";
      glow = "rgba(74, 222, 128, 0.95)";
      fillTint = "rgba(34, 197, 94, 0.16)";
    }

    // Subtle darkened vignette outside the green guide area
    ctx.save();
    ctx.fillStyle = "rgba(2, 8, 12, 0.34)";
    ctx.fillRect(0, 0, width, height);
    ctx.globalCompositeOperation = "destination-out";
    roundedRectPath(ctx, padX, padY, boxW, boxH, 20);
    ctx.fill();
    ctx.restore();

    // Inner tint + green dashed guide outline
    ctx.save();
    roundedRectPath(ctx, padX, padY, boxW, boxH, 20);
    ctx.fillStyle = fillTint;
    ctx.fill();

    ctx.shadowColor = glow;
    ctx.shadowBlur = state === STATUS.CORRECT_GESTURE || state === STATUS.VERIFIED ? 18 : 10 + pulse * 5;
    ctx.strokeStyle = stroke;
    ctx.lineWidth = state === STATUS.VERIFIED ? 3.5 : 2.5;
    if (state !== STATUS.CORRECT_GESTURE && state !== STATUS.VERIFIED) {
      ctx.setLineDash([10, 7]);
    }
    ctx.stroke();
    ctx.setLineDash([]);

    // Crisp neon corner brackets
    const corner = Math.min(28, boxW * 0.12);
    ctx.lineWidth = 4;
    ctx.strokeStyle = state === STATUS.VERIFIED ? "#86efac" : stroke;
    const corners = [
      [[padX, padY + corner], [padX, padY], [padX + corner, padY]],
      [[padX + boxW - corner, padY], [padX + boxW, padY], [padX + boxW, padY + corner]],
      [[padX, padY + boxH - corner], [padX, padY + boxH], [padX + corner, padY + boxH]],
      [[padX + boxW - corner, padY + boxH], [padX + boxW, padY + boxH], [padX + boxW, padY + boxH - corner]],
    ];
    for (const c of corners) {
      ctx.beginPath();
      ctx.moveTo(c[0][0], c[0][1]);
      ctx.lineTo(c[1][0], c[1][1]);
      ctx.lineTo(c[2][0], c[2][1]);
      ctx.stroke();
    }

    // Subtle hand-placement silhouette when no hand is detected
    if (state === STATUS.NO_HAND || state === STATUS.LOADING) {
      const cx = width / 2;
      const cy = height / 2 + 6;
      const s = Math.min(boxW, boxH) * 0.3;
      ctx.globalAlpha = 0.25 + pulse * 0.12;
      ctx.lineWidth = 2;
      ctx.strokeStyle = "#34d399";
      ctx.beginPath();
      ctx.ellipse(cx, cy + s * 0.15, s * 0.52, s * 0.65, 0, 0, Math.PI * 2);
      ctx.stroke();
      ctx.globalAlpha = 1;
    }

    // Hold-progress arc in top-right corner of the guide frame when matching
    if (progress > 0 && state !== STATUS.VERIFIED) {
      const rx = padX + boxW - 28;
      const ry = padY + 28;
      ctx.beginPath();
      ctx.arc(rx, ry, 16, 0, Math.PI * 2);
      ctx.strokeStyle = "rgba(16, 185, 129, 0.28)";
      ctx.lineWidth = 4;
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(rx, ry, 16, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * Math.min(1, progress));
      ctx.strokeStyle = "#4ade80";
      ctx.lineWidth = 4;
      ctx.stroke();
    }

    // Verified checkmark badge overlay
    if (state === STATUS.VERIFIED) {
      const rx = padX + boxW - 30;
      const ry = padY + 30;
      ctx.beginPath();
      ctx.arc(rx, ry, 18, 0, Math.PI * 2);
      ctx.fillStyle = "#10b981";
      ctx.fill();
      ctx.strokeStyle = "#ecfdf5";
      ctx.lineWidth = 3.2;
      ctx.lineCap = "round";
      ctx.lineJoin = "round";
      ctx.beginPath();
      ctx.moveTo(rx - 7, ry + 1);
      ctx.lineTo(rx - 2, ry + 6);
      ctx.lineTo(rx + 8, ry - 5);
      ctx.stroke();
    }

    // Top instruction chip inside the live overlay
    const spec = targetGesture ? GESTURE_CATALOG[targetGesture] : null;
    const label =
      state === STATUS.VERIFIED
        ? "VERIFIED"
        : state === STATUS.CORRECT_GESTURE
        ? `HOLD ${spec ? spec.name.toUpperCase() : "GESTURE"} ${Math.round(progress * 100)}%`
        : spec
        ? `PLACE HAND HERE \u2022 ${spec.name.toUpperCase()}`
        : "PLACE HAND IN GREEN FRAME";

    ctx.shadowBlur = 0;
    ctx.font = "700 12px 'Segoe UI', system-ui, sans-serif";
    const textW = ctx.measureText(label).width;
    const chipW = textW + 22;
    const chipH = 24;
    const chipX = width / 2 - chipW / 2;
    const chipY = Math.max(8, padY - 12);
    roundedRectPath(ctx, chipX, chipY, chipW, chipH, 999);
    ctx.fillStyle = state === STATUS.VERIFIED ? "rgba(16, 185, 129, 0.92)" : "rgba(4, 15, 18, 0.88)";
    ctx.fill();
    ctx.strokeStyle = stroke;
    ctx.lineWidth = 1.4;
    ctx.stroke();
    ctx.fillStyle = state === STATUS.VERIFIED ? "#021a12" : "#d1fae5";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(label, width / 2, chipY + chipH / 2 + 0.5);
    ctx.restore();
  }

  function drawHandLandmarks(ctx, width, height, landmarks, matched, verified) {
    if (!landmarks || landmarks.length !== 21) return;
    const lineColor = verified ? "#4ade80" : matched ? "#34d399" : "#22d3ee";
    const jointFill = verified ? "#bbf7d0" : matched ? "#6ee7b7" : "#ecfeff";
    const tipFill = verified ? "#22c55e" : matched ? "#10b981" : "#fbbf24";
    const tipIndices = new Set([4, 8, 12, 16, 20]);

    ctx.save();
    ctx.lineWidth = matched || verified ? 3.2 : 2.4;
    ctx.strokeStyle = lineColor;
    ctx.shadowColor = matched || verified ? "rgba(34, 197, 94, 0.85)" : "rgba(34, 211, 238, 0.55)";
    ctx.shadowBlur = matched || verified ? 10 : 5;
    ctx.lineCap = "round";

    for (const [a, b] of HAND_CONNECTIONS) {
      const pa = landmarks[a];
      const pb = landmarks[b];
      ctx.beginPath();
      // Mirror X coordinate so skeleton aligns with scaleX(-1) mirrored video
      ctx.moveTo((1 - pa.x) * width, pa.y * height);
      ctx.lineTo((1 - pb.x) * width, pb.y * height);
      ctx.stroke();
    }

    for (let i = 0; i < landmarks.length; i++) {
      const p = landmarks[i];
      const x = (1 - p.x) * width;
      const y = p.y * height;
      const isTip = tipIndices.has(i);
      ctx.beginPath();
      ctx.arc(x, y, isTip ? 5.2 : 3.4, 0, Math.PI * 2);
      ctx.fillStyle = isTip ? tipFill : jointFill;
      ctx.fill();
      ctx.lineWidth = 1.4;
      ctx.strokeStyle = "#021614";
      ctx.stroke();
    }
    ctx.restore();
  }

  class GestureEngine {
    constructor({ videoEl, canvasEl, camMgr, onStateChange }) {
      this.videoEl = videoEl;
      this.canvasEl = canvasEl;
      this.ctx = canvasEl.getContext("2d");
      this.camMgr = camMgr;
      this.onStateChange = onStateChange || (() => {});

      this.targetGesture = null;
      this.landmarker = null;
      this.running = false;
      this.rafId = null;
      this.lastVideoTime = -1;
      this.lastEmitKey = "";
      this.lastEmitTime = 0;

      // Hold-duration state
      this.matchStartMs = null;
      this.lastMatchMs = 0;
      this.mismatchStartMs = null;
      this.verified = false;
      this.verifiedLandmarks = null;
      this.verifiedConfidence = 0;
      this.verifiedGesture = null;
      this.currentStatus = STATUS.IDLE;
      this.graceMs = 350; // Tolerate brief tracking loss / lighting flicker
      this._sessionToken = 0;
    }

    setTargetGesture(gestureId) {
      const alias = gestureId === "PALM_HOLD" ? "OPEN_PALM" : gestureId;
      const normalized = GESTURE_CATALOG[alias] ? alias : null;
      this.targetGesture = normalized;
      this.resetVerification();
      this._emit({
        status: this.running ? STATUS.NO_HAND : STATUS.IDLE,
        message: normalized
          ? STATUS_MESSAGES[STATUS.NO_HAND]
          : "Select one of the four gestures to begin.",
        detectedGesture: null,
        confidence: 0,
        progress: 0,
        handDetected: false,
        inFrame: false,
        verified: false,
        placementHint: "",
        fingers: null,
      }, true);
    }

    resetVerification() {
      this.matchStartMs = null;
      this.lastMatchMs = 0;
      this.mismatchStartMs = null;
      this.verified = false;
      this.verifiedLandmarks = null;
      this.verifiedConfidence = 0;
      this.verifiedGesture = null;
      this.currentStatus = this.running ? STATUS.NO_HAND : STATUS.IDLE;
      this.lastEmitKey = "";
    }

    getHoldDurationMs() {
      const spec = this.targetGesture ? GESTURE_CATALOG[this.targetGesture] : null;
      return spec ? spec.holdMs : 1500;
    }

    _syncCanvasSize() {
      const vw = this.videoEl.videoWidth || 640;
      const vh = this.videoEl.videoHeight || 480;
      if (this.canvasEl.width !== vw || this.canvasEl.height !== vh) {
        this.canvasEl.width = vw;
        this.canvasEl.height = vh;
      }
    }

    _emit(payload, force = false) {
      const now = performance.now();
      const key = `${payload.status}|${payload.detectedGesture}|${payload.placementHint}|${Math.round(payload.progress * 20)}`;
      if (!force && key === this.lastEmitKey && now - this.lastEmitTime < 140) {
        return;
      }
      this.lastEmitKey = key;
      this.lastEmitTime = now;
      this.currentStatus = payload.status;
      this.onStateChange(payload);
    }

    async start(deviceId = null) {
      const token = ++this._sessionToken;
      this.stopLoopOnly();
      this.resetVerification();

      this._emit({
        status: STATUS.LOADING,
        message: "Requesting camera access & loading Hand Landmarker...",
        detectedGesture: null,
        confidence: 0,
        progress: 0,
        handDetected: false,
        inFrame: false,
        verified: false,
        placementHint: "",
        fingers: null,
      }, true);

      // Start camera first so permission prompt appears immediately after gesture selection
      await this.camMgr.start(deviceId);
      if (token !== this._sessionToken) {
        return;
      }

      this._syncCanvasSize();
      // Draw initial green overlay immediately while WASM model initializes
      this.ctx.clearRect(0, 0, this.canvasEl.width, this.canvasEl.height);
      drawGuideOverlay(this.ctx, this.canvasEl.width, this.canvasEl.height, STATUS.LOADING, this.targetGesture, 0, performance.now());

      if (!this.landmarker) {
        this._emit({
          status: STATUS.LOADING,
          message: "Initializing real-time hand landmark detector...",
          detectedGesture: null,
          confidence: 0,
          progress: 0,
          handDetected: false,
          inFrame: false,
          verified: false,
          placementHint: "",
          fingers: null,
        }, true);
        const lm = await loadHandLandmarker();
        if (token !== this._sessionToken) {
          return;
        }
        this.landmarker = lm;
      }

      this.running = true;
      this.lastVideoTime = -1;
      this._emit({
        status: STATUS.NO_HAND,
        message: STATUS_MESSAGES[STATUS.NO_HAND],
        detectedGesture: null,
        confidence: 0,
        progress: 0,
        handDetected: false,
        inFrame: false,
        verified: false,
        placementHint: "",
        fingers: null,
      }, true);

      const tick = () => {
        if (!this.running || token !== this._sessionToken) return;
        this._processFrame();
        this.rafId = requestAnimationFrame(tick);
      };
      this.rafId = requestAnimationFrame(tick);
    }

    stopLoopOnly() {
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
      this.stopLoopOnly();
      if (this.camMgr) {
        this.camMgr.stop();
      }
    }

    _processFrame() {
      if (!this.camMgr.isActive() || this.videoEl.readyState < 2 || !this.videoEl.videoWidth) {
        return;
      }
      this._syncCanvasSize();
      const width = this.canvasEl.width;
      const height = this.canvasEl.height;
      const nowMs = performance.now();

      if (this.videoEl.currentTime === this.lastVideoTime && this.lastResults) {
        // Redraw pulsing overlay smoothly even between camera frames
        this._renderFrame(width, height, this.lastResults, nowMs, false);
        return;
      }
      this.lastVideoTime = this.videoEl.currentTime;

      let results;
      try {
        results = this.landmarker.detectForVideo(this.videoEl, nowMs);
      } catch (_) {
        return;
      }
      this.lastResults = results;
      this._renderFrame(width, height, results, nowMs, true);
    }

    _renderFrame(width, height, results, nowMs, updateHoldState) {
      this.ctx.clearRect(0, 0, width, height);
      const hands = (results && results.landmarks) || [];
      const landmarks = hands.length > 0 ? hands[0] : null;

      if (!landmarks) {
        if (this.verified) {
          drawGuideOverlay(this.ctx, width, height, STATUS.VERIFIED, this.targetGesture, 1, nowMs);
          return;
        }
        if (updateHoldState) {
          this.mismatchStartMs = null;
          if (this.matchStartMs !== null && nowMs - this.lastMatchMs > this.graceMs) {
            this.matchStartMs = null;
          }
        }
        drawGuideOverlay(this.ctx, width, height, STATUS.NO_HAND, this.targetGesture, 0, nowMs);
        if (updateHoldState) {
          this._emit({
            status: STATUS.NO_HAND,
            message: STATUS_MESSAGES[STATUS.NO_HAND],
            detectedGesture: null,
            confidence: 0,
            progress: 0,
            handDetected: false,
            inFrame: false,
            verified: false,
            placementHint: "Show your hand clearly inside the green guide box.",
            fingers: null,
          });
        }
        return;
      }

      const analysis = classifyLandmarks(landmarks);
      const detected = analysis.gesture;
      const matchedTarget = Boolean(this.targetGesture && detected === this.targetGesture);
      const inFrame = Boolean(analysis.placement && analysis.placement.inFrame);
      const holdMs = this.getHoldDurationMs();

      let status = STATUS.HAND_DETECTED;
      let message = STATUS_MESSAGES[STATUS.HAND_DETECTED];
      let progress = 0;

      if (this.verified) {
        status = STATUS.VERIFIED;
        message = STATUS_MESSAGES[STATUS.VERIFIED];
        progress = 1;
      } else if (matchedTarget && inFrame) {
        if (updateHoldState) {
          this.mismatchStartMs = null;
          if (this.matchStartMs === null) {
            this.matchStartMs = nowMs;
          }
          this.lastMatchMs = nowMs;
        }
        const elapsed = this.matchStartMs !== null ? nowMs - this.matchStartMs : 0;
        progress = Math.max(0, Math.min(1, elapsed / holdMs));
        if (progress >= 1) {
          this.verified = true;
          this.verifiedGesture = this.targetGesture;
          this.verifiedConfidence = analysis.confidence;
          this.verifiedLandmarks = landmarks.map((p) => ({
            x: Number(p.x.toFixed(5)),
            y: Number(p.y.toFixed(5)),
            z: Number((p.z || 0).toFixed(5)),
          }));
          status = STATUS.VERIFIED;
          message = STATUS_MESSAGES[STATUS.VERIFIED];
        } else {
          status = STATUS.CORRECT_GESTURE;
          message = STATUS_MESSAGES[STATUS.CORRECT_GESTURE];
        }
      } else {
        if (updateHoldState && this.matchStartMs !== null && nowMs - this.lastMatchMs > this.graceMs) {
          this.matchStartMs = null;
        }
        progress =
          this.matchStartMs !== null ? Math.max(0, Math.min(1, (nowMs - this.matchStartMs) / holdMs)) : 0;
        if (!inFrame) {
          if (updateHoldState) this.mismatchStartMs = null;
          status = STATUS.HAND_DETECTED;
          message = STATUS_MESSAGES[STATUS.HAND_DETECTED];
        } else if (detected !== "UNKNOWN" && detected !== this.targetGesture) {
          if (updateHoldState && this.mismatchStartMs === null) this.mismatchStartMs = nowMs;
          status = STATUS.WRONG_GESTURE;
          message = STATUS_MESSAGES[STATUS.WRONG_GESTURE];
        } else {
          if (updateHoldState && this.mismatchStartMs === null) this.mismatchStartMs = nowMs;
          if (this.mismatchStartMs !== null && nowMs - this.mismatchStartMs > 1200) {
            status = STATUS.WRONG_GESTURE;
            message = STATUS_MESSAGES[STATUS.WRONG_GESTURE];
          } else {
            status = STATUS.HAND_DETECTED;
            message = STATUS_MESSAGES[STATUS.HAND_DETECTED];
          }
        }
      }

      drawGuideOverlay(this.ctx, width, height, status, this.targetGesture, progress, nowMs);
      drawHandLandmarks(this.ctx, width, height, landmarks, matchedTarget && inFrame, this.verified);

      if (updateHoldState) {
        this._emit({
          status,
          message,
          detectedGesture: detected === "UNKNOWN" ? null : detected,
          confidence: analysis.confidence,
          progress,
          handDetected: true,
          inFrame,
          verified: this.verified,
          placementHint: analysis.placement ? analysis.placement.hint : "",
          fingers: analysis.fingers,
          landmarks: this.verified ? this.verifiedLandmarks : landmarks,
        }, status === STATUS.VERIFIED);
      }
    }

    getVerifiedSnapshot() {
      if (!this.verified || !this.verifiedLandmarks) return null;
      return {
        gesture: this.verifiedGesture,
        confidence: this.verifiedConfidence,
        landmarks: this.verifiedLandmarks,
      };
    }
  }

  window.FacePayGesture = {
    GESTURE_CATALOG,
    STATUS,
    STATUS_MESSAGES,
    HAND_CONNECTIONS,
    classifyLandmarks,
    analyzeFingers,
    evaluatePlacement,
    GestureEngine,
    preload: loadHandLandmarker,
  };
})();
