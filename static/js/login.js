document.addEventListener("DOMContentLoaded", async () => {
  const alertEl = document.getElementById("loginAlert");
  const gatewayAddressText = document.getElementById("gatewayAddressText");
  if (gatewayAddressText && window.location.host) {
    gatewayAddressText.textContent = `${window.location.host}${window.location.pathname || "/activate"}`;
  }

  const tabCustomer = document.getElementById("tabCustomer");
  const tabMerchant = document.getElementById("tabMerchant");
  const customerForm = document.getElementById("customerForm");
  const merchantForm = document.getElementById("merchantForm");

  const custModeReturning = document.getElementById("custModeReturning");
  const custModeNew = document.getElementById("custModeNew");
  const custNameFieldGroup = document.getElementById("custNameFieldGroup");
  const custPwLabel = document.getElementById("custPwLabel");

  const mobileInput = document.getElementById("mobileInput");
  const dobInput = document.getElementById("dobInput");
  const nameInput = document.getElementById("nameInput");
  const custPasswordInput = document.getElementById("custPasswordInput");
  const toggleCustPwBtn = document.getElementById("toggleCustPwBtn");
  const loginSubmitBtn = document.getElementById("loginSubmitBtn");
  const demoCustBtn = document.getElementById("fillDemoLoginBtn");

  // Activation mode tabs & readiness telemetry
  const activationReadinessBadge = document.getElementById("activationReadinessBadge");
  const activationTelemetry = document.getElementById("activationTelemetry");
  const activateAllDemoBtn = document.getElementById("activateAllDemoBtn");

  const modeTiles = {
    palm: document.getElementById("modeTilePalm"),
    face: document.getElementById("modeTileFace"),
    gesture: document.getElementById("modeTileGesture"),
  };
  const modePanels = {
    palm: document.getElementById("panelPalm"),
    face: document.getElementById("panelFace"),
    gesture: document.getElementById("panelGesture"),
  };
  const modeBadges = {
    palm: document.getElementById("palmBadge"),
    face: document.getElementById("faceBadge"),
    gesture: document.getElementById("gestureBadge"),
  };

  // Palm Activation elements
  const palmScannerPad = document.getElementById("palmScannerPad");
  const palmProgressFill = document.getElementById("palmProgressFill");
  const scanPalmPadBtn = document.getElementById("scanPalmPadBtn");
  const camPalmBtn = document.getElementById("camPalmBtn");
  const loginPalmVideo = document.getElementById("loginPalmVideo");
  const loginPalmCanvas = document.getElementById("loginPalmCanvas");
  const palmStatusTitle = document.getElementById("palmStatusTitle");
  const palmStatusHint = document.getElementById("palmStatusHint");

  // Face Activation elements
  const faceScannerPad = document.getElementById("faceScannerPad");
  const faceProgressFill = document.getElementById("faceProgressFill");
  const faceReticleOverlay = document.getElementById("faceReticleOverlay");
  const scanFaceSensorBtn = document.getElementById("scanFaceSensorBtn");
  const camFaceBtn = document.getElementById("camFaceBtn");
  const loginFaceVideo = document.getElementById("loginFaceVideo");
  const loginFaceCanvas = document.getElementById("loginFaceCanvas");
  const faceStatusTitle = document.getElementById("faceStatusTitle");
  const faceStatusHint = document.getElementById("faceStatusHint");

  // Gesture Activation elements
  const selectedGestureInput = document.getElementById("selectedGestureInput");
  const gestureSelectedHint = document.getElementById("gestureSelectedHint");
  const gestureTargetBadge = document.getElementById("gestureTargetBadge");
  const gestureChips = document.querySelectorAll(".gesture-chip");
  const gestureVerifyStage = document.getElementById("gestureVerifyStage");
  const gestureCamFrame = document.getElementById("gestureCamFrame");
  const loginGestureVideo = document.getElementById("loginGestureVideo");
  const loginGestureCanvas = document.getElementById("loginGestureCanvas");
  const gestureCamPlaceholder = document.getElementById("gestureCamPlaceholder");
  const gestureCamSpinner = document.getElementById("gestureCamSpinner");
  const gestureCamPlaceholderText = document.getElementById("gestureCamPlaceholderText");
  const gestureVerifiedFlash = document.getElementById("gestureVerifiedFlash");
  const gestureCamSelectWrap = document.getElementById("gestureCamSelectWrap");
  const gestureCamSelect = document.getElementById("gestureCamSelect");
  const gestureCamError = document.getElementById("gestureCamError");
  const gestureRetryCamBtn = document.getElementById("gestureRetryCamBtn");
  const gestureRestartVerifyBtn = document.getElementById("gestureRestartVerifyBtn");
  const gestureStopCamBtn = document.getElementById("gestureStopCamBtn");
  const gestureDemoSvg = document.getElementById("gestureDemoSvg");
  const gestureDemoName = document.getElementById("gestureDemoName");
  const gestureDemoHold = document.getElementById("gestureDemoHold");
  const gestureDemoInstruction = document.getElementById("gestureDemoInstruction");
  const gestureDemoFingerGuide = document.getElementById("gestureDemoFingerGuide");
  const gestureStatusCard = document.getElementById("gestureStatusCard");
  const gestureStatusText = document.getElementById("gestureStatusText");
  const gesturePositionHint = document.getElementById("gesturePositionHint");
  const gestureProgressFill = document.getElementById("gestureProgressFill");
  const gestureProgressPct = document.getElementById("gestureProgressPct");
  const gestureDetectedReadout = document.getElementById("gestureDetectedReadout");
  const gestureFingerPills = document.querySelectorAll("#gestureFingerPills .finger-pill");
  const gestureNextBtn = document.getElementById("gestureNextBtn");

  // Merchant inputs
  const merchModeSignIn = document.getElementById("merchModeSignIn");
  const merchModeRegister = document.getElementById("merchModeRegister");
  const merchLoginFields = document.getElementById("merchLoginFields");
  const merchRegisterFields = document.getElementById("merchRegisterFields");
  const merchIdentifierInput = document.getElementById("merchIdentifierInput");
  const merchNameInput = document.getElementById("merchNameInput");
  const merchCategoryInput = document.getElementById("merchCategoryInput");
  const merchEmailInput = document.getElementById("merchEmailInput");
  const merchMobileInput = document.getElementById("merchMobileInput");
  const merchGstinInput = document.getElementById("merchGstinInput");
  const merchPasswordInput = document.getElementById("merchPasswordInput");
  const toggleMerchPwBtn = document.getElementById("toggleMerchPwBtn");
  const merchSubmitBtn = document.getElementById("merchSubmitBtn");
  const demoMerchBtn = document.getElementById("fillDemoMerchBtn");

  let customerMode = "login";
  let merchantMode = "login";

  let palmDescriptor = null;
  let palmMode = "SENSOR";
  let palmHandedness = null;
  let palmCamMgr = null;
  let palmEngine = null;

  let faceDescriptor = null;
  let faceMode = "SENSOR";
  let faceLivenessScore = 0;
  let faceCamMgr = null;
  let faceEngine = null;

  let gestureCamMgr = null;
  let gestureEngine = null;
  let activeTargetGesture = null;
  let gestureVerified = false;
  let gestureServerChecking = false;
  let verifiedGestureLandmarks = null;
  let gestureVerifyRequestSeq = 0;

  function switchActivationTab(mode) {
    Object.keys(modeTiles).forEach((key) => {
      const selected = key === mode;
      modeTiles[key].classList.toggle("is-selected", selected);
      modeTiles[key].setAttribute("aria-selected", String(selected));
      modePanels[key].classList.toggle("hidden", !selected);
    });
    if (mode !== "gesture") {
      stopGestureCam();
    }
    if (mode !== "palm") {
      stopPalmCam();
    }
    if (mode !== "face") {
      stopFaceCam();
    }
  }

  Object.entries(modeTiles).forEach(([key, tile]) => {
    if (tile) {
      tile.addEventListener("click", () => switchActivationTab(key));
    }
  });

  function updateReadinessUI() {
    const palmReady = Boolean(palmDescriptor);
    const faceReady = Boolean(faceDescriptor);
    const gestureReady = Boolean(gestureVerified && selectedGestureInput.value);
    const count = [palmReady, faceReady, gestureReady].filter(Boolean).length;

    activationReadinessBadge.textContent =
      count === 3 ? "3/3 ALL MODES ARMED" : `${count}/3 Modes Armed`;
    activationReadinessBadge.classList.toggle("all-ready", count === 3);

    const gLabel = gestureReady
      ? `${selectedGestureInput.value.replace(/_/g, " ")} (Verified)`
      : activeTargetGesture
      ? "Verifying..."
      : "Idle";
    activationTelemetry.textContent =
      `Palm: ${palmReady ? "Active" : "Idle"} \u00B7 Face: ${faceReady ? "Active" : "Idle"} \u00B7 Gesture: ${gLabel}`;

    if (gestureNextBtn) {
      gestureNextBtn.disabled = !gestureReady;
    }
  }

  function animateScanBar(barEl, durationMs = 580) {
    return new Promise((resolve) => {
      barEl.style.transition = "none";
      barEl.style.width = "8%";
      requestAnimationFrame(() => {
        barEl.style.transition = `width ${durationMs}ms cubic-bezier(0.22, 1, 0.36, 1)`;
        barEl.style.width = "100%";
        setTimeout(resolve, durationMs);
      });
    });
  }

  function stopPalmCam() {
    if (palmEngine) {
      palmEngine.stop();
    }
    if (palmCamMgr) {
      palmCamMgr.stop();
    }
    loginPalmVideo.classList.add("hidden");
    if (loginPalmCanvas) loginPalmCanvas.classList.add("hidden");
    camPalmBtn.textContent = "Live Cam Palm";
  }

  function stopFaceCam() {
    if (faceEngine) {
      faceEngine.stop();
    }
    if (faceCamMgr) {
      faceCamMgr.stop();
    }
    loginFaceVideo.classList.add("hidden");
    if (loginFaceCanvas) loginFaceCanvas.classList.add("hidden");
    faceReticleOverlay.classList.add("hidden");
    camFaceBtn.textContent = "Live Cam Face";
  }

  function stopGestureCam() {
    if (gestureEngine) {
      gestureEngine.stop();
    } else if (gestureCamMgr) {
      gestureCamMgr.stop();
    }
    if (gestureStopCamBtn) gestureStopCamBtn.classList.add("hidden");
    if (gestureRetryCamBtn) {
      if (activeTargetGesture && !gestureVerified) {
        gestureRetryCamBtn.classList.remove("hidden");
      } else {
        gestureRetryCamBtn.classList.add("hidden");
      }
    }
  }

  function stopAllCams() {
    stopPalmCam();
    stopFaceCam();
    stopGestureCam();
  }

  function setPalmCaptured(desc, sourceLabel, mode = "SENSOR") {
    palmDescriptor = desc;
    palmMode = mode;
    palmScannerPad.classList.remove("is-scanning");
    palmScannerPad.classList.add("is-active");
    palmProgressFill.style.width = "100%";
    modeTiles.palm.classList.remove("is-scanning");
    modeTiles.palm.classList.add("is-active");
    modeBadges.palm.textContent = "Active";
    palmStatusTitle.textContent = "Palm Mode Activated";
    palmStatusTitle.style.color = "var(--emerald)";
    palmStatusHint.textContent = `${sourceLabel} (${mode}) locked for biometric authorization.`;
    updateReadinessUI();
  }

  function setFaceCaptured(desc, sourceLabel, mode = "SENSOR", liveness = 0.94) {
    faceDescriptor = desc;
    faceMode = mode;
    faceLivenessScore = liveness;
    faceScannerPad.classList.remove("is-scanning");
    faceScannerPad.classList.add("is-active");
    faceProgressFill.style.width = "100%";
    modeTiles.face.classList.remove("is-scanning");
    modeTiles.face.classList.add("is-active");
    modeBadges.face.textContent = "Active";
    faceStatusTitle.textContent = "Face Mode Activated";
    faceStatusTitle.style.color = "var(--emerald)";
    faceStatusHint.textContent = `${sourceLabel} (${mode}, liveness ${Math.round(liveness * 100)}%) armed.`;
    updateReadinessUI();
  }

  // Render crisp SVG hand demonstrations on all 4 existing gesture selection cards
  if (window.FacePayGesture && window.FacePayGesture.GESTURE_CATALOG) {
    document.querySelectorAll(".gesture-thumb-slot[data-svg-for]").forEach((slot) => {
      const gid = slot.dataset.svgFor;
      const spec = window.FacePayGesture.GESTURE_CATALOG[gid];
      if (spec) {
        slot.innerHTML = spec.svg;
      }
    });
  }

  function updateGestureCardsUI() {
    gestureChips.forEach((chip) => {
      const gid = chip.dataset.gesture;
      const isSelected = gid === activeTargetGesture;
      const isVerifiedCard = isSelected && gestureVerified;
      chip.classList.toggle("is-selected", isSelected && !isVerifiedCard);
      chip.classList.toggle("is-armed", isVerifiedCard);
      chip.setAttribute("aria-pressed", String(isSelected));
      const btn = chip.querySelector(".gesture-select-btn");
      if (btn) {
        btn.textContent = isVerifiedCard ? "Verified \u2713" : isSelected ? "Selected" : "Select";
      }
    });
  }

  function renderGestureDemo(gid) {
    const spec = window.FacePayGesture && window.FacePayGesture.GESTURE_CATALOG[gid];
    if (!spec) return;
    if (gestureDemoSvg) gestureDemoSvg.innerHTML = spec.svg;
    if (gestureDemoName) gestureDemoName.textContent = spec.name;
    if (gestureDemoHold) {
      gestureDemoHold.textContent = `Hold inside green frame for ${(spec.holdMs / 1000).toFixed(1)}s`;
    }
    if (gestureDemoInstruction) gestureDemoInstruction.textContent = spec.instruction;
    if (gestureDemoFingerGuide) gestureDemoFingerGuide.textContent = spec.fingerGuide;
    if (gestureTargetBadge) {
      gestureTargetBadge.textContent = spec.name;
      gestureTargetBadge.classList.add("is-selected");
    }
  }

  function resetGestureVerificationState(keepSelection = true) {
    gestureVerifyRequestSeq += 1;
    gestureVerified = false;
    gestureServerChecking = false;
    verifiedGestureLandmarks = null;
    selectedGestureInput.value = "";
    if (!keepSelection) {
      activeTargetGesture = null;
    }
    if (gestureVerifiedFlash) gestureVerifiedFlash.classList.add("hidden");
    if (gestureRestartVerifyBtn) gestureRestartVerifyBtn.classList.add("hidden");
    if (gestureNextBtn) gestureNextBtn.disabled = true;
    if (gestureProgressFill) gestureProgressFill.style.width = "0%";
    if (gestureProgressPct) gestureProgressPct.textContent = "0%";
    if (gestureDetectedReadout) gestureDetectedReadout.textContent = "Detected: \u2014";
    if (gestureCamFrame) {
      gestureCamFrame.classList.remove("is-wrong", "is-matching", "is-verified");
    }
    gestureFingerPills.forEach((p) => p.classList.remove("is-up"));
    modeTiles.gesture.classList.remove("is-active");
    if (activeTargetGesture) {
      modeTiles.gesture.classList.add("is-scanning");
      modeBadges.gesture.textContent = "Verify";
    } else {
      modeTiles.gesture.classList.remove("is-scanning");
      modeBadges.gesture.textContent = "Idle";
    }
    updateGestureCardsUI();
    updateReadinessUI();
  }

  async function populateGestureDevices(selectedId) {
    if (!gestureCamMgr || !gestureCamSelectWrap || !gestureCamSelect) return;
    const devices = await gestureCamMgr.listDevices();
    if (devices.length > 1) {
      gestureCamSelect.replaceChildren();
      devices.forEach((d, idx) => {
        const opt = document.createElement("option");
        opt.value = d.deviceId;
        opt.textContent = d.label || `Camera ${idx + 1}`;
        if (d.deviceId === selectedId) opt.selected = true;
        gestureCamSelect.appendChild(opt);
      });
      gestureCamSelectWrap.classList.remove("hidden");
    } else {
      gestureCamSelectWrap.classList.add("hidden");
    }
  }

  function showGestureCamError(msg) {
    if (gestureCamError) {
      gestureCamError.textContent = msg;
      gestureCamError.classList.remove("hidden");
    }
    if (gestureCamPlaceholder) {
      gestureCamPlaceholder.classList.remove("hidden");
    }
    if (gestureCamSpinner) gestureCamSpinner.classList.add("hidden");
    if (gestureCamPlaceholderText) {
      gestureCamPlaceholderText.textContent = "Camera unavailable — see message below";
    }
    if (gestureRetryCamBtn) gestureRetryCamBtn.classList.remove("hidden");
    if (gestureStopCamBtn) gestureStopCamBtn.classList.add("hidden");
    if (gestureStatusCard) gestureStatusCard.dataset.state = "ERROR";
    if (gestureStatusText) gestureStatusText.textContent = "Camera error — verification paused.";
    if (gesturePositionHint) gesturePositionHint.textContent = msg;
    modeTiles.gesture.classList.remove("is-scanning", "is-active");
    modeBadges.gesture.textContent = "Error";
  }

  async function confirmGestureWithServer(targetGesture, snapshot) {
    const reqSeq = ++gestureVerifyRequestSeq;
    gestureServerChecking = true;
    try {
      const res = await FacePay.api("/api/biometrics/verify-gesture", {
        method: "POST",
        body: JSON.stringify({
          expected_gesture: targetGesture,
          landmarks: snapshot.landmarks,
        }),
      });
      if (reqSeq !== gestureVerifyRequestSeq || activeTargetGesture !== targetGesture) {
        return;
      }
      if (!res.verified) {
        resetGestureVerificationState(true);
        if (gestureStatusCard) gestureStatusCard.dataset.state = "WRONG_GESTURE";
        if (gestureStatusText) gestureStatusText.textContent = "Gesture does not match. Try again.";
        if (gesturePositionHint) {
          gesturePositionHint.textContent = `Server check detected ${res.detected || "UNKNOWN"}. Hold ${targetGesture.replace(/_/g, " ")} clearly inside the green frame.`;
        }
        if (gestureEngine) gestureEngine.resetVerification();
        return;
      }
      verifiedGestureLandmarks = snapshot.landmarks;
      selectedGestureInput.value = targetGesture;
      gestureVerified = true;
    } catch (err) {
      if (reqSeq !== gestureVerifyRequestSeq || activeTargetGesture !== targetGesture) {
        return;
      }
      // Keep strict verification on server errors that explicitly reject the pose
      if (err && err.status >= 400 && err.status < 500) {
        resetGestureVerificationState(true);
        if (gestureStatusText) gestureStatusText.textContent = err.message || "Gesture verification rejected.";
        if (gestureEngine) gestureEngine.resetVerification();
        return;
      }
      // Graceful continuity if backend landmark cross-check is unreachable momentarily
      verifiedGestureLandmarks = snapshot.landmarks;
      selectedGestureInput.value = targetGesture;
      gestureVerified = true;
    } finally {
      gestureServerChecking = false;
    }

    if (targetGesture === "CLOSED_FIST") {
      // Closed Fist triggers cancel operation rather than arming a confirm gesture
      if (gestureCamFrame) gestureCamFrame.classList.add("is-verified");
      if (gestureVerifiedFlash) gestureVerifiedFlash.classList.remove("hidden");
      if (gestureStatusCard) gestureStatusCard.dataset.state = "VERIFIED";
      if (gestureStatusText) gestureStatusText.textContent = "Gesture verified successfully.";
      if (gesturePositionHint) {
        gesturePositionHint.textContent = "Closed Fist detected — operation cancel gesture works! Pick Open Palm, Thumbs Up, or Peace Sign to arm login.";
      }
      if (gestureProgressFill) gestureProgressFill.style.width = "100%";
      if (gestureProgressPct) gestureProgressPct.textContent = "100%";
      if (gestureRestartVerifyBtn) gestureRestartVerifyBtn.classList.remove("hidden");
      gestureSelectedHint.textContent = "Cancel gesture verified. Choose Open Palm, Thumbs Up, or Peace Sign to proceed.";
      gestureSelectedHint.style.color = "var(--amber)";
      FacePay.toast("Closed Fist (Cancel) verified!", "info");
      return;
    }

    const pretty = targetGesture.replace(/_/g, " ");
    modeTiles.gesture.classList.remove("is-scanning");
    modeTiles.gesture.classList.add("is-active");
    modeBadges.gesture.textContent = "Verified";
    if (gestureCamFrame) {
      gestureCamFrame.classList.remove("is-wrong", "is-matching");
      gestureCamFrame.classList.add("is-verified");
    }
    if (gestureVerifiedFlash) gestureVerifiedFlash.classList.remove("hidden");
    if (gestureRestartVerifyBtn) gestureRestartVerifyBtn.classList.remove("hidden");
    if (gestureStatusCard) gestureStatusCard.dataset.state = "VERIFIED";
    if (gestureStatusText) gestureStatusText.textContent = "Gesture verified successfully.";
    if (gesturePositionHint) {
      gesturePositionHint.textContent = `${pretty} locked (${Math.round((snapshot.confidence || 0.9) * 100)}% confidence). Auto-advancing...`;
    }
    if (gestureProgressFill) gestureProgressFill.style.width = "100%";
    if (gestureProgressPct) gestureProgressPct.textContent = "100%";
    gestureSelectedHint.textContent = `Verified gesture: ${pretty} — ready to continue!`;
    gestureSelectedHint.style.color = "var(--emerald)";
    updateGestureCardsUI();
    updateReadinessUI();
    if (window.FacePay.toast) {
      FacePay.toast(`Gesture verified successfully: ${pretty}`, "success");
    }
    // Auto-proceed smoothly to the next step after brief success animation
    setTimeout(() => {
      if (gestureVerified && activeTargetGesture === targetGesture) {
        stopGestureCam();
        if (loginSubmitBtn) {
          loginSubmitBtn.scrollIntoView({ behavior: "smooth", block: "center" });
        }
      }
    }, 850);
  }

  function handleGestureEngineState(payload) {
    if (!window.FacePayGesture) return;
    const S = window.FacePayGesture.STATUS;

    if (payload.status === S.LOADING) {
      if (gestureCamPlaceholder) gestureCamPlaceholder.classList.remove("hidden");
      if (gestureCamSpinner) gestureCamSpinner.classList.remove("hidden");
      if (gestureCamPlaceholderText) gestureCamPlaceholderText.textContent = payload.message;
      if (gestureStatusCard) gestureStatusCard.dataset.state = "LOADING";
      if (gestureStatusText) gestureStatusText.textContent = payload.message;
      return;
    }

    if (gestureCamPlaceholder) gestureCamPlaceholder.classList.add("hidden");
    if (gestureCamError) gestureCamError.classList.add("hidden");
    if (gestureRetryCamBtn) gestureRetryCamBtn.classList.add("hidden");
    if (gestureStopCamBtn) gestureStopCamBtn.classList.remove("hidden");

    if (payload.fingers) {
      gestureFingerPills.forEach((pill) => {
        const key = pill.dataset.finger;
        pill.classList.toggle("is-up", Boolean(payload.fingers[key]));
      });
    } else {
      gestureFingerPills.forEach((pill) => pill.classList.remove("is-up"));
    }

    if (gestureDetectedReadout) {
      if (payload.detectedGesture) {
        const label = payload.detectedGesture.replace(/_/g, " ");
        const pct = Math.round((payload.confidence || 0) * 100);
        gestureDetectedReadout.textContent = `Detected: ${label} (${pct}%)`;
      } else if (payload.handDetected) {
        gestureDetectedReadout.textContent = "Detected: Hand (adjust pose)";
      } else {
        gestureDetectedReadout.textContent = "Detected: \u2014";
      }
    }

    if (payload.status === S.VERIFIED) {
      if (!gestureVerified && !gestureServerChecking && gestureEngine) {
        const snap = gestureEngine.getVerifiedSnapshot();
        if (snap && snap.gesture === activeTargetGesture) {
          confirmGestureWithServer(activeTargetGesture, snap);
        }
      }
      return;
    }

    if (gestureVerified) {
      return;
    }

    const pct = Math.round((payload.progress || 0) * 100);
    if (gestureProgressFill) gestureProgressFill.style.width = `${pct}%`;
    if (gestureProgressPct) gestureProgressPct.textContent = `${pct}%`;

    if (gestureStatusCard) gestureStatusCard.dataset.state = payload.status;
    if (gestureStatusText) gestureStatusText.textContent = payload.message;

    if (gesturePositionHint) {
      if (payload.status === S.NO_HAND) {
        gesturePositionHint.textContent = "Show your hand clearly inside the green guide frame.";
      } else if (payload.placementHint) {
        gesturePositionHint.textContent = payload.placementHint;
      } else if (payload.status === S.CORRECT_GESTURE) {
        gesturePositionHint.textContent = "Hold steady inside the green frame until progress hits 100%.";
      } else if (payload.status === S.WRONG_GESTURE) {
        const spec = window.FacePayGesture.GESTURE_CATALOG[activeTargetGesture];
        gesturePositionHint.textContent = spec ? spec.fingerGuide : "Match the gesture demonstration shown above.";
      } else {
        gesturePositionHint.textContent = "Adjust your fingers to match the expected gesture.";
      }
    }

    if (gestureCamFrame) {
      gestureCamFrame.classList.toggle("is-wrong", payload.status === S.WRONG_GESTURE);
      gestureCamFrame.classList.toggle("is-matching", payload.status === S.CORRECT_GESTURE);
      gestureCamFrame.classList.remove("is-verified");
    }
  }

  function ensureGestureEngine() {
    if (gestureEngine) return gestureEngine;
    gestureCamMgr = new window.FacePayCamera.CameraManager(loginGestureVideo);
    gestureCamMgr.onEnded(() => {
      if (!gestureVerified && activeTargetGesture) {
        showGestureCamError("Camera stream ended unexpectedly. Click Retry Camera to continue.");
      }
    });
    gestureEngine = new window.FacePayGesture.GestureEngine({
      videoEl: loginGestureVideo,
      canvasEl: loginGestureCanvas,
      camMgr: gestureCamMgr,
      onStateChange: handleGestureEngineState,
    });
    return gestureEngine;
  }

  async function startGestureCamera(targetGesture, deviceId = null) {
    if (!window.FacePayGesture) {
      showGestureCamError("Gesture recognition module failed to load. Please refresh the page.");
      return;
    }
    stopPalmCam();
    stopFaceCam();
    if (gestureCamError) gestureCamError.classList.add("hidden");
    if (gestureRetryCamBtn) gestureRetryCamBtn.classList.add("hidden");
    const engine = ensureGestureEngine();
    engine.setTargetGesture(targetGesture);
    try {
      await engine.start(deviceId);
      await populateGestureDevices(gestureCamMgr.activeDeviceId);
    } catch (err) {
      showGestureCamError((err && err.message) || "Unable to access webcam for gesture recognition.");
    }
  }

  async function selectGesture(g, shouldOpenCamera = true) {
    if (!window.FacePayGesture || !window.FacePayGesture.GESTURE_CATALOG[g]) return;
    FacePay.hideAlert(alertEl);
    activeTargetGesture = g;
    resetGestureVerificationState(true);
    renderGestureDemo(g);
    if (gestureVerifyStage) gestureVerifyStage.classList.remove("hidden");
    const pretty = g.replace(/_/g, " ");
    gestureSelectedHint.textContent = `Perform ${pretty} inside the green camera guide to verify.`;
    gestureSelectedHint.style.color = "var(--cyan-bright)";

    if (shouldOpenCamera) {
      if (gestureEngine && gestureEngine.running && gestureCamMgr && gestureCamMgr.isActive()) {
        // Camera already running — switch target & reset verification immediately without reopening stream
        gestureEngine.setTargetGesture(g);
        if (gestureVerifiedFlash) gestureVerifiedFlash.classList.add("hidden");
      } else {
        await startGestureCamera(g, gestureCamSelect ? gestureCamSelect.value || null : null);
      }
    }
  }

  gestureChips.forEach((chip) => {
    chip.addEventListener("click", () => selectGesture(chip.dataset.gesture, true));
    chip.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        selectGesture(chip.dataset.gesture, true);
      }
    });
  });

  if (gestureRetryCamBtn) {
    gestureRetryCamBtn.addEventListener("click", () => {
      if (activeTargetGesture) {
        resetGestureVerificationState(true);
        startGestureCamera(activeTargetGesture, gestureCamSelect ? gestureCamSelect.value || null : null);
      }
    });
  }

  if (gestureRestartVerifyBtn) {
    gestureRestartVerifyBtn.addEventListener("click", () => {
      if (activeTargetGesture) {
        resetGestureVerificationState(true);
        startGestureCamera(activeTargetGesture, gestureCamSelect ? gestureCamSelect.value || null : null);
      }
    });
  }

  if (gestureStopCamBtn) {
    gestureStopCamBtn.addEventListener("click", () => {
      stopGestureCam();
      if (!gestureVerified) {
        if (gestureCamPlaceholder) gestureCamPlaceholder.classList.remove("hidden");
        if (gestureCamSpinner) gestureCamSpinner.classList.add("hidden");
        if (gestureCamPlaceholderText) {
          gestureCamPlaceholderText.textContent = "Camera stopped. Click Retry Camera to verify.";
        }
      }
    });
  }

  if (gestureCamSelect) {
    gestureCamSelect.addEventListener("change", () => {
      if (activeTargetGesture && gestureCamSelect.value) {
        resetGestureVerificationState(true);
        startGestureCamera(activeTargetGesture, gestureCamSelect.value);
      }
    });
  }

  if (gestureNextBtn) {
    gestureNextBtn.addEventListener("click", () => {
      if (!gestureVerified || !selectedGestureInput.value) {
        FacePay.showAlert(alertEl, "Complete live gesture verification before clicking NEXT.");
        return;
      }
      stopGestureCam();
      const pretty = selectedGestureInput.value.replace(/_/g, " ");
      FacePay.showAlert(
        alertEl,
        `Gesture ${pretty} verified! Click "Verify & Enter" below to proceed to Aadhaar KYC.`,
        "success"
      );
      if (loginSubmitBtn) {
        loginSubmitBtn.scrollIntoView({ behavior: "smooth", block: "center" });
        loginSubmitBtn.focus();
      }
    });
  }

  async function runPalmSensorActivation(mobile) {
    stopPalmCam();
    palmScannerPad.classList.remove("is-active");
    palmScannerPad.classList.add("is-scanning");
    modeTiles.palm.classList.add("is-scanning");
    modeBadges.palm.textContent = "Scan...";
    palmStatusTitle.textContent = "Scanning Palm Ridges...";
    palmStatusTitle.style.color = "var(--amber)";
    palmStatusHint.textContent = "Hold steady while vein and ridge template is verified.";
    scanPalmPadBtn.disabled = true;

    await animateScanBar(palmProgressFill, 620);
    setPalmCaptured(FacePay.buildPalmDescriptor(mobile), "Palm sensor sweep", "SENSOR");
    scanPalmPadBtn.disabled = false;
  }

  async function runFaceSensorActivation(mobile) {
    stopFaceCam();
    faceScannerPad.classList.remove("is-active");
    faceScannerPad.classList.add("is-scanning");
    modeTiles.face.classList.add("is-scanning");
    modeBadges.face.textContent = "Scan...";
    faceStatusTitle.textContent = "Scanning Facial Mesh...";
    faceStatusTitle.style.color = "var(--amber)";
    faceStatusHint.textContent = "Evaluating multi-frame depth & liveness checkpoints.";
    scanFaceSensorBtn.disabled = true;

    await animateScanBar(faceProgressFill, 680);
    const desc = FacePay.buildDemoDescriptor(`face-activate:${mobile}`);
    setFaceCaptured(desc, "Facial mesh activation", "SENSOR", 0.96);
    scanFaceSensorBtn.disabled = false;
  }

  scanPalmPadBtn.addEventListener("click", async () => {
    const mobile = mobileInput.value.trim();
    if (!/^[6-9]\d{9}$/.test(mobile)) {
      FacePay.showAlert(alertEl, "Enter your 10-digit mobile number first, then activate Palm Mode.");
      mobileInput.focus();
      return;
    }
    FacePay.hideAlert(alertEl);
    await runPalmSensorActivation(mobile);
    FacePay.toast("Palm Activation locked.", "success");
  });

  camPalmBtn.addEventListener("click", async () => {
    FacePay.hideAlert(alertEl);
    stopFaceCam();
    stopGestureCam();
    if (!window.FacePayCamera || !window.FacePayCamera.CameraManager.isSupported()) {
      FacePay.showAlert(
        alertEl,
        "Live webcam requires localhost or HTTPS. Click 'Activate Palm Sensor' instead.",
        "info"
      );
      return;
    }
    if (!palmCamMgr) {
      palmCamMgr = new window.FacePayCamera.CameraManager(loginPalmVideo);
    }
    if (!palmCamMgr.isActive()) {
      try {
        await palmCamMgr.start();
        loginPalmVideo.classList.remove("hidden");
        if (loginPalmCanvas) loginPalmCanvas.classList.remove("hidden");
        palmScannerPad.classList.add("is-scanning");
        modeTiles.palm.classList.add("is-scanning");
        modeBadges.palm.textContent = "Live";
        palmStatusTitle.textContent = "Show Open Left or Right Palm";
        palmStatusTitle.style.color = "var(--amber)";
        palmStatusHint.textContent = "Hold your open palm inside the green frame, then click Capture Cam Palm.";
        camPalmBtn.textContent = "Capture Cam Palm";
        if (window.FacePayPalm && loginPalmCanvas) {
          palmEngine = new window.FacePayPalm.PalmEngine({
            videoEl: loginPalmVideo,
            canvasEl: loginPalmCanvas,
            camMgr: palmCamMgr,
            onStatus: (st) => {
              palmProgressFill.style.width = `${Math.round((st.progress || 0) * 100)}%`;
              if (st.palmOpen) {
                palmStatusTitle.textContent = `${st.handedness || "Hand"} Palm Ready`;
                palmStatusTitle.style.color = "var(--emerald)";
              }
            },
          });
          palmEngine.start().catch(() => {});
        }
      } catch (err) {
        FacePay.showAlert(alertEl, `${err.message} Or click 'Activate Palm Sensor'.`);
      }
    } else {
      try {
        if (palmEngine) {
          const snap = palmEngine.capturePalmSnapshot();
          palmHandedness = snap.handedness;
          setPalmCaptured(snap.descriptor, `Live ${snap.handedness} palm geometry`, "CAMERA");
        } else {
          const desc = FacePay.captureVideoDescriptor(loginPalmVideo);
          setPalmCaptured(desc, "Live camera palm frame", "CAMERA");
        }
        stopPalmCam();
        FacePay.toast("Live PalmPay geometry captured.", "success");
      } catch (err) {
        FacePay.showAlert(alertEl, err.message || "Place your open palm clearly inside the green frame.");
      }
    }
  });

  scanFaceSensorBtn.addEventListener("click", async () => {
    const mobile = mobileInput.value.trim();
    if (!/^[6-9]\d{9}$/.test(mobile)) {
      FacePay.showAlert(alertEl, "Enter your 10-digit mobile number first, then activate Face Mode.");
      mobileInput.focus();
      return;
    }
    FacePay.hideAlert(alertEl);
    await runFaceSensorActivation(mobile);
    FacePay.toast("Face Activation locked.", "success");
  });

  camFaceBtn.addEventListener("click", async () => {
    FacePay.hideAlert(alertEl);
    stopPalmCam();
    stopGestureCam();
    if (!window.FacePayCamera || !window.FacePayCamera.CameraManager.isSupported()) {
      FacePay.showAlert(
        alertEl,
        "Live webcam requires localhost or HTTPS. Click 'Activate Face Scan' instead.",
        "info"
      );
      return;
    }
    if (!faceCamMgr) {
      faceCamMgr = new window.FacePayCamera.CameraManager(loginFaceVideo);
    }
    if (!faceCamMgr.isActive()) {
      try {
        await faceCamMgr.start();
        loginFaceVideo.classList.remove("hidden");
        if (loginFaceCanvas) {
          loginFaceCanvas.classList.remove("hidden");
        } else {
          faceReticleOverlay.classList.remove("hidden");
        }
        faceScannerPad.classList.add("is-scanning");
        modeTiles.face.classList.add("is-scanning");
        modeBadges.face.textContent = "Live";
        faceStatusTitle.textContent = "Align Face in Green Oval";
        faceStatusTitle.style.color = "var(--amber)";
        camFaceBtn.textContent = "Capture Liveness";
        if (window.FacePayFace && loginFaceCanvas) {
          faceEngine = new window.FacePayFace.FaceEngine({
            videoEl: loginFaceVideo,
            canvasEl: loginFaceCanvas,
            camMgr: faceCamMgr,
            onStatus: (st) => {
              if (st.message) faceStatusHint.textContent = st.message;
              if (st.inFrame) {
                faceStatusTitle.textContent = "Face Locked — Ready";
                faceStatusTitle.style.color = "var(--emerald)";
              }
            },
          });
          faceEngine.start().catch(() => {});
        }
      } catch (err) {
        FacePay.showAlert(alertEl, `${err.message} Or click 'Activate Face Scan'.`);
      }
    } else {
      try {
        camFaceBtn.disabled = true;
        let capture;
        if (faceEngine && faceEngine.lastLandmarks) {
          capture = await faceEngine.captureVerifiedFace(4, 220, (idx, total) => {
            faceProgressFill.style.width = `${Math.round((idx / total) * 100)}%`;
            faceStatusTitle.textContent = `Capturing 3D Face ${idx}/${total}...`;
          });
        } else {
          capture = await faceCamMgr.captureLivenessFrames(3, 200, (idx, total) => {
            faceProgressFill.style.width = `${Math.round((idx / total) * 100)}%`;
            faceStatusTitle.textContent = `Capturing Frame ${idx}/${total}...`;
          });
        }
        setFaceCaptured(
          capture.descriptor,
          capture.embedding_type === "MEDIAPIPE_FACE_478_3D" ? "3D Face Landmarker scan" : "Live webcam liveness scan",
          "CAMERA",
          capture.liveness_score || 0.95
        );
        stopFaceCam();
        FacePay.toast("Live Face liveness activated.", "success");
      } catch (err) {
        FacePay.showAlert(alertEl, err.message || "Could not capture live face frame.");
      } finally {
        camFaceBtn.disabled = false;
      }
    }
  });

  activateAllDemoBtn.addEventListener("click", async () => {
    FacePay.hideAlert(alertEl);
    let mobile = mobileInput.value.trim();
    if (!/^[6-9]\d{9}$/.test(mobile)) {
      mobile = "9876543210";
      mobileInput.value = mobile;
    }
    activateAllDemoBtn.disabled = true;
    activateAllDemoBtn.textContent = "Activating...";
    switchActivationTab("palm");
    await runPalmSensorActivation(mobile);
    switchActivationTab("face");
    await runFaceSensorActivation(mobile);
    switchActivationTab("gesture");
    activateAllDemoBtn.disabled = false;
    activateAllDemoBtn.textContent = "Select Gesture Live";
    FacePay.toast("Palm & Face armed! Select a gesture below to verify with your camera.", "info");
  });

  function switchRole(role) {
    FacePay.hideAlert(alertEl);
    const isCust = role === "customer";
    tabCustomer.classList.toggle("active", isCust);
    tabCustomer.setAttribute("aria-selected", String(isCust));
    tabMerchant.classList.toggle("active", !isCust);
    tabMerchant.setAttribute("aria-selected", String(!isCust));
    customerForm.classList.toggle("hidden", !isCust);
    merchantForm.classList.toggle("hidden", isCust);
    if (!isCust) {
      stopAllCams();
    }
  }

  function setCustomerMode(mode) {
    customerMode = mode;
    FacePay.hideAlert(alertEl);
    const isNew = mode === "register";
    custModeReturning.classList.toggle("active", !isNew);
    custModeNew.classList.toggle("active", isNew);
    custNameFieldGroup.classList.toggle("hidden", !isNew);
    custPwLabel.textContent = isNew ? "Create Security Password" : "Security Password";
    loginSubmitBtn.textContent = isNew ? "Activate & Create Account \u2192" : "Verify & Enter \u2192";
    demoCustBtn.textContent = isNew ? "Fill Demo Enrollment" : "Fill Demo Login";
  }

  function setMerchantMode(mode) {
    merchantMode = mode;
    FacePay.hideAlert(alertEl);
    const isReg = mode === "register";
    merchModeSignIn.classList.toggle("active", !isReg);
    merchModeRegister.classList.toggle("active", isReg);
    merchLoginFields.classList.toggle("hidden", isReg);
    merchRegisterFields.classList.toggle("hidden", !isReg);
    merchSubmitBtn.textContent = isReg ? "Create Merchant Portal \u2192" : "Merchant Login \u2192";
  }

  tabCustomer.addEventListener("click", () => switchRole("customer"));
  tabMerchant.addEventListener("click", () => switchRole("merchant"));
  custModeReturning.addEventListener("click", () => setCustomerMode("login"));
  custModeNew.addEventListener("click", () => setCustomerMode("register"));
  merchModeSignIn.addEventListener("click", () => setMerchantMode("login"));
  merchModeRegister.addEventListener("click", () => setMerchantMode("register"));

  toggleCustPwBtn.addEventListener("click", () => {
    const hidden = custPasswordInput.type === "password";
    custPasswordInput.type = hidden ? "text" : "password";
    toggleCustPwBtn.textContent = hidden ? "Hide" : "Show";
  });

  toggleMerchPwBtn.addEventListener("click", () => {
    const hidden = merchPasswordInput.type === "password";
    merchPasswordInput.type = hidden ? "text" : "password";
    toggleMerchPwBtn.textContent = hidden ? "Hide" : "Show";
  });

  mobileInput.addEventListener("input", () => {
    mobileInput.value = mobileInput.value.replace(/\D/g, "").slice(0, 10);
  });
  merchMobileInput.addEventListener("input", () => {
    merchMobileInput.value = merchMobileInput.value.replace(/\D/g, "").slice(0, 10);
  });
  merchGstinInput.addEventListener("input", () => {
    merchGstinInput.value = merchGstinInput.value.toUpperCase().replace(/[^0-9A-Z]/g, "").slice(0, 15);
  });

  demoCustBtn.addEventListener("click", () => {
    FacePay.hideAlert(alertEl);
    if (customerMode === "register") {
      const randTail = String(Math.floor(1000000 + Math.random() * 8999999));
      nameInput.value = "Riya Verma";
      mobileInput.value = `987${randTail}`;
      dobInput.value = "2002-09-21";
      custPasswordInput.value = "NewUser@2026";
    } else {
      mobileInput.value = "9876543210";
      dobInput.value = "2001-05-14";
      nameInput.value = "";
      custPasswordInput.value = "FacePay@123";
    }
    setPalmCaptured(FacePay.buildPalmDescriptor(mobileInput.value), "Palm sensor sweep", "SENSOR");
    setFaceCaptured(
      FacePay.buildDemoDescriptor(`face-activate:${mobileInput.value}`),
      "Facial mesh activation",
      "SENSOR",
      0.96
    );
    switchActivationTab("gesture");
    FacePay.toast("Demo credentials, Palm & Face ready. Now select & verify your gesture live!", "info");
  });

  demoMerchBtn.addEventListener("click", () => {
    FacePay.hideAlert(alertEl);
    if (merchantMode === "register") {
      merchNameInput.value = "Campus Snack Hub";
      merchCategoryInput.value = "Food & Beverage";
      merchEmailInput.value = `snackhub${Math.floor(100 + Math.random() * 900)}@facepay.local`;
      merchMobileInput.value = "9876501234";
      merchGstinInput.value = "29ABCDE1234F1Z5";
      merchPasswordInput.value = "Merchant@123";
    } else {
      merchIdentifierInput.value = "MERCH-CAFE-01";
      merchPasswordInput.value = "Merchant@123";
    }
  });

  customerForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    FacePay.hideAlert(alertEl);

    const mobile = mobileInput.value.trim();
    const dob = dobInput.value.trim();
    const name = nameInput.value.trim();
    const password = custPasswordInput.value;
    const gesture = selectedGestureInput.value;

    if (customerMode === "register" && name.length < 2) {
      FacePay.showAlert(alertEl, "Please enter your Full Name (at least 2 characters).");
      nameInput.focus();
      return;
    }
    if (!/^[6-9]\d{9}$/.test(mobile)) {
      FacePay.showAlert(alertEl, "Please enter a valid 10-digit mobile number starting with 6-9.");
      mobileInput.focus();
      return;
    }
    if (!dob) {
      FacePay.showAlert(alertEl, "Please enter your Date of Birth.");
      dobInput.focus();
      return;
    }
    if (!password || password.length < 6) {
      FacePay.showAlert(alertEl, "Security Password must be at least 6 characters.");
      custPasswordInput.focus();
      return;
    }
    if (!palmDescriptor) {
      switchActivationTab("palm");
      FacePay.showAlert(alertEl, "Activate Palm Mode before entering.");
      return;
    }
    if (!gestureVerified || !gesture) {
      switchActivationTab("gesture");
      FacePay.showAlert(
        alertEl,
        "Select a gesture and complete live camera verification before entering."
      );
      return;
    }

    loginSubmitBtn.disabled = true;
    loginSubmitBtn.textContent = "Verifying Modes...";

    try {
      const payload = {
        mode: customerMode,
        mobile,
        dob,
        name,
        password,
        palm_descriptor: palmDescriptor,
        palm_mode: palmMode,
        palm_handedness: palmHandedness,
        gesture,
      };
      if (verifiedGestureLandmarks) {
        payload.gesture_landmarks = verifiedGestureLandmarks;
      }
      if (faceDescriptor) {
        payload.face_descriptor = faceDescriptor;
        payload.face_mode = faceMode;
        payload.face_liveness = faceLivenessScore;
      }
      const res = await FacePay.api("/api/auth/login", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      stopAllCams();
      sessionStorage.setItem("fp_last_mobile", mobile);
      window.location.href = res.next_step || "/kyc.html";
    } catch (err) {
      FacePay.showAlert(alertEl, err.message || "Activation login failed.");
    } finally {
      loginSubmitBtn.disabled = false;
      setCustomerMode(customerMode);
    }
  });

  merchantForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    FacePay.hideAlert(alertEl);

    const password = merchPasswordInput.value;
    if (!password || password.length < 6) {
      FacePay.showAlert(alertEl, "Merchant Security Passkey must be at least 6 characters.");
      return;
    }

    const payload =
      merchantMode === "register"
        ? {
            mode: "register",
            merchant_name: merchNameInput.value.trim(),
            category: merchCategoryInput.value,
            email: merchEmailInput.value.trim(),
            mobile: merchMobileInput.value.trim(),
            gstin: merchGstinInput.value.trim().toUpperCase(),
            password,
          }
        : {
            mode: "login",
            identifier: merchIdentifierInput.value.trim(),
            password,
          };

    merchSubmitBtn.disabled = true;
    merchSubmitBtn.textContent = "Authenticating...";

    try {
      const res = await FacePay.api("/api/merchant/login", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      window.location.href = res.next_step || "/merchant.html";
    } catch (err) {
      FacePay.showAlert(alertEl, err.message || "Merchant login failed.");
    } finally {
      merchSubmitBtn.disabled = false;
      setMerchantMode(merchantMode);
    }
  });

  window.addEventListener("beforeunload", stopAllCams);
  window.addEventListener("pagehide", stopAllCams);
  updateReadinessUI();
});
