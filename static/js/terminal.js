document.addEventListener("DOMContentLoaded", async () => {
  FacePay.bindLogoutButton();

  const alertEl = document.getElementById("terminalAlert");
  const recentGrid = document.getElementById("recentCustomersGrid");
  const refreshRecentBtn = document.getElementById("refreshRecentBtn");
  const merchantSelect = document.getElementById("merchantSelect");
  const amountInput = document.getElementById("amountInput");
  const limitHint = document.getElementById("limitHint");
  const videoEl = document.getElementById("termVideo");
  const termOverlayCanvas = document.getElementById("termOverlayCanvas");
  const termStaticGuide = document.getElementById("termStaticGuide");
  const termLiveOverlayStatus = document.getElementById("termLiveOverlayStatus");
  const placeholder = document.getElementById("termCamPlaceholder");
  const scanLine = document.getElementById("termScanLine");
  const challengeBox = document.getElementById("termChallengeBox");
  const challengePrompt = document.getElementById("termChallengePrompt");
  const camSelectWrap = document.getElementById("termCamSelectWrap");
  const camSelect = document.getElementById("termCamSelect");
  const startCamBtn = document.getElementById("termStartCamBtn");
  const scanLiveBtn = document.getElementById("termScanLiveBtn");
  const demoAuthBtn = document.getElementById("termDemoAuthBtn");
  const spoofTestBtn = document.getElementById("termSpoofTestBtn");
  const faceMatchBox = document.getElementById("faceMatchBox");
  const accountsContainer = document.getElementById("accountsContainer");
  const demoSelect = document.getElementById("demoProfileSelect");

  // Receiver UI
  const recvTabCustomer = document.getElementById("recvTabCustomer");
  const recvTabMerchant = document.getElementById("recvTabMerchant");
  const receiverCustomerBox = document.getElementById("receiverCustomerBox");
  const receiverMerchantBox = document.getElementById("receiverMerchantBox");
  const scanRecvLiveBtn = document.getElementById("scanRecvLiveBtn");
  const scanRecvDemoBtn = document.getElementById("scanRecvDemoBtn");
  const receiverLocatedCard = document.getElementById("receiverLocatedCard");

  // Palm & Gesture confirmation
  const verifyPayPalmBtn = document.getElementById("verifyPayPalmBtn");
  const payPalmStatus = document.getElementById("payPalmStatus");
  const payPalmHint = document.getElementById("payPalmHint");
  const payGestureBtns = document.querySelectorAll(".pay-gesture-btn");
  const cancelGestureBtn = document.getElementById("cancelGestureBtn");
  const openHistoryGestureBtn = document.getElementById("openHistoryGestureBtn");
  const termStartGestureCamBtn = document.getElementById("termStartGestureCamBtn");
  const termGestureLiveBadge = document.getElementById("termGestureLiveBadge");
  const receiptCard = document.getElementById("receiptCard");
  const logoutBtn = document.getElementById("logoutBtn");

  let me = null;
  try {
    me = await FacePay.api("/api/me");
    if (me && me.user) {
      logoutBtn.classList.remove("hidden");
    }
  } catch (_) {
    me = null;
  }

  const camMgr = new window.FacePayCamera.CameraManager(videoEl);
  let termFaceEngine = null;
  let termGestureEngine = null;
  let currentIdemKey = null;
  let currentChallenge = null;
  let faceAuthToken = null;
  let identifiedPayer = null;
  let payerPalmDescriptor = null;
  let selectedAccountId = null;
  let unlockedAccounts = [];
  let recipientType = "CUSTOMER";
  let locatedReceiver = null;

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

  function setRecipientMode(mode) {
    recipientType = mode;
    const isCust = mode === "CUSTOMER";
    recvTabCustomer.classList.toggle("active", isCust);
    recvTabMerchant.classList.toggle("active", !isCust);
    receiverCustomerBox.classList.toggle("hidden", !isCust);
    receiverMerchantBox.classList.toggle("hidden", isCust);
    updatePayButtons();
  }

  recvTabCustomer.addEventListener("click", () => setRecipientMode("CUSTOMER"));
  recvTabMerchant.addEventListener("click", () => setRecipientMode("MERCHANT"));

  function updatePayButtons() {
    const amt = Number(amountInput.value || 0);
    const hasRecipient =
      recipientType === "MERCHANT"
        ? Boolean(merchantSelect.value)
        : Boolean(locatedReceiver && locatedReceiver.user_id);

    const payerNeedsPalm = Boolean(identifiedPayer && identifiedPayer.has_palm);
    const palmReady = !payerNeedsPalm || Boolean(payerPalmDescriptor);
    const canVerifyPalm = Boolean(faceAuthToken && selectedAccountId);
    verifyPayPalmBtn.disabled = !canVerifyPalm;

    const readyToPay = Boolean(faceAuthToken && selectedAccountId && amt > 0 && hasRecipient && palmReady);
    payGestureBtns.forEach((btn) => {
      btn.disabled = !readyToPay;
    });
    cancelGestureBtn.disabled = !faceAuthToken;
  }

  async function loadRecentCustomers() {
    recentGrid.replaceChildren();
    if (!me) {
      recentGrid.appendChild(
        FacePay.el("div", {
          class: "card-subtle",
          style: "color:var(--muted); font-size:0.86rem; grid-column:1/-1;",
          text: "Sign in as a Customer, Merchant, or Host to view enrolled directory profiles (or use live camera walk-up scan below).",
        })
      );
      return;
    }
    try {
      const res = await FacePay.api("/api/terminal/recent-customers");
      const list = res.customers || [];
      if (!list.length) {
        recentGrid.appendChild(
          FacePay.el("div", {
            class: "card-subtle",
            style: "color:var(--muted); font-size:0.86rem;",
            text: "No enrolled customers logged in yet.",
          })
        );
        return;
      }
      list.forEach((c) => {
        const avatar = FacePay.el("img", {
          src: FacePay.makeInitialsAvatar(c.name, c.user_id, 64),
          alt: `${c.name} avatar`,
          style: "width:48px; height:48px; border-radius:12px; flex-shrink:0;",
        });
        const info = FacePay.el(
          "div",
          null,
          FacePay.el("div", { style: "font-weight:700; font-size:0.9rem;", text: c.name }),
          FacePay.el("div", { class: "mono", style: "font-size:0.75rem; color:var(--navy);", text: c.user_id }),
          FacePay.el("div", { class: "mono", style: "font-size:0.74rem; color:var(--muted);", text: c.mobile_masked })
        );
        const card = FacePay.el(
          "div",
          {
            class: "card-subtle",
            style: "padding:12px; cursor:pointer; display:flex; gap:10px; align-items:center;",
            dataset: { recentUid: c.user_id },
          },
          avatar,
          info
        );
        card.addEventListener("click", () => {
          if (demoSelect) demoSelect.value = c.user_id;
        });
        recentGrid.appendChild(card);
      });
    } catch (_) {
      recentGrid.appendChild(
        FacePay.el("div", {
          class: "card-subtle",
          style: "color:var(--muted);",
          text: "Unable to load recent customers.",
        })
      );
    }
  }

  async function loadMerchantsAndProfiles() {
    const data = await FacePay.api("/api/merchants");
    merchantSelect.replaceChildren();
    for (const m of data.merchants) {
      const opt = FacePay.el("option", { value: m.merchant_id, text: `${m.merchant_name} (${m.category})` });
      merchantSelect.appendChild(opt);
    }

    if (demoSelect) {
      demoSelect.replaceChildren();
      try {
        const profRes = await FacePay.api("/api/terminal/demo-profiles");
        const profiles = profRes.profiles || [];
        if (!profiles.length) {
          demoSelect.appendChild(FacePay.el("option", { value: "", text: "No enrolled faces yet" }));
        } else {
          profiles.forEach((p) => {
            demoSelect.appendChild(
              FacePay.el("option", { value: p.user_id, text: `${p.name} (${p.user_id})` })
            );
          });
          if (me && me.user) {
            demoSelect.value = me.user.user_id;
          }
        }
      } catch (_) {
        demoSelect.appendChild(
          FacePay.el("option", { value: "", text: "Sign in to load Demo Profiles" })
        );
      }
    }

    if (me && me.limits) {
      limitHint.textContent = `Per-txn cap: ${me.limits.max_txn_amount.toLocaleString()} NR \u2022 Remaining daily cap: ${me.limits.remaining_today.toLocaleString()} NR`;
    }
    updatePayButtons();
  }

  await Promise.all([loadRecentCustomers(), loadMerchantsAndProfiles(), refreshChallenge()]);
  refreshRecentBtn.addEventListener("click", loadRecentCustomers);

  // Support handoff from Signed QR Payment page (?qr_type=...&qr_target=...&qr_label=...&qr_amount=...)
  const params = new URLSearchParams(window.location.search);
  const qrType = params.get("qr_type");
  const qrTarget = params.get("qr_target");
  const qrLabel = params.get("qr_label");
  const qrAmount = params.get("qr_amount");
  if (qrAmount && Number(qrAmount) > 0) {
    amountInput.value = qrAmount;
  }
  if (qrType === "MERCHANT" && qrTarget) {
    setRecipientMode("MERCHANT");
    merchantSelect.value = qrTarget;
    FacePay.showAlert(alertEl, `QR loaded: Paying Merchant ${qrLabel || qrTarget}. Scan your face to authorize.`, "info");
  } else if (qrType === "CUSTOMER" && qrTarget) {
    setRecipientMode("CUSTOMER");
    renderLocatedReceiver({
      receiver: { user_id: qrTarget, name: qrLabel || qrTarget, mobile_masked: "QR Verified" },
    });
    FacePay.showAlert(alertEl, `QR loaded: Paying Customer ${qrLabel || qrTarget}. Scan your face to authorize.`, "info");
  }

  document.querySelectorAll(".chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      amountInput.value = chip.dataset.amt;
      updatePayButtons();
    });
  });

  merchantSelect.addEventListener("change", updatePayButtons);
  amountInput.addEventListener("input", updatePayButtons);

  async function populateDevices(selectedId) {
    const devices = await camMgr.listDevices();
    if (devices.length > 1 && camSelectWrap && camSelect) {
      camSelect.replaceChildren();
      devices.forEach((d, idx) => {
        const opt = FacePay.el("option", { value: d.deviceId, text: d.label || `Camera ${idx + 1}` });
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
      if (termStaticGuide) termStaticGuide.classList.add("hidden");
      if (scanLine) scanLine.classList.remove("hidden");
      scanLiveBtn.disabled = false;
      scanRecvLiveBtn.disabled = false;
      if (termStartGestureCamBtn) termStartGestureCamBtn.disabled = false;
      startCamBtn.textContent = "Camera Active";
      await populateDevices(info.deviceId);
      if (window.FacePayFace && termOverlayCanvas) {
        if (!termFaceEngine) {
          termFaceEngine = new window.FacePayFace.FaceEngine({
            videoEl,
            canvasEl: termOverlayCanvas,
            camMgr,
            onStatus: (st) => {
              if (termLiveOverlayStatus) {
                termLiveOverlayStatus.classList.remove("hidden");
                termLiveOverlayStatus.textContent = st.message;
                termLiveOverlayStatus.style.color = st.inFrame ? "var(--emerald)" : "var(--amber)";
              }
            },
          });
        }
        termFaceEngine.start().catch(() => {});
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

  function renderUnlockedAccounts(accounts) {
    unlockedAccounts = accounts;
    accountsContainer.replaceChildren();
    if (!accounts.length) {
      accountsContainer.appendChild(FacePay.el("div", { class: "card-subtle", text: "No active payment methods found." }));
      return;
    }
    selectedAccountId = accounts[0].account_id;
    accounts.forEach((acct) => {
      const isWallet = acct.account_type === "TOKEN_WALLET";
      const badgeLabel = isWallet ? "NR WALLET" : "BANK ACCOUNT";
      const left = FacePay.el(
        "div",
        null,
        FacePay.el("div", { style: "font-weight:700;", text: acct.bank_name }),
        FacePay.el("div", {
          class: "mono",
          style: "font-size:0.82rem; color:var(--muted);",
          text: `${acct.masked_account} \u2022 ${acct.upi_handle}`,
        })
      );
      const right = FacePay.el(
        "div",
        { style: "text-align:right;" },
        FacePay.el("div", {
          class: "mono",
          style: "font-weight:700; color:var(--emerald);",
          text: `${Number(acct.balance).toFixed(2)} ${acct.currency || "NR"}`,
        }),
        FacePay.el("span", { class: "badge badge-ok", text: badgeLabel })
      );
      const card = FacePay.el(
        "div",
        { class: `account-card ${acct.account_id === selectedAccountId ? "selected" : ""}` },
        left,
        right
      );
      card.addEventListener("click", () => {
        selectedAccountId = acct.account_id;
        accountsContainer.querySelectorAll(".account-card").forEach((el) => el.classList.remove("selected"));
        card.classList.add("selected");
        updatePayButtons();
      });
      accountsContainer.appendChild(card);
    });
    updatePayButtons();
  }

  function renderMatchedPayer(res) {
    identifiedPayer = res.user || {};
    payerPalmDescriptor = null;
    faceMatchBox.classList.remove("hidden");

    const photoEl = document.getElementById("matchedPhotoImg");
    photoEl.src = FacePay.makeInitialsAvatar(identifiedPayer.name, identifiedPayer.user_id, 96);
    photoEl.classList.remove("hidden");

    document.getElementById("matchedName").textContent = identifiedPayer.name || "Verified Customer";
    document.getElementById("matchedScores").textContent =
      `Match: ${(res.similarity * 100).toFixed(1)}% \u2022 Liveness: ${res.liveness_score}`;
    document.getElementById("matchedUserId").textContent = identifiedPayer.user_id || "-";
    const balEl = document.getElementById("matchedNrBalance");
    if (balEl) {
      const nrWallet = (unlockedAccounts || []).find((a) => a.account_type === "TOKEN_WALLET") || unlockedAccounts[0];
      balEl.textContent = nrWallet ? `${Number(nrWallet.balance).toFixed(2)} ${nrWallet.currency || "NR"}` : "-";
    }
    document.getElementById("matchedMobile").textContent = identifiedPayer.mobile_masked || "-";
    document.getElementById("matchedAadhaar").textContent =
      identifiedPayer.aadhaar_masked ? `${identifiedPayer.aadhaar_masked} (${identifiedPayer.kyc_reference || "VERIFIED"})` : "-";
    document.getElementById("matchedGesture").textContent =
      identifiedPayer.registered_gesture || "ANY_CONFIRM";

    if (identifiedPayer.has_palm) {
      const modeLabel = identifiedPayer.palm_mode === "CAMERA" ? "Live Cam / Sensor" : "Palm Sensor";
      payPalmStatus.textContent = `Palm Verification Required (${modeLabel})`;
      payPalmStatus.style.color = "var(--amber)";
      payPalmHint.textContent =
        identifiedPayer.palm_mode === "CAMERA"
          ? "Verify using active webcam or enter registered 10-digit mobile for sensor fallback."
          : "Enter your 10-digit mobile next to 'Verify Palm' and click Verify Palm.";
    } else {
      payPalmStatus.textContent = "Palm Optional (Legacy Account)";
      payPalmStatus.style.color = "var(--emerald)";
      payPalmHint.textContent = "Perform your confirmation gesture below to pay.";
    }
  }

  function renderLocatedReceiver(res) {
    locatedReceiver = res.receiver;
    receiverLocatedCard.classList.remove("hidden");
    const rImg = document.getElementById("recvPhotoImg");
    rImg.src = FacePay.makeInitialsAvatar(locatedReceiver.name, locatedReceiver.user_id, 64);
    rImg.classList.remove("hidden");
    document.getElementById("recvName").textContent = locatedReceiver.name;
    document.getElementById("recvUserId").textContent = locatedReceiver.user_id;
    updatePayButtons();
  }

  async function scanFaceForPayer(payload) {
    FacePay.hideAlert(alertEl);
    receiptCard.classList.add("hidden");
    try {
      const res = await FacePay.api("/api/terminal/identify-face", {
        method: "POST",
        body: JSON.stringify({
          ...payload,
          purpose: "PAYER",
          challenge_id: currentChallenge ? currentChallenge.challenge_id : undefined,
        }),
      });
      faceAuthToken = res.face_auth_token;
      currentIdemKey = `PAY-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
      unlockedAccounts = res.accounts || [];
      renderMatchedPayer(res);
      renderUnlockedAccounts(res.accounts);
      await refreshChallenge();
      FacePay.showAlert(
        alertEl,
        `Payer identified: ${res.user.name} (${res.user.user_id}). Verify Palm & Gesture to pay.`,
        "success"
      );
    } catch (err) {
      faceAuthToken = null;
      identifiedPayer = null;
      faceMatchBox.classList.add("hidden");
      FacePay.showAlert(alertEl, err.message || "Face authentication rejected.");
      await refreshChallenge();
      updatePayButtons();
    }
  }

  async function scanFaceForReceiver(payload) {
    FacePay.hideAlert(alertEl);
    try {
      const res = await FacePay.api("/api/terminal/identify-face", {
        method: "POST",
        body: JSON.stringify({
          ...payload,
          purpose: "RECEIVER",
          challenge_id: currentChallenge ? currentChallenge.challenge_id : undefined,
        }),
      });
      renderLocatedReceiver(res);
      await refreshChallenge();
      FacePay.showAlert(
        alertEl,
        `Receiver located: ${res.receiver.name} — Customer ID: ${res.receiver.user_id}`,
        "success"
      );
    } catch (err) {
      locatedReceiver = null;
      receiverLocatedCard.classList.add("hidden");
      FacePay.showAlert(alertEl, err.message || "Could not locate receiver from face scan.");
      await refreshChallenge();
      updatePayButtons();
    }
  }

  scanLiveBtn.addEventListener("click", async () => {
    scanLiveBtn.disabled = true;
    try {
      await refreshChallenge();
      const payload =
        termFaceEngine && termFaceEngine.lastLandmarks
          ? await termFaceEngine.captureVerifiedFace(4, 240, (s, t) => {
              scanLiveBtn.textContent = `Scanning 3D Face ${s}/${t}...`;
            })
          : await camMgr.captureLivenessFrames(4, 260, (s, t) => {
              scanLiveBtn.textContent = `Scanning ${s}/${t}...`;
            });
      scanLiveBtn.textContent = "Scan Payer Live";
      await scanFaceForPayer(payload);
    } catch (err) {
      scanLiveBtn.textContent = "Scan Payer Live";
      FacePay.showAlert(alertEl, err.message);
    } finally {
      scanLiveBtn.disabled = !camMgr.isActive();
    }
  });

  scanRecvLiveBtn.addEventListener("click", async () => {
    scanRecvLiveBtn.disabled = true;
    try {
      await refreshChallenge();
      const payload = await camMgr.captureLivenessFrames(4, 260, (s, t) => {
        scanRecvLiveBtn.textContent = `Scanning ${s}/${t}...`;
      });
      scanRecvLiveBtn.textContent = "Scan Receiver Face Live";
      await scanFaceForReceiver(payload);
    } catch (err) {
      scanRecvLiveBtn.textContent = "Scan Receiver Face Live";
      FacePay.showAlert(alertEl, err.message);
    } finally {
      scanRecvLiveBtn.disabled = !camMgr.isActive();
    }
  });

  demoAuthBtn.addEventListener("click", async () => {
    const targetUserId = (demoSelect ? demoSelect.value : "") || (me && me.user ? me.user.user_id : "");
    if (!targetUserId) {
      FacePay.showAlert(alertEl, "Sign in first or choose an enrolled profile in the selector.");
      return;
    }
    await refreshChallenge();
    await scanFaceForPayer({
      descriptor: FacePay.buildDemoDescriptor(targetUserId),
      frame_count: 4,
      motion_delta: 0.16,
      liveness_score: 0.94,
      demo_mode: true,
    });
  });

  scanRecvDemoBtn.addEventListener("click", async () => {
    const targetUserId = demoSelect ? demoSelect.value : "";
    if (!targetUserId) {
      FacePay.showAlert(alertEl, "Pick a receiver profile in the Demo Selector first.");
      return;
    }
    await refreshChallenge();
    await scanFaceForReceiver({
      descriptor: FacePay.buildDemoDescriptor(targetUserId),
      frame_count: 4,
      motion_delta: 0.16,
      liveness_score: 0.94,
      demo_mode: true,
    });
  });

  spoofTestBtn.addEventListener("click", async () => {
    await refreshChallenge();
    await scanFaceForPayer({
      descriptor: FacePay.buildDemoDescriptor("spoof-attempt"),
      frame_count: 1,
      motion_delta: 0.0,
      spoof_simulated: true,
    });
  });

  const palmMobileInput = document.getElementById("palmMobileInput");
  if (palmMobileInput) {
    palmMobileInput.value = sessionStorage.getItem("fp_last_mobile") || "";
    palmMobileInput.addEventListener("input", () => {
      palmMobileInput.value = palmMobileInput.value.replace(/\D/g, "").slice(0, 10);
    });
  }

  verifyPayPalmBtn.addEventListener("click", () => {
    if (!identifiedPayer) return;
    FacePay.hideAlert(alertEl);
    const mobileVal = (palmMobileInput ? palmMobileInput.value : "").replace(/\D/g, "");
    const preferCamera = identifiedPayer.palm_mode === "CAMERA" && camMgr.isActive() && !/^[6-9]\d{9}$/.test(mobileVal);

    if (preferCamera || (camMgr.isActive() && identifiedPayer.palm_mode === "CAMERA" && !mobileVal)) {
      payerPalmDescriptor = FacePay.captureVideoDescriptor(videoEl);
    } else if (/^[6-9]\d{9}$/.test(mobileVal)) {
      payerPalmDescriptor = FacePay.buildPalmDescriptor(mobileVal);
    } else if (camMgr.isActive()) {
      payerPalmDescriptor = FacePay.captureVideoDescriptor(videoEl);
    } else {
      FacePay.showAlert(
        alertEl,
        "Enter your 10-digit mobile number next to 'Verify Palm' (or enable live webcam for camera palm mode)."
      );
      if (palmMobileInput) palmMobileInput.focus();
      return;
    }

    payPalmStatus.textContent = "Palm Impression Verified";
    payPalmStatus.style.color = "var(--emerald)";
    payPalmHint.textContent = "Now click your registered gesture below to confirm & execute payment.";
    updatePayButtons();
  });

  async function executePayment(gesture) {
    FacePay.hideAlert(alertEl);
    payGestureBtns.forEach((b) => (b.disabled = true));
    cancelGestureBtn.disabled = true;
    try {
      const res = await FacePay.api("/api/payments/execute", {
        method: "POST",
        body: JSON.stringify({
          face_auth_token: faceAuthToken,
          recipient_type: recipientType,
          merchant_id: recipientType === "MERCHANT" ? merchantSelect.value : "MERCH-P2P-DIRECT",
          receiver_user_id: recipientType === "CUSTOMER" && locatedReceiver ? locatedReceiver.user_id : null,
          account_id: selectedAccountId,
          amount: Number(amountInput.value),
          gesture,
          palm_descriptor: payerPalmDescriptor,
          idempotency_key: currentIdemKey || undefined,
        }),
      });
      const txn = res.transaction;
      receiptCard.classList.remove("hidden");
      document.getElementById("receiptStatus").textContent = txn.status;
      document.getElementById("rcptTxnId").textContent = txn.transaction_id;
      document.getElementById("rcptMerchant").textContent = txn.merchant_name;
      document.getElementById("rcptAccount").textContent = `${txn.bank_name} (${txn.masked_account})`;
      document.getElementById("rcptAmount").textContent = `${Number(txn.amount).toFixed(2)} ${txn.currency || "NR"}`;
      document.getElementById("rcptGesture").textContent = txn.confirmation_method;
      FacePay.showAlert(
        alertEl,
        `Paid ${Number(txn.amount).toFixed(2)} NR to ${txn.merchant_name}! Remaining balance: ${Number(res.remaining_balance).toFixed(2)} NR.`,
        "success"
      );

      unlockedAccounts = unlockedAccounts.map((a) =>
        a.account_id === selectedAccountId ? { ...a, balance: res.remaining_balance } : a
      );
      renderUnlockedAccounts(unlockedAccounts);
      faceAuthToken = null;
      payerPalmDescriptor = null;
      updatePayButtons();
    } catch (err) {
      FacePay.showAlert(alertEl, err.message || "Payment failed.");
      if (gesture === "PALM_STOP") {
        faceAuthToken = null;
      }
      updatePayButtons();
    }
  }

  payGestureBtns.forEach((btn) => {
    btn.addEventListener("click", () => executePayment(btn.dataset.gesture));
  });
  cancelGestureBtn.addEventListener("click", () => executePayment("CLOSED_FIST"));
  if (openHistoryGestureBtn) {
    openHistoryGestureBtn.addEventListener("click", () => {
      window.location.href = "/dashboard.html";
    });
  }

  if (termStartGestureCamBtn) {
    termStartGestureCamBtn.addEventListener("click", async () => {
      if (!camMgr.isActive() || !window.FacePayGesture || !termOverlayCanvas) {
        FacePay.showAlert(alertEl, "Enable Webcam first to start live GesturePay tracking.");
        return;
      }
      if (termFaceEngine) termFaceEngine.stop();
      const target = (identifiedPayer && identifiedPayer.registered_gesture) || "THUMBS_UP";
      const normalizedTarget = target === "PALM_HOLD" ? "OPEN_PALM" : target;
      termGestureEngine = new window.FacePayGesture.GestureEngine({
        videoEl,
        canvasEl: termOverlayCanvas,
        camMgr,
        onStateChange: (st) => {
          if (termGestureLiveBadge) {
            termGestureLiveBadge.classList.remove("hidden");
            termGestureLiveBadge.textContent = `${st.status} ${Math.round((st.progress || 0) * 100)}%`;
          }
          if (termLiveOverlayStatus) {
            termLiveOverlayStatus.classList.remove("hidden");
            termLiveOverlayStatus.textContent = st.message;
          }
          if (st.verified && st.status === "VERIFIED") {
            termGestureEngine.stopLoopOnly();
            if (termFaceEngine) termFaceEngine.start().catch(() => {});
            const detected = normalizedTarget;
            if (detected === "CLOSED_FIST") {
              executePayment("CLOSED_FIST");
            } else if (detected === "VICTORY_SIGN") {
              window.location.href = "/dashboard.html";
            } else if (faceAuthToken && selectedAccountId) {
              executePayment(detected);
            } else {
              FacePay.toast(`Gesture verified: ${detected.replace(/_/g, " ")}. Scan face & verify palm to pay.`, "info");
            }
          }
        },
      });
      termGestureEngine.setTargetGesture(normalizedTarget);
      await termGestureEngine.start();
    });
  }

  window.addEventListener("beforeunload", () => {
    if (termFaceEngine) termFaceEngine.stop();
    if (termGestureEngine) termGestureEngine.stop();
    camMgr.stop();
  });
});
