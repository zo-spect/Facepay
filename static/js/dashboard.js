document.addEventListener("DOMContentLoaded", async () => {
  FacePay.bindLogoutButton();
  const data = await FacePay.requireSession();
  const walletAlert = document.getElementById("walletAlert");
  const topupBox = document.getElementById("topupBox");
  const topup500Btn = document.getElementById("topup500Btn");
  const topup1000Btn = document.getElementById("topup1000Btn");
  const txnSearchInput = document.getElementById("txnSearchInput");
  const txnStatusFilter = document.getElementById("txnStatusFilter");
  const txnTypeFilter = document.getElementById("txnTypeFilter");
  const txnReceiptModal = document.getElementById("txnReceiptModal");
  const txnReceiptBody = document.getElementById("txnReceiptBody");
  const closeReceiptModalBtn = document.getElementById("closeReceiptModalBtn");

  let allTransactions = [];

  function renderIdentityAndWallet(payload) {
    const user = payload.user;
    const kyc = payload.kyc;
    const bio = payload.biometric;

    document.getElementById("dashName").textContent = user.name;
    const fpidEl = document.getElementById("dashFacePayId");
    if (fpidEl) fpidEl.textContent = user.user_id;
    document.getElementById("dashMobile").textContent = user.mobile_masked;
    document.getElementById("dashDob").textContent = user.dob;

    const kycNode = document.getElementById("dashKycStatus");
    kycNode.replaceChildren(
      FacePay.el("span", {
        class: `badge ${user.kyc_status === "VERIFIED" ? "badge-ok" : "badge-warn"}`,
        text: user.kyc_status,
      })
    );
    document.getElementById("dashAadhaar").textContent = kyc ? kyc.aadhaar_masked : "Not Submitted";
    document.getElementById("dashKycRef").textContent = user.kyc_reference || "-";
    document.getElementById("dashBio").textContent = bio
      ? `ACTIVE v${bio.version} (liveness ${bio.liveness_score})`
      : "Not Enrolled";
    const palmEl = document.getElementById("dashPalmStatus");
    if (palmEl) {
      palmEl.textContent = user.has_palm
        ? `ACTIVE (${user.palm_handedness || user.palm_mode || "CAMERA"})`
        : "Not Enrolled";
    }
    const gestEl = document.getElementById("dashGestureStatus");
    if (gestEl) {
      gestEl.textContent = user.registered_gesture
        ? `ARMED (${user.registered_gesture.replace(/_/g, " ")})`
        : "Not Set";
    }

    document.getElementById("dashSpent").textContent = `${payload.limits.spent_today.toLocaleString()} NR`;
    document.getElementById("dashRemaining").textContent = `${payload.limits.remaining_today.toLocaleString()} NR`;

    const kpiRem = document.getElementById("kpiDailyRem");
    if (kpiRem) kpiRem.textContent = `${payload.limits.remaining_today.toLocaleString()} NR`;

    const acctEl = document.getElementById("dashAccounts");
    acctEl.replaceChildren();
    if (!payload.accounts.length) {
      acctEl.appendChild(
        FacePay.el("div", {
          class: "card-subtle",
          style: "color:var(--muted);",
          text: "Complete Aadhaar KYC to activate your 1,000 NR Token Wallet.",
        })
      );
      topupBox.classList.add("hidden");
      return;
    }

    const tokenWallet =
      payload.accounts.find((a) => a.account_type === "TOKEN_WALLET") || payload.accounts[0];
    const kpiBal = document.getElementById("kpiWalletBal");
    if (kpiBal && tokenWallet) {
      kpiBal.textContent = `${Number(tokenWallet.balance).toFixed(2)} ${tokenWallet.currency || "NR"}`;
    }

    payload.accounts.forEach((a) => {
      const isWallet = a.account_type === "TOKEN_WALLET";
      acctEl.appendChild(
        FacePay.el(
          "div",
          { class: "account-card" },
          FacePay.el(
            "div",
            null,
            FacePay.el("div", { style: "font-weight:700;", text: a.bank_name }),
            FacePay.el("div", {
              class: "mono",
              style: "font-size:0.8rem; color:var(--muted);",
              text: `${a.masked_account} \u2022 ${a.upi_handle}`,
            })
          ),
          FacePay.el(
            "div",
            { style: "text-align:right;" },
            FacePay.el("div", {
              class: "mono",
              style: "font-weight:700; color:var(--emerald);",
              text: `${Number(a.balance).toFixed(2)} ${a.currency || "NR"}`,
            }),
            FacePay.el("span", { class: "badge badge-ok", text: isWallet ? "NR COIN WALLET" : "BANK" })
          )
        )
      );
    });
    topupBox.classList.remove("hidden");
  }

  function openReceiptModal(t) {
    if (!txnReceiptModal || !txnReceiptBody) return;
    txnReceiptBody.replaceChildren();
    const isIncoming = t.receiver_user_id === data.user.user_id;
    const rows = [
      ["Transaction ID", t.transaction_id],
      ["Status", t.status],
      ["Direction", isIncoming ? "Incoming P2P Credit" : "Outgoing Payment"],
      ["Counterparty", t.merchant_name],
      ["Amount", `${Number(t.amount).toFixed(2)} ${t.currency || "NR"}`],
      ["Account Used", `${t.bank_name} (${t.masked_account})`],
      ["Confirmation", t.confirmation_method],
      ["Provider Ref", t.provider_transaction_id || "-"],
      ["Timestamp (UTC)", t.created_at.slice(0, 19).replace("T", " ")],
    ];
    if (t.failure_reason) rows.push(["Failure Reason", t.failure_reason]);
    rows.forEach(([label, val]) => {
      txnReceiptBody.appendChild(
        FacePay.el(
          "div",
          { class: "kv-item" },
          FacePay.el("span", { class: "kv-label", text: label }),
          FacePay.el("span", { class: "kv-val mono", text: String(val) })
        )
      );
    });
    txnReceiptModal.classList.remove("hidden");
  }

  if (closeReceiptModalBtn && txnReceiptModal) {
    closeReceiptModalBtn.addEventListener("click", () => txnReceiptModal.classList.add("hidden"));
    txnReceiptModal.addEventListener("click", (e) => {
      if (e.target === txnReceiptModal) txnReceiptModal.classList.add("hidden");
    });
  }

  function renderTransactionsTable() {
    const txnBody = document.getElementById("txnTableBody");
    txnBody.replaceChildren();

    const q = (txnSearchInput ? txnSearchInput.value : "").trim().toLowerCase();
    const statusFilter = txnStatusFilter ? txnStatusFilter.value : "ALL";
    const typeFilter = txnTypeFilter ? txnTypeFilter.value : "ALL";

    const filtered = allTransactions.filter((t) => {
      const isIncoming = t.receiver_user_id === data.user.user_id;
      if (statusFilter !== "ALL" && t.status !== statusFilter) return false;
      if (typeFilter === "SENT" && isIncoming) return false;
      if (typeFilter === "RECEIVED" && !isIncoming) return false;
      if (q) {
        const hay = `${t.transaction_id} ${t.merchant_name} ${t.masked_account}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    if (!filtered.length) {
      const td = FacePay.el("td", {
        colspan: "7",
        style: "color:var(--muted);",
        text: "No matching FacePay transactions.",
      });
      txnBody.appendChild(FacePay.el("tr", null, td));
      return;
    }

    filtered.forEach((t) => {
      const isIncoming = t.receiver_user_id === data.user.user_id;
      const tr = FacePay.el(
        "tr",
        { style: "cursor:pointer;", title: "Click to inspect receipt" },
        FacePay.el("td", { class: "mono", text: t.transaction_id }),
        FacePay.el("td", { text: t.merchant_name }),
        FacePay.el("td", { text: `${t.bank_name} (${t.masked_account})` }),
        FacePay.el("td", {
          class: "mono",
          style: isIncoming ? "color:var(--emerald); font-weight:700;" : "font-weight:700;",
          text: `${isIncoming ? "+" : "-"}${Number(t.amount).toFixed(2)} ${t.currency || "NR"}`,
        }),
        FacePay.el("td", { class: "mono", text: t.confirmation_method }),
        FacePay.el(
          "td",
          null,
          FacePay.el("span", {
            class: `badge ${t.status === "SUCCESS" ? "badge-ok" : "badge-err"}`,
            text: t.status,
          })
        ),
        FacePay.el("td", { class: "mono", text: t.created_at.slice(0, 19).replace("T", " ") })
      );
      tr.addEventListener("click", () => openReceiptModal(t));
      txnBody.appendChild(tr);
    });
  }

  async function addTokens(amount) {
    FacePay.hideAlert(walletAlert);
    try {
      const res = await FacePay.api("/api/wallet/topup", {
        method: "POST",
        body: JSON.stringify({ amount }),
      });
      const updated = await FacePay.api("/api/me");
      renderIdentityAndWallet(updated);
      FacePay.showAlert(
        walletAlert,
        `Added ${amount.toLocaleString()} NR! New wallet balance: ${Number(res.wallet.balance).toFixed(2)} NR.`,
        "success"
      );
    } catch (err) {
      FacePay.showAlert(walletAlert, err.message || "Could not top up NR tokens.");
    }
  }

  topup500Btn.addEventListener("click", () => addTokens(500));
  topup1000Btn.addEventListener("click", () => addTokens(1000));
  if (txnSearchInput) txnSearchInput.addEventListener("input", renderTransactionsTable);
  if (txnStatusFilter) txnStatusFilter.addEventListener("change", renderTransactionsTable);
  if (txnTypeFilter) txnTypeFilter.addEventListener("change", renderTransactionsTable);

  renderIdentityAndWallet(data);

  const [txns, logs, alertsRes] = await Promise.all([
    FacePay.api("/api/transactions"),
    FacePay.api("/api/audit-logs"),
    FacePay.api("/api/security-alerts").catch(() => ({ alerts: [] })),
  ]);

  allTransactions = txns.transactions || [];
  const kpiTxn = document.getElementById("kpiTxnCount");
  if (kpiTxn) kpiTxn.textContent = String(allTransactions.length);
  const kpiAlert = document.getElementById("kpiAlertCount");
  if (kpiAlert) kpiAlert.textContent = String((alertsRes.alerts || []).length);

  renderTransactionsTable();

  const auditBody = document.getElementById("auditTableBody");
  auditBody.replaceChildren();
  if (!logs.logs.length) {
    auditBody.appendChild(
      FacePay.el(
        "tr",
        null,
        FacePay.el("td", { colspan: "6", style: "color:var(--muted);", text: "No audit events recorded yet." })
      )
    );
  } else {
    logs.logs.forEach((l) => {
      const cls = l.result === "SUCCESS" ? "badge-ok" : l.result === "CANCELLED" ? "badge-warn" : "badge-err";
      auditBody.appendChild(
        FacePay.el(
          "tr",
          null,
          FacePay.el("td", { class: "mono", text: l.log_id }),
          FacePay.el("td", { class: "mono", text: l.authentication_type }),
          FacePay.el("td", null, FacePay.el("span", { class: `badge ${cls}`, text: l.result })),
          FacePay.el("td", { text: l.detail || "-" }),
          FacePay.el("td", { class: "mono", text: l.terminal_id }),
          FacePay.el("td", { class: "mono", text: l.timestamp.slice(0, 19).replace("T", " ") })
        )
      );
    });
  }

  // Zo VoicePay bilingual (English + Telugu) command handler
  const voiceForm = document.getElementById("voiceCommandForm");
  const voiceInput = document.getElementById("voiceCommandInput");
  const voiceMicBtn = document.getElementById("voiceMicBtn");
  const voiceLangSelect = document.getElementById("voiceLangSelect");
  const voiceReplyBox = document.getElementById("voiceReplyBox");

  async function runVoiceCommand(text) {
    if (!text || !voiceReplyBox) return;
    voiceReplyBox.classList.remove("hidden");
    voiceReplyBox.replaceChildren(FacePay.el("div", { style: "color:var(--muted);", text: "Processing VoicePay command..." }));
    try {
      const res = await FacePay.api("/api/voice/intent", {
        method: "POST",
        body: JSON.stringify({ text }),
      });
      voiceReplyBox.replaceChildren();
      voiceReplyBox.appendChild(
        FacePay.el("div", { style: "font-weight:700; color:var(--emerald); margin-bottom:6px;", text: res.message })
      );
      if (res.draft && res.draft.terminal_url) {
        voiceReplyBox.appendChild(
          FacePay.el(
            "a",
            {
              href: res.draft.terminal_url,
              class: "btn btn-emerald",
              style: "min-height:36px; padding:6px 14px; font-size:0.82rem;",
              text: `Open Terminal to Confirm ${Number(res.draft.amount).toFixed(2)} NR \u2192`,
            }
          )
        );
      } else if (Array.isArray(res.merchants) && res.merchants.length) {
        const list = FacePay.el("div", { class: "chip-row" });
        res.merchants.slice(0, 6).forEach((m) => {
          list.appendChild(FacePay.el("span", { class: "chip", text: `${m.merchant_name} (${m.merchant_id})` }));
        });
        voiceReplyBox.appendChild(list);
      }
      if ("speechSynthesis" in window && res.message) {
        const utter = new SpeechSynthesisUtterance(res.message);
        utter.lang = res.language === "te" ? "te-IN" : "en-IN";
        window.speechSynthesis.cancel();
        window.speechSynthesis.speak(utter);
      }
    } catch (err) {
      voiceReplyBox.replaceChildren(FacePay.el("div", { style: "color:var(--danger);", text: err.message }));
    }
  }

  if (voiceForm && voiceInput) {
    voiceForm.addEventListener("submit", (e) => {
      e.preventDefault();
      runVoiceCommand(voiceInput.value.trim());
    });
  }
  document.querySelectorAll(".voice-quick-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      if (voiceInput) voiceInput.value = chip.dataset.cmd;
      runVoiceCommand(chip.dataset.cmd);
    });
  });
  if (voiceMicBtn) {
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) {
      voiceMicBtn.disabled = true;
      voiceMicBtn.title = "Speech recognition unavailable in this browser; type your command instead.";
    } else {
      voiceMicBtn.addEventListener("click", () => {
        const rec = new SpeechRec();
        rec.lang = voiceLangSelect ? voiceLangSelect.value : "en-IN";
        rec.interimResults = false;
        voiceMicBtn.textContent = "Listening...";
        rec.onresult = (ev) => {
          const spoken = ev.results[0][0].transcript;
          if (voiceInput) voiceInput.value = spoken;
          runVoiceCommand(spoken);
        };
        rec.onend = () => {
          voiceMicBtn.textContent = "Speak";
        };
        rec.onerror = () => {
          voiceMicBtn.textContent = "Speak";
        };
        rec.start();
      });
    }
  }
});
