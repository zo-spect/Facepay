document.addEventListener("DOMContentLoaded", async () => {
  FacePay.bindLogoutButton();
  const alertEl = document.getElementById("qrAlert");
  const qrAmountInput = document.getElementById("qrAmountInput");
  const generateQrBtn = document.getElementById("generateQrBtn");
  const copyQrTokenBtn = document.getElementById("copyQrTokenBtn");
  const qrPreviewCard = document.getElementById("qrPreviewCard");
  const qrSvgHost = document.getElementById("qrSvgHost");
  const qrOwnerLabel = document.getElementById("qrOwnerLabel");
  const qrMetaLine = document.getElementById("qrMetaLine");
  const qrExpiryLine = document.getElementById("qrExpiryLine");

  const qrVideo = document.getElementById("qrVideo");
  const qrCamPlaceholder = document.getElementById("qrCamPlaceholder");
  const qrScanLine = document.getElementById("qrScanLine");
  const startQrCamBtn = document.getElementById("startQrCamBtn");
  const stopQrCamBtn = document.getElementById("stopQrCamBtn");
  const qrPasteInput = document.getElementById("qrPasteInput");
  const resolveQrBtn = document.getElementById("resolveQrBtn");
  const testTamperQrBtn = document.getElementById("testTamperQrBtn");
  const resolvedQrCard = document.getElementById("resolvedQrCard");
  const proceedQrPayBtn = document.getElementById("proceedQrPayBtn");

  // Ensure an active Customer or Merchant session before issuing/resolving QR.
  let hasSession = false;
  try {
    await FacePay.api("/api/me");
    hasSession = true;
  } catch (_) {
    try {
      await FacePay.api("/api/merchant/me");
      hasSession = true;
    } catch (_) {
      window.location.href = "/activate";
      return;
    }
  }
  if (!hasSession) return;

  let latestQrString = "";
  let resolvedState = null;
  let camMgr = new window.FacePayCamera.CameraManager(qrVideo);
  let scanLoopTimer = null;

  document.querySelectorAll(".qr-amt-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      qrAmountInput.value = chip.dataset.amt;
    });
  });

  generateQrBtn.addEventListener("click", async () => {
    FacePay.hideAlert(alertEl);
    generateQrBtn.disabled = true;
    try {
      const amt = qrAmountInput.value ? Number(qrAmountInput.value) : null;
      const res = await FacePay.api("/api/qr/create", {
        method: "POST",
        body: JSON.stringify({ amount: amt }),
      });
      latestQrString = res.qr_string;
      qrSvgHost.innerHTML = window.FacePayQR.renderQRCodeSVG(res.qr_string, 210);
      qrOwnerLabel.textContent = `${res.payload.label} (${res.payload.recipient_type})`;
      qrMetaLine.textContent = `${res.payload.target_id} \u2022 ${res.payload.amount ? res.payload.amount + " NR" : "Open Amount"}`;
      const expTime = new Date(res.payload.exp * 1000).toLocaleTimeString();
      qrExpiryLine.textContent = `QR ID: ${res.payload.qr_id} \u2022 Valid until ${expTime}`;
      qrPreviewCard.classList.remove("hidden");
      copyQrTokenBtn.classList.remove("hidden");
      qrPasteInput.value = res.qr_string;
      FacePay.showAlert(alertEl, "Signed QR generated cleanly. Ready to scan or verify!", "success");
    } catch (err) {
      FacePay.showAlert(alertEl, err.message || "Could not create signed QR.");
    } finally {
      generateQrBtn.disabled = false;
    }
  });

  copyQrTokenBtn.addEventListener("click", async () => {
    if (!latestQrString) return;
    try {
      await navigator.clipboard.writeText(latestQrString);
      FacePay.showAlert(alertEl, "Signed QR JSON copied to clipboard.", "info");
    } catch (_) {
      qrPasteInput.value = latestQrString;
      qrPasteInput.select();
    }
  });

  async function resolveQrString(raw) {
    FacePay.hideAlert(alertEl);
    resolvedQrCard.classList.add("hidden");
    resolvedState = null;
    if (!raw || !raw.trim()) {
      FacePay.showAlert(alertEl, "Paste or scan a signed FacePay QR payload first.");
      return;
    }
    try {
      const res = await FacePay.api("/api/qr/resolve", {
        method: "POST",
        body: JSON.stringify({ qr_string: raw.trim() }),
      });
      resolvedState = res;
      document.getElementById("resQrId").textContent = res.qr_id;
      document.getElementById("resQrType").textContent = res.resolved.recipient_type;
      document.getElementById("resQrName").textContent = res.resolved.label;
      document.getElementById("resQrTarget").textContent = res.resolved.target_id;
      document.getElementById("resQrAmount").textContent = res.amount ? `${Number(res.amount).toFixed(2)} NR` : "Open Amount";
      resolvedQrCard.classList.remove("hidden");
      FacePay.showAlert(alertEl, "Cryptographic QR signature verified!", "success");
    } catch (err) {
      FacePay.showAlert(alertEl, err.message || "QR verification failed.");
    }
  }

  resolveQrBtn.addEventListener("click", () => resolveQrString(qrPasteInput.value));

  testTamperQrBtn.addEventListener("click", async () => {
    const fake = JSON.stringify({
      v: 1,
      qr_id: "QR-TAMPER",
      recipient_type: "MERCHANT",
      target_id: "MERCH-CAFE-01",
      amount: 9999,
      exp: Math.floor(Date.now() / 1000) + 600,
      sig: "0000000000deadbeef",
    });
    qrPasteInput.value = fake;
    await resolveQrString(fake);
  });

  proceedQrPayBtn.addEventListener("click", () => {
    if (!resolvedState || !resolvedState.resolved) return;
    const qs = new URLSearchParams({
      qr_type: resolvedState.resolved.recipient_type,
      qr_target: resolvedState.resolved.target_id,
      qr_label: resolvedState.resolved.label,
    });
    if (resolvedState.amount) qs.set("qr_amount", String(resolvedState.amount));
    window.location.href = `/terminal.html?${qs.toString()}`;
  });

  function stopScanner() {
    if (scanLoopTimer) {
      clearInterval(scanLoopTimer);
      scanLoopTimer = null;
    }
    camMgr.stop();
    qrVideo.classList.add("hidden");
    qrScanLine.classList.add("hidden");
    qrCamPlaceholder.classList.remove("hidden");
    startQrCamBtn.classList.remove("hidden");
    stopQrCamBtn.classList.add("hidden");
  }

  startQrCamBtn.addEventListener("click", async () => {
    FacePay.hideAlert(alertEl);
    try {
      await camMgr.start();
      qrVideo.classList.remove("hidden");
      qrScanLine.classList.remove("hidden");
      qrCamPlaceholder.classList.add("hidden");
      startQrCamBtn.classList.add("hidden");
      stopQrCamBtn.classList.remove("hidden");

      if ("BarcodeDetector" in window) {
        const detector = new window.BarcodeDetector({ formats: ["qr_code"] });
        scanLoopTimer = setInterval(async () => {
          if (!camMgr.isActive()) return;
          try {
            const codes = await detector.detect(qrVideo);
            if (codes && codes.length > 0 && codes[0].rawValue) {
              qrPasteInput.value = codes[0].rawValue;
              stopScanner();
              await resolveQrString(codes[0].rawValue);
            }
          } catch (_) {}
        }, 450);
      } else {
        FacePay.showAlert(
          alertEl,
          "Webcam active, but this browser lacks BarcodeDetector API. Generate/copy a signed QR payload and click Verify QR Signature.",
          "info"
        );
      }
    } catch (err) {
      FacePay.showAlert(alertEl, err.message, "info");
    }
  });

  stopQrCamBtn.addEventListener("click", stopScanner);
  window.addEventListener("beforeunload", stopScanner);
});
