document.addEventListener("DOMContentLoaded", async () => {
  FacePay.bindLogoutButton();
  const alertEl = document.getElementById("enrollAlert");
  const videoEl = document.getElementById("enrollVideo");
  const overlayCanvas = document.getElementById("enrollOverlayCanvas");
  const staticGuide = document.getElementById("enrollStaticGuide");
  const faceLiveStatus = document.getElementById("enrollFaceLiveStatus");
  const consentCheckbox = document.getElementById("enrollConsentCheckbox");
  const placeholder = document.getElementById("cameraPlaceholder");
  const scanLine = document.getElementById("enrollScanLine");
  const challengeBox = document.getElementById("livenessChallengeBox");
  const challengePrompt = document.getElementById("livenessChallengePrompt");
  const camSelectWrap = document.getElementById("enrollCamSelectWrap");
  const camSelect = document.getElementById("enrollCamSelect");
  const startCamBtn = document.getElementById("startCamBtn");
  const captureBtn = document.getElementById("captureEnrollBtn");
  const demoBtn = document.getElementById("demoEnrollBtn");
  const goTerminalBtn = document.getElementById("goTerminalBtn");
  const revokeBtn = document.getElementById("revokeTplBtn");
  const photoWrap = document.getElementById("enrolledPhotoWrap");
  const photoImg = document.getElementById("enrolledPhotoImg");

  const session = await FacePay.requireSession();
  if (session.user.kyc_status !== "VERIFIED") {
    window.location.href = "/kyc.html";
    return;
  }

  let currentChallenge = null;
  let faceEngine = null;
  const camMgr = new window.FacePayCamera.CameraManager(videoEl);

  async function refreshChallenge() {
    try {
      const res = await FacePay.api("/api/terminal/liveness-challenge", {
        method: "POST",
        body: "{}",
      });
      currentChallenge = res.challenge;
      if (challengeBox && challengePrompt && currentChallenge) {
        challengePrompt.textContent = currentChallenge.prompt;
        challengeBox.classList.remove("hidden");
      }
    } catch (_) {
      currentChallenge = null;
    }
  }

  function renderProfile(data) {
    document.getElementById("enrollUserName").textContent = `${data.user.name} (${data.user.mobile_masked})`;
    document.getElementById("enrollKycRef").textContent = data.user.kyc_reference || "-";
    const bio = data.biometric;
    if (bio) {
      document.getElementById("enrollTplStatus").innerHTML = `<span class="badge badge-ok">ACTIVE (Template-Only)</span>`;
      document.getElementById("enrollTplVer").textContent = `v${bio.version} (${bio.template_id})`;
      document.getElementById("enrollLiveness").textContent = String(bio.liveness_score);
      photoImg.src = FacePay.makeInitialsAvatar(data.user.name, data.user.user_id, 110);
      photoWrap.classList.remove("hidden");
      goTerminalBtn.classList.remove("hidden");
      revokeBtn.classList.remove("hidden");
    } else {
      document.getElementById("enrollTplStatus").innerHTML = `<span class="badge badge-warn">NOT ENROLLED</span>`;
      document.getElementById("enrollTplVer").textContent = "-";
      document.getElementById("enrollLiveness").textContent = "-";
      photoWrap.classList.add("hidden");
      goTerminalBtn.classList.add("hidden");
      revokeBtn.classList.add("hidden");
    }
  }

  renderProfile(session);
  await refreshChallenge();

  async function populateDevices(selectedId) {
    const devices = await camMgr.listDevices();
    if (devices.length > 1 && camSelectWrap && camSelect) {
      camSelect.innerHTML = "";
      devices.forEach((d, idx) => {
        const opt = document.createElement("option");
        opt.value = d.deviceId;
        opt.textContent = d.label || `Camera ${idx + 1}`;
        if (d.deviceId === selectedId) opt.selected = true;
        camSelect.appendChild(opt);
      });
      camSelectWrap.classList.remove("hidden");
    }
  }

  startCamBtn.addEventListener("click", async () => {
    FacePay.hideAlert(alertEl);
    try {
      const info = await camMgr.start();
      videoEl.classList.remove("hidden");
      placeholder.classList.add("hidden");
      if (staticGuide) staticGuide.classList.add("hidden");
      if (scanLine) scanLine.classList.remove("hidden");
      captureBtn.disabled = false;
      startCamBtn.textContent = "Camera Active";
      await populateDevices(info.deviceId);
      if (window.FacePayFace && overlayCanvas) {
        if (!faceEngine) {
          faceEngine = new window.FacePayFace.FaceEngine({
            videoEl,
            canvasEl: overlayCanvas,
            camMgr,
            onStatus: (st) => {
              if (faceLiveStatus) {
                faceLiveStatus.classList.remove("hidden");
                faceLiveStatus.textContent = `${st.message}${st.blinks ? ` \u2022 Blinks: ${st.blinks}` : ""}`;
                faceLiveStatus.style.color = st.inFrame ? "var(--emerald)" : "var(--amber)";
              }
            },
          });
        }
        faceEngine.start().catch(() => {});
      }
    } catch (err) {
      FacePay.showAlert(alertEl, err.message, "info");
    }
  });

  if (camSelect) {
    camSelect.addEventListener("change", async () => {
      if (!camSelect.value) return;
      try {
        await camMgr.start(camSelect.value);
      } catch (err) {
        FacePay.showAlert(alertEl, err.message);
      }
    });
  }

  async function submitEnrollment(payload) {
    FacePay.hideAlert(alertEl);
    captureBtn.disabled = true;
    demoBtn.disabled = true;
    try {
      const reqBody = {
        ...payload,
        challenge_id: currentChallenge ? currentChallenge.challenge_id : undefined,
      };
      const res = await FacePay.api("/api/biometrics/enroll", {
        method: "POST",
        body: JSON.stringify(reqBody),
      });
      const updated = await FacePay.api("/api/me");
      renderProfile(updated);
      await refreshChallenge();
      FacePay.showAlert(
        alertEl,
        `Face template v${res.biometric.version} encrypted & stored (no raw photos retained). Opening terminal...`,
        "success"
      );
    } catch (err) {
      FacePay.showAlert(alertEl, err.message || "Enrollment failed.");
      await refreshChallenge();
    } finally {
      captureBtn.disabled = !camMgr.isActive();
      demoBtn.disabled = false;
    }
  }

  captureBtn.addEventListener("click", async () => {
    if (consentCheckbox && !consentCheckbox.checked) {
      FacePay.showAlert(alertEl, "Please accept biometric enrollment consent before enrolling your face.");
      return;
    }
    try {
      await refreshChallenge();
      let livenessPayload;
      if (faceEngine && faceEngine.lastLandmarks) {
        livenessPayload = await faceEngine.captureVerifiedFace(4, 260, (step, total) => {
          captureBtn.textContent = `Capturing 3D Face ${step}/${total}...`;
        });
      } else {
        livenessPayload = await camMgr.captureLivenessFrames(4, 260, (step, total) => {
          captureBtn.textContent = `Capturing Frame ${step}/${total}...`;
        });
      }
      captureBtn.textContent = "Capture Live Face & Enroll";
      await submitEnrollment(livenessPayload);
    } catch (err) {
      captureBtn.textContent = "Capture Live Face & Enroll";
      FacePay.showAlert(alertEl, err.message || "Failed to capture live frames.");
    }
  });

  demoBtn.addEventListener("click", async () => {
    await refreshChallenge();
    const demoDescriptor = FacePay.buildDemoDescriptor(session.user.user_id);
    await submitEnrollment({
      descriptor: demoDescriptor,
      frame_count: 3,
      liveness_score: 0.93,
      motion_delta: 0.11,
      demo_mode: true,
    });
  });

  revokeBtn.addEventListener("click", async () => {
    FacePay.hideAlert(alertEl);
    try {
      await FacePay.api("/api/biometrics/revoke", { method: "POST", body: "{}" });
      const updated = await FacePay.api("/api/me");
      renderProfile(updated);
      FacePay.showAlert(alertEl, "Active biometric template revoked.", "info");
    } catch (err) {
      FacePay.showAlert(alertEl, err.message);
    }
  });

  window.addEventListener("beforeunload", () => {
    if (faceEngine) faceEngine.stop();
    camMgr.stop();
  });
});
