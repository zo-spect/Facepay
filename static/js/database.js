document.addEventListener("DOMContentLoaded", async () => {
  const hostLoginSection = document.getElementById("hostLoginSection");
  const hostConsoleSection = document.getElementById("hostConsoleSection");
  const hostLoginForm = document.getElementById("hostLoginForm");
  const hostLoginAlert = document.getElementById("hostLoginAlert");
  const hostIdInput = document.getElementById("hostIdInput");
  const hostPwInput = document.getElementById("hostPwInput");
  const toggleHostPwBtn = document.getElementById("toggleHostPwBtn");
  const hostLogoutBtn = document.getElementById("hostLogoutBtn");

  const alertEl = document.getElementById("dbAlert");
  const refreshBtn = document.getElementById("refreshDbBtn");
  const exportBtn = document.getElementById("exportDbBtn");
  const custSearch = document.getElementById("custSearch");
  const merchSearch = document.getElementById("merchSearch");
  const severityFilter = document.getElementById("admAlertSeverityFilter");
  const dbRemovedBanner = document.getElementById("dbRemovedBanner");
  const dbTablesContainer = document.getElementById("dbTablesContainer");
  const reinitDbBtn = document.getElementById("reinitDbBtn");
  const removeDbForm = document.getElementById("removeDbForm");
  const adminTokenAdjustForm = document.getElementById("adminTokenAdjustForm");
  if (adminTokenAdjustForm) {
    adminTokenAdjustForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      FacePay.hideAlert(alertEl);
      try {
        const res = await FacePay.api("/api/admin/wallet-adjust", {
          method: "POST",
          body: JSON.stringify({
            user_id: document.getElementById("admTokUserId").value.trim(),
            delta: Number(document.getElementById("admTokDelta").value),
            reason: document.getElementById("admTokReason").value.trim(),
          }),
        });
        FacePay.showAlert(
          alertEl,
          `Adjusted wallet by ${res.adjustment.delta >= 0 ? "+" : ""}${res.adjustment.delta} NR. New balance: ${res.adjustment.new_balance} NR.`,
          "success"
        );
        adminTokenAdjustForm.reset();
        await loadDatabase();
      } catch (err) {
        FacePay.showAlert(alertEl, err.message);
      }
    });
  }

  let latestSnapshot = null;

  toggleHostPwBtn.addEventListener("click", () => {
    const hidden = hostPwInput.type === "password";
    hostPwInput.type = hidden ? "text" : "password";
    toggleHostPwBtn.textContent = hidden ? "Hide" : "Show";
  });

  hostLogoutBtn.addEventListener("click", async () => {
    await FacePay.api("/api/auth/logout", { method: "POST", body: "{}" }).catch(() => {});
    hostConsoleSection.classList.add("hidden");
    hostLoginSection.classList.remove("hidden");
    hostLogoutBtn.classList.add("hidden");
    hostPwInput.value = "";
  });

  function renderSecurityAlerts(list) {
    const filter = severityFilter ? severityFilter.value : "ALL";
    const filtered = (list || []).filter((a) => filter === "ALL" || a.severity === filter);
    const alertCountEl = document.getElementById("alertCount");
    if (alertCountEl) alertCountEl.textContent = String(filtered.length);

    const body = document.getElementById("admAlertBody");
    if (!body) return;
    body.replaceChildren();
    if (!filtered.length) {
      body.appendChild(
        FacePay.el(
          "tr",
          null,
          FacePay.el("td", { colspan: "7", style: "color:var(--muted);", text: "No matching security alerts." })
        )
      );
      return;
    }

    filtered.forEach((a) => {
      const badgeCls =
        a.severity === "HIGH" ? "badge-err" : a.severity === "MEDIUM" ? "badge-warn" : "badge-info";
      const actionCell = FacePay.el("td");
      if (a.acknowledged) {
        actionCell.appendChild(FacePay.el("span", { class: "badge badge-ok", text: "ACKNOWLEDGED" }));
      } else {
        const ackBtn = FacePay.el("button", {
          type: "button",
          class: "btn btn-outline",
          style: "padding:5px 10px; font-size:0.78rem;",
          text: "Acknowledge",
        });
        ackBtn.addEventListener("click", async () => {
          try {
            await FacePay.api("/api/admin/alerts/acknowledge", {
              method: "POST",
              body: JSON.stringify({ alert_id: a.alert_id }),
            });
            await loadDatabase();
          } catch (err) {
            FacePay.showAlert(alertEl, err.message);
          }
        });
        actionCell.appendChild(ackBtn);
      }

      body.appendChild(
        FacePay.el(
          "tr",
          null,
          FacePay.el("td", { class: "mono", text: a.alert_id }),
          FacePay.el("td", null, FacePay.el("span", { class: `badge ${badgeCls}`, text: a.severity })),
          FacePay.el("td", { class: "mono", text: a.category }),
          FacePay.el("td", { class: "mono", text: a.user_id || "-" }),
          FacePay.el("td", { text: a.message }),
          FacePay.el("td", { class: "mono", text: a.created_at.slice(0, 19).replace("T", " ") }),
          actionCell
        )
      );
    });
  }

  function renderCustomers(list) {
    const q = custSearch.value.trim().toLowerCase();
    const filtered = list.filter(
      (c) =>
        !q ||
        c.name.toLowerCase().includes(q) ||
        c.user_id.toLowerCase().includes(q) ||
        c.mobile_masked.toLowerCase().includes(q)
    );
    document.getElementById("custCount").textContent = String(filtered.length);
    const body = document.getElementById("custTableBody");
    body.replaceChildren();
    if (!filtered.length) {
      body.appendChild(
        FacePay.el(
          "tr",
          null,
          FacePay.el("td", { colspan: "9", style: "color:var(--muted);", text: "No matching customer records." })
        )
      );
      return;
    }

    filtered.forEach((c) => {
      const bioBadge = c.has_biometric
        ? FacePay.el("span", { class: "badge badge-ok", text: `Face v${c.face_version}${c.has_palm ? " \u2022 Palm" : ""}` })
        : FacePay.el("span", { class: "badge badge-warn", text: c.has_palm ? "Palm Only" : "Unenrolled" });

      const bioCell = FacePay.el(
        "td",
        null,
        FacePay.el(
          "div",
          { style: "display:flex; align-items:center; gap:8px;" },
          FacePay.el("img", {
            src: FacePay.makeInitialsAvatar(c.name, c.user_id, 36),
            alt: `${c.name} avatar`,
            style: "width:32px; height:32px; border-radius:8px;",
          }),
          bioBadge
        )
      );

      const isActive = c.status === "ACTIVE";
      const statusBadge = FacePay.el("span", {
        class: `badge ${isActive ? "badge-ok" : "badge-err"}`,
        text: c.status,
      });

      const actionBtn = FacePay.el("button", {
        type: "button",
        class: `btn ${isActive ? "btn-danger" : "btn-emerald"}`,
        style: "padding:5px 10px; font-size:0.76rem;",
        text: isActive ? "Suspend" : "Activate",
      });
      actionBtn.addEventListener("click", async () => {
        try {
          await FacePay.api("/api/admin/user-status", {
            method: "POST",
            body: JSON.stringify({ user_id: c.user_id, status: isActive ? "SUSPENDED" : "ACTIVE" }),
          });
          FacePay.showAlert(
            alertEl,
            `Updated ${c.name} (${c.user_id}) status to ${isActive ? "SUSPENDED" : "ACTIVE"}.`,
            "info"
          );
          await loadDatabase();
        } catch (err) {
          FacePay.showAlert(alertEl, err.message);
        }
      });

      body.appendChild(
        FacePay.el(
          "tr",
          null,
          bioCell,
          FacePay.el("td", { class: "mono", text: c.user_id }),
          FacePay.el("td", { text: c.name }),
          FacePay.el("td", { class: "mono", text: c.mobile_masked }),
          FacePay.el("td", null, statusBadge),
          FacePay.el("td", {
            class: "mono",
            text: c.aadhaar_masked ? `${c.aadhaar_masked} (${c.kyc_status})` : c.kyc_status,
          }),
          FacePay.el("td", {
            class: "mono",
            style: "color:var(--emerald); font-weight:700;",
            text: `${Number(c.wallet_balance || 0).toFixed(2)} ${c.currency || "NR"}`,
          }),
          FacePay.el("td", { class: "mono", text: (c.created_at || "").slice(0, 19).replace("T", " ") }),
          FacePay.el("td", null, actionBtn)
        )
      );
    });
  }

  function renderMerchants(list) {
    const q = merchSearch.value.trim().toLowerCase();
    const filtered = list.filter(
      (m) =>
        !q ||
        m.merchant_name.toLowerCase().includes(q) ||
        m.merchant_id.toLowerCase().includes(q) ||
        (m.email || "").toLowerCase().includes(q)
    );
    document.getElementById("merchCount").textContent = String(filtered.length);
    const body = document.getElementById("merchTableBody");
    body.replaceChildren();
    if (!filtered.length) {
      body.appendChild(
        FacePay.el(
          "tr",
          null,
          FacePay.el("td", { colspan: "10", style: "color:var(--muted);", text: "No matching merchant records." })
        )
      );
      return;
    }
    filtered.forEach((m) => {
      const mActive = m.status === "ACTIVE";
      const mControlTd = FacePay.el("td");
      if (m.status !== "SYSTEM") {
        const btn = FacePay.el("button", {
          type: "button",
          class: `btn ${mActive ? "btn-danger" : "btn-emerald"}`,
          style: "padding:4px 9px; font-size:0.74rem; min-height:30px;",
          text: mActive ? "Suspend" : "Activate",
        });
        btn.addEventListener("click", async () => {
          try {
            await FacePay.api("/api/admin/merchant-status", {
              method: "POST",
              body: JSON.stringify({ merchant_id: m.merchant_id, status: mActive ? "SUSPENDED" : "ACTIVE" }),
            });
            await loadDatabase();
          } catch (err) {
            FacePay.showAlert(alertEl, err.message);
          }
        });
        mControlTd.appendChild(btn);
      } else {
        mControlTd.textContent = "-";
      }
      body.appendChild(
        FacePay.el(
          "tr",
          null,
          FacePay.el("td", { class: "mono", text: m.merchant_id }),
          FacePay.el("td", { text: m.merchant_name }),
          FacePay.el("td", { text: m.category }),
          FacePay.el("td", { class: "mono", text: m.email || "-" }),
          FacePay.el("td", { class: "mono", text: m.mobile_masked || "-" }),
          FacePay.el("td", { class: "mono", text: m.gstin_masked || "-" }),
          FacePay.el("td", { class: "mono", style: "font-size:0.75rem;", text: m.password_hash_preview }),
          FacePay.el("td", {
            class: "mono",
            style: "color:var(--emerald); font-weight:700;",
            text: `${Number(m.wallet_balance || 0).toFixed(2)} NR`,
          }),
          FacePay.el(
            "td",
            null,
            FacePay.el("span", {
              class: `badge ${mActive ? "badge-ok" : "badge-info"}`,
              text: m.status,
            })
          ),
          mControlTd
        )
      );
    });
  }

  function renderTables(snapshot) {
    latestSnapshot = snapshot;
    document.getElementById("dbPathVal").textContent = snapshot.database_path;

    const countsRow = document.getElementById("dbCountsRow");
    countsRow.replaceChildren();

    if (!snapshot.exists) {
      dbRemovedBanner.classList.remove("hidden");
      dbTablesContainer.classList.add("hidden");
      return;
    }
    dbRemovedBanner.classList.add("hidden");
    dbTablesContainer.classList.remove("hidden");

    const kpis = snapshot.kpis || {};
    const custEl = document.getElementById("admKpiCustomers");
    const volEl = document.getElementById("admKpiVolume");
    const alEl = document.getElementById("admKpiAlerts");
    const lockEl = document.getElementById("admKpiLocked");
    if (custEl) custEl.textContent = String((snapshot.counts && snapshot.counts.users) || 0);
    if (volEl) volEl.textContent = `${Number(kpis.total_nr_volume || 0).toFixed(2)} NR`;
    if (alEl) alEl.textContent = String(kpis.active_alerts || 0);
    if (lockEl) lockEl.textContent = String(kpis.locked_users || 0);

    Object.entries(snapshot.counts || {}).forEach(([k, v]) => {
      countsRow.appendChild(
        FacePay.el("span", { class: "chip mono", style: "cursor:default;", text: `${k}: ${v}` })
      );
    });

    renderSecurityAlerts(snapshot.security_alerts || []);
    renderCustomers(snapshot.customers || []);
    renderMerchants(snapshot.merchants || []);

    const txns = snapshot.transactions || [];
    document.getElementById("txnCount").textContent = String(txns.length);
    const txnBody = document.getElementById("dbTxnBody");
    txnBody.replaceChildren();
    if (!txns.length) {
      txnBody.appendChild(
        FacePay.el("tr", null, FacePay.el("td", { colspan: "5", style: "color:var(--muted);", text: "No transactions yet." }))
      );
    } else {
      txns.forEach((t) => {
        txnBody.appendChild(
          FacePay.el(
            "tr",
            null,
            FacePay.el("td", { class: "mono", text: t.transaction_id }),
            FacePay.el("td", { text: t.customer_name || t.user_id }),
            FacePay.el("td", { text: t.merchant_name || t.merchant_id }),
            FacePay.el("td", { class: "mono", text: `${Number(t.amount).toFixed(2)} ${t.currency || "NR"}` }),
            FacePay.el(
              "td",
              null,
              FacePay.el("span", {
                class: `badge ${t.status === "SUCCESS" ? "badge-ok" : "badge-err"}`,
                text: t.status,
              })
            )
          )
        );
      });
    }

    const logs = snapshot.audit_logs || [];
    document.getElementById("logCount").textContent = String(logs.length);
    const logBody = document.getElementById("dbLogBody");
    logBody.replaceChildren();
    if (!logs.length) {
      logBody.appendChild(
        FacePay.el("tr", null, FacePay.el("td", { colspan: "4", style: "color:var(--muted);", text: "No audit logs yet." }))
      );
    } else {
      logs.forEach((l) => {
        const cls = l.result === "SUCCESS" ? "badge-ok" : l.result === "CANCELLED" ? "badge-warn" : "badge-err";
        logBody.appendChild(
          FacePay.el(
            "tr",
            null,
            FacePay.el("td", { class: "mono", text: l.user_id || "-" }),
            FacePay.el("td", { class: "mono", text: l.authentication_type }),
            FacePay.el("td", null, FacePay.el("span", { class: `badge ${cls}`, text: l.result })),
            FacePay.el("td", { class: "mono", text: (l.timestamp || "").slice(0, 19).replace("T", " ") })
          )
        );
      });
    }
  }

  async function loadDatabase() {
    FacePay.hideAlert(alertEl);
    try {
      const snapshot = await FacePay.api("/api/database/overview");
      renderTables(snapshot);
    } catch (err) {
      if (err.status === 401) {
        hostConsoleSection.classList.add("hidden");
        hostLoginSection.classList.remove("hidden");
        hostLogoutBtn.classList.add("hidden");
        return;
      }
      FacePay.showAlert(alertEl, err.message || "Failed to load database.");
    }
  }

  try {
    const hostInfo = await FacePay.api("/api/host/me");
    document.getElementById("hostBadge").textContent = `HOST: ${hostInfo.host_id}`;
    hostLoginSection.classList.add("hidden");
    hostConsoleSection.classList.remove("hidden");
    hostLogoutBtn.classList.remove("hidden");
    await loadDatabase();
  } catch (_) {
    hostLoginSection.classList.remove("hidden");
    hostConsoleSection.classList.add("hidden");
  }

  hostLoginForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    FacePay.hideAlert(hostLoginAlert);
    const btn = document.getElementById("hostLoginBtn");
    btn.disabled = true;
    btn.textContent = "Verifying Host...";
    try {
      const res = await FacePay.api("/api/host/login", {
        method: "POST",
        body: JSON.stringify({
          host_id: hostIdInput.value.trim(),
          password: hostPwInput.value,
        }),
      });
      document.getElementById("hostBadge").textContent = `HOST: ${res.host_id}`;
      hostLoginSection.classList.add("hidden");
      hostConsoleSection.classList.remove("hidden");
      hostLogoutBtn.classList.remove("hidden");
      await loadDatabase();
    } catch (err) {
      FacePay.showAlert(hostLoginAlert, err.message || "Host authentication failed.");
    } finally {
      btn.disabled = false;
      btn.textContent = "Unlock Host Database Console \u2192";
    }
  });

  refreshBtn.addEventListener("click", loadDatabase);
  custSearch.addEventListener("input", () => latestSnapshot && renderCustomers(latestSnapshot.customers || []));
  merchSearch.addEventListener("input", () => latestSnapshot && renderMerchants(latestSnapshot.merchants || []));
  if (severityFilter) {
    severityFilter.addEventListener("change", () => latestSnapshot && renderSecurityAlerts(latestSnapshot.security_alerts || []));
  }

  exportBtn.addEventListener("click", () => {
    if (!latestSnapshot) return;
    const blob = new Blob([JSON.stringify(latestSnapshot, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `facepay-db-${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    URL.revokeObjectURL(url);
  });

  reinitDbBtn.addEventListener("click", async () => {
    FacePay.hideAlert(alertEl);
    try {
      await FacePay.api("/api/database/init", { method: "POST", body: "{}" });
      FacePay.showAlert(alertEl, "Fresh SQLite database initialized.", "success");
      await loadDatabase();
    } catch (err) {
      FacePay.showAlert(alertEl, err.message || "Failed to initialize database.");
    }
  });

  removeDbForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    FacePay.hideAlert(alertEl);
    try {
      await FacePay.api("/api/database/remove", {
        method: "POST",
        body: JSON.stringify({
          confirm_text: document.getElementById("removeConfirmText").value.trim(),
          confirm_password: document.getElementById("removeHostPw").value,
        }),
      });
      document.getElementById("removeConfirmText").value = "";
      document.getElementById("removeHostPw").value = "";
      FacePay.showAlert(alertEl, "Database file removed from disk.", "info");
      await loadDatabase();
    } catch (err) {
      FacePay.showAlert(alertEl, err.message || "Could not remove database.");
    }
  });
});
