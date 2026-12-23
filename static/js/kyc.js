document.addEventListener("DOMContentLoaded", async () => {
  FacePay.bindLogoutButton();

  const alertEl = document.getElementById("kycAlert");
  const aadhaarInput = document.getElementById("aadhaarInput");
  const toggleBtn = document.getElementById("toggleAadhaarBtn");
  const verhoeffHint = document.getElementById("verhoeffHint");
  const consentCheckbox = document.getElementById("consentCheckbox");
  const form = document.getElementById("kycForm");
  const submitBtn = document.getElementById("kycSubmitBtn");
  const genDemoBtn = document.getElementById("genDemoAadhaarBtn");
  const verifiedBanner = document.getElementById("verifiedBanner");

  let me;
  try {
    me = await FacePay.requireSession();
  } catch (_) {
    return;
  }

  function renderProfile(data) {
    document.getElementById("userNameVal").textContent = data.user.name;
    document.getElementById("userMobileVal").textContent = data.user.mobile_masked;
    document.getElementById("userDobVal").textContent = data.user.dob;

    const statusEl = document.getElementById("userKycStatus");
    if (data.user.kyc_status === "VERIFIED" && data.kyc) {
      statusEl.innerHTML = `<span class="badge badge-ok">VERIFIED</span>`;
      verifiedBanner.classList.remove("hidden");
      document.getElementById("kycRefBadge").textContent = data.kyc.kyc_reference;
      document.getElementById("maskedAadhaarVal").textContent = data.kyc.aadhaar_masked;
      const wallet = data.accounts && data.accounts.find((a) => a.account_type === "TOKEN_WALLET");
      const banks = (data.accounts || []).filter((a) => a.account_type !== "TOKEN_WALLET");
      document.getElementById("linkedCountVal").textContent = wallet
        ? `${Number(wallet.balance).toFixed(2)} ${wallet.currency || "NR"} + ${banks.length} bank(s)`
        : "1,000.00 NR + 2 banks";
    } else {
      statusEl.innerHTML = `<span class="badge badge-warn">PENDING</span>`;
    }

    const stepPill = document.getElementById("stepEnrollPill");
    if (data.biometric && stepPill) {
      stepPill.classList.add("done");
    }
  }

  renderProfile(me);

  toggleBtn.addEventListener("click", () => {
    const isHidden = aadhaarInput.type === "password";
    aadhaarInput.type = isHidden ? "text" : "password";
    toggleBtn.textContent = isHidden ? "Hide" : "Show";
  });

  function updateChecksumHint() {
    const digits = aadhaarInput.value.replace(/\D/g, "");
    if (!digits) {
      verhoeffHint.textContent = "Enter 12 digits (Verhoeff checksum is verified before encryption).";
      verhoeffHint.style.color = "";
      return;
    }
    const check = FacePay.validateAadhaar(digits);
    if (digits.length < 12) {
      verhoeffHint.textContent = `${digits.length}/12 digits entered.`;
      verhoeffHint.style.color = "";
    } else if (check.ok) {
      verhoeffHint.textContent = "Valid 12-digit Aadhaar (Verhoeff checksum passed).";
      verhoeffHint.style.color = "var(--emerald)";
    } else {
      verhoeffHint.textContent = check.reason;
      verhoeffHint.style.color = "var(--danger)";
    }
  }

  aadhaarInput.addEventListener("input", () => {
    const digits = aadhaarInput.value.replace(/\D/g, "").slice(0, 12);
    aadhaarInput.value = FacePay.formatAadhaarDisplay(digits);
    updateChecksumHint();
  });

  genDemoBtn.addEventListener("click", () => {
    const demo = FacePay.generateDemoAadhaar();
    aadhaarInput.type = "text";
    toggleBtn.textContent = "Hide";
    aadhaarInput.value = FacePay.formatAadhaarDisplay(demo);
    consentCheckbox.checked = true;
    updateChecksumHint();
    FacePay.hideAlert(alertEl);
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    FacePay.hideAlert(alertEl);

    const check = FacePay.validateAadhaar(aadhaarInput.value);
    if (!check.ok) {
      FacePay.showAlert(alertEl, check.reason);
      return;
    }
    if (!consentCheckbox.checked) {
      FacePay.showAlert(alertEl, "Please accept the consent checkbox to store encrypted KYC.");
      return;
    }

    submitBtn.disabled = true;
    submitBtn.textContent = "Encrypting & Storing...";

    try {
      const res = await FacePay.api("/api/kyc/submit", {
        method: "POST",
        body: JSON.stringify({
          aadhaar: check.digits,
          consent: true,
        }),
      });
      const wallet = res.accounts && res.accounts.find((a) => a.account_type === "TOKEN_WALLET");
      const balLabel = wallet ? `${Number(wallet.balance).toFixed(2)} ${wallet.currency || "NR"}` : "1000.00 NR";
      FacePay.showAlert(
        alertEl,
        `Aadhaar verified and encrypted (${res.kyc.aadhaar_masked}). NR Coin Wallet (${balLabel}) & masked banks activated! Redirecting to Face Enrollment...`,
        "success"
      );
      const refreshed = await FacePay.api("/api/me");
      renderProfile(refreshed);
      setTimeout(() => {
        window.location.href = res.next_step || "/enroll.html";
      }, 900);
    } catch (err) {
      FacePay.showAlert(alertEl, err.message || "Aadhaar KYC submission failed.");
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = "Verify & Store in Secure Vault \u2192";
    }
  });
});
