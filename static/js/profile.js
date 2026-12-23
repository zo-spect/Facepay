document.addEventListener("DOMContentLoaded", async () => {
  FacePay.bindLogoutButton();
  const alertEl = document.getElementById("profileAlert");
  const form = document.getElementById("profileUpdateForm");
  const nameInput = document.getElementById("profNameInput");
  const gestureSelect = document.getElementById("profGestureSelect");
  const palmModeSelect = document.getElementById("profPalmModeSelect");
  const currPwInput = document.getElementById("profCurrPw");
  const newPwInput = document.getElementById("profNewPw");
  const saveBtn = document.getElementById("profSaveBtn");
  const revokeBtn = document.getElementById("profRevokeBioBtn");
  const alertsList = document.getElementById("profAlertsList");
  const refreshAlertsBtn = document.getElementById("refreshProfAlertsBtn");

  async function loadProfile() {
    const data = await FacePay.requireSession();
    const u = data.user;
    const k = data.kyc;
    const b = data.biometric;

    document.getElementById("profAvatar").src = FacePay.makeInitialsAvatar(u.name, u.user_id, 64);
    document.getElementById("profNameHeading").textContent = u.name;
    document.getElementById("profUserId").textContent = u.user_id;
    document.getElementById("profKycBadge").textContent = u.kyc_status;
    document.getElementById("profKycBadge").className =
      `badge ${u.kyc_status === "VERIFIED" ? "badge-ok" : "badge-warn"}`;

    document.getElementById("profMobile").textContent = u.mobile_masked;
    document.getElementById("profDob").textContent = u.dob;
    document.getElementById("profAadhaar").textContent = k
      ? `${k.aadhaar_masked} (${k.kyc_reference})`
      : "Not Completed";

    const bioNode = document.getElementById("profBioStatus");
    bioNode.replaceChildren();
    if (b) {
      bioNode.appendChild(
        FacePay.el("span", { class: "badge badge-ok", text: `ACTIVE v${b.version} (Template-Only)` })
      );
      revokeBtn.classList.remove("hidden");
    } else {
      bioNode.appendChild(FacePay.el("span", { class: "badge badge-warn", text: "NOT ENROLLED" }));
      revokeBtn.classList.add("hidden");
    }

    document.getElementById("profFactors").textContent =
      `Palm: ${u.has_palm ? u.palm_mode || "CAMERA" : "NOT SET"} \u2022 Gesture: ${u.registered_gesture || "ANY"}`;

    nameInput.value = u.name || "";
    if (u.registered_gesture) gestureSelect.value = u.registered_gesture;
    if (u.palm_mode) palmModeSelect.value = u.palm_mode;
  }

  async function loadAlerts() {
    alertsList.replaceChildren();
    try {
      const res = await FacePay.api("/api/security-alerts");
      const list = res.alerts || [];
      if (!list.length) {
        alertsList.appendChild(
          FacePay.el("div", {
            class: "card-subtle",
            style: "color:var(--muted);",
            text: "No security alerts on your account. Everything looks healthy.",
          })
        );
        return;
      }
      list.forEach((a) => {
        const badgeCls =
          a.severity === "HIGH" ? "badge-err" : a.severity === "MEDIUM" ? "badge-warn" : "badge-info";
        const row = FacePay.el(
          "div",
          { class: "card-subtle", style: "display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap;" },
          FacePay.el(
            "div",
            null,
            FacePay.el(
              "div",
              { style: "display:flex; gap:8px; align-items:center; margin-bottom:4px;" },
              FacePay.el("span", { class: `badge ${badgeCls}`, text: a.severity }),
              FacePay.el("span", { class: "mono", style: "font-size:0.8rem; color:var(--navy);", text: a.category })
            ),
            FacePay.el("div", { style: "font-size:0.9rem;", text: a.message })
          ),
          FacePay.el("div", {
            class: "mono",
            style: "font-size:0.78rem; color:var(--muted);",
            text: a.created_at.slice(0, 19).replace("T", " "),
          })
        );
        alertsList.appendChild(row);
      });
    } catch (_) {
      alertsList.appendChild(
        FacePay.el("div", { class: "card-subtle", text: "Unable to load security alerts." })
      );
    }
  }

  await Promise.all([loadProfile(), loadAlerts()]);

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    FacePay.hideAlert(alertEl);
    const payload = {
      name: nameInput.value.trim(),
      gesture: gestureSelect.value,
      palm_mode: palmModeSelect.value,
    };
    if (newPwInput.value) {
      payload.current_password = currPwInput.value;
      payload.new_password = newPwInput.value;
    }

    saveBtn.disabled = true;
    saveBtn.textContent = "Saving...";
    try {
      await FacePay.api("/api/profile/update", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      currPwInput.value = "";
      newPwInput.value = "";
      await loadProfile();
      FacePay.showAlert(alertEl, "Security profile updated successfully.", "success");
    } catch (err) {
      FacePay.showAlert(alertEl, err.message || "Could not update profile.");
    } finally {
      saveBtn.disabled = false;
      saveBtn.textContent = "Save Security Changes";
    }
  });

  revokeBtn.addEventListener("click", async () => {
    FacePay.hideAlert(alertEl);
    try {
      await FacePay.api("/api/biometrics/revoke", { method: "POST", body: "{}" });
      await Promise.all([loadProfile(), loadAlerts()]);
      FacePay.showAlert(alertEl, "Active face template revoked. Visit Face Enroll to re-enroll.", "info");
    } catch (err) {
      FacePay.showAlert(alertEl, err.message);
    }
  });

  refreshAlertsBtn.addEventListener("click", loadAlerts);
});
