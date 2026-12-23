document.addEventListener("DOMContentLoaded", async () => {
  FacePay.bindLogoutButton();
  const alertEl = document.getElementById("merchantAlert");
  const refreshBtn = document.getElementById("refreshMerchantBtn");
  const reqForm = document.getElementById("merchReqForm");
  const reqAmountInput = document.getElementById("mReqAmount");
  const reqNoteInput = document.getElementById("mReqNote");

  async function loadMerchantPortal() {
    let data;
    try {
      data = await FacePay.api("/api/merchant/me");
    } catch (err) {
      if (err.status === 401) {
        window.location.href = "/activate";
        return;
      }
      FacePay.showAlert(alertEl, err.message || "Unable to load merchant portal.");
      return;
    }

    const m = data.merchant;
    document.getElementById("mName").textContent = m.merchant_name;
    document.getElementById("mPosName").textContent = m.merchant_name;
    document.getElementById("mId").textContent = m.merchant_id;
    document.getElementById("mCategory").textContent = m.category;
    document.getElementById("mEmail").textContent = m.email || "-";
    document.getElementById("mMobile").textContent = m.mobile_masked || "-";
    document.getElementById("mGstin").textContent = m.gstin_masked || "-";
    document.getElementById("mProvRef").textContent = m.provider_reference;
    document.getElementById("mWalletBalance").textContent = `${Number(m.wallet_balance).toFixed(2)} ${m.currency || "NR"}`;

    // Render payment requests
    const reqBody = document.getElementById("mReqBody");
    if (reqBody) {
      reqBody.replaceChildren();
      const reqs = data.payment_requests || [];
      if (!reqs.length) {
        reqBody.appendChild(
          FacePay.el("tr", null, FacePay.el("td", { colspan: "6", style: "color:var(--muted);", text: "No payment requests created yet." }))
        );
      } else {
        reqs.forEach((r) => {
          const badgeCls = r.status === "PAID" ? "badge-ok" : r.status === "PENDING" ? "badge-warn" : "badge-err";
          const actionTd = FacePay.el("td");
          if (r.status === "PENDING") {
            const cancelBtn = FacePay.el("button", {
              type: "button",
              class: "btn btn-outline",
              style: "padding:4px 10px; font-size:0.76rem; min-height:32px;",
              text: "Cancel",
            });
            cancelBtn.addEventListener("click", async () => {
              try {
                await FacePay.api("/api/merchant/payment-requests/cancel", {
                  method: "POST",
                  body: JSON.stringify({ request_id: r.request_id }),
                });
                await loadMerchantPortal();
              } catch (err) {
                FacePay.showAlert(alertEl, err.message);
              }
            });
            actionTd.appendChild(cancelBtn);
          } else {
            actionTd.textContent = r.paid_txn_id || "-";
          }
          reqBody.appendChild(
            FacePay.el(
              "tr",
              null,
              FacePay.el("td", { class: "mono", text: r.request_id }),
              FacePay.el("td", { class: "mono", style: "color:var(--emerald); font-weight:700;", text: `${Number(r.amount).toFixed(2)} NR` }),
              FacePay.el("td", { text: r.note || "-" }),
              FacePay.el("td", null, FacePay.el("span", { class: `badge ${badgeCls}`, text: r.status })),
              FacePay.el("td", { class: "mono", text: r.created_at.slice(0, 19).replace("T", " ") }),
              actionTd
            )
          );
        });
      }
    }

    const txnBody = document.getElementById("mTxnBody");
    txnBody.replaceChildren();
    if (!data.transactions.length) {
      txnBody.appendChild(
        FacePay.el(
          "tr",
          null,
          FacePay.el("td", { colspan: "8", style: "color:var(--muted);", text: "No customer NR payments received yet." })
        )
      );
    } else {
      data.transactions.forEach((t) => {
        const refundTd = FacePay.el("td");
        if (t.status === "SUCCESS" && !t.refunded) {
          const rfdBtn = FacePay.el("button", {
            type: "button",
            class: "btn btn-danger",
            style: "padding:4px 10px; font-size:0.75rem; min-height:32px;",
            text: "Refund",
          });
          rfdBtn.addEventListener("click", async () => {
            try {
              const res = await FacePay.api("/api/merchant/refund", {
                method: "POST",
                body: JSON.stringify({ transaction_id: t.transaction_id, reason: "Merchant demo refund" }),
              });
              FacePay.showAlert(
                alertEl,
                `Refunded ${Number(res.refund.amount).toFixed(2)} NR (${res.refund.refund_transaction_id}).`,
                "success"
              );
              await loadMerchantPortal();
            } catch (err) {
              FacePay.showAlert(alertEl, err.message);
            }
          });
          refundTd.appendChild(rfdBtn);
        } else if (t.refunded) {
          refundTd.appendChild(FacePay.el("span", { class: "badge badge-warn", text: "REFUNDED" }));
        } else {
          refundTd.textContent = "-";
        }

        const stCls = t.status === "SUCCESS" ? "badge-ok" : t.status === "REFUNDED" ? "badge-warn" : "badge-err";
        txnBody.appendChild(
          FacePay.el(
            "tr",
            null,
            FacePay.el("td", { class: "mono", text: t.transaction_id }),
            FacePay.el("td", { text: `${t.customer_name} (${t.customer_mobile})` }),
            FacePay.el("td", { class: "mono", text: t.customer_wallet }),
            FacePay.el("td", {
              class: "mono",
              style: `font-weight:700; color:${t.status === "REFUNDED" ? "var(--amber)" : "var(--emerald)"};`,
              text: `${t.status === "REFUNDED" ? "-" : "+"}${Number(t.amount).toFixed(2)} ${t.currency || "NR"}`,
            }),
            FacePay.el("td", { class: "mono", text: t.confirmation_method }),
            FacePay.el("td", null, FacePay.el("span", { class: `badge ${stCls}`, text: t.status })),
            FacePay.el("td", { class: "mono", text: t.created_at.slice(0, 19).replace("T", " ") }),
            refundTd
          )
        );
      });
    }

    const auditBody = document.getElementById("mAuditBody");
    auditBody.replaceChildren();
    if (!data.logs.length) {
      auditBody.appendChild(
        FacePay.el(
          "tr",
          null,
          FacePay.el("td", { colspan: "5", style: "color:var(--muted);", text: "No merchant audit logs yet." })
        )
      );
    } else {
      data.logs.forEach((l) => {
        const cls = l.result === "SUCCESS" ? "badge-ok" : l.result === "CANCELLED" ? "badge-warn" : "badge-err";
        auditBody.appendChild(
          FacePay.el(
            "tr",
            null,
            FacePay.el("td", { class: "mono", text: l.log_id }),
            FacePay.el("td", { class: "mono", text: l.authentication_type }),
            FacePay.el("td", null, FacePay.el("span", { class: `badge ${cls}`, text: l.result })),
            FacePay.el("td", { text: l.detail || "-" }),
            FacePay.el("td", { class: "mono", text: l.timestamp.slice(0, 19).replace("T", " ") })
          )
        );
      });
    }
  }

  if (reqForm) {
    reqForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      FacePay.hideAlert(alertEl);
      try {
        const res = await FacePay.api("/api/merchant/payment-requests", {
          method: "POST",
          body: JSON.stringify({
            amount: Number(reqAmountInput.value),
            note: reqNoteInput.value.trim(),
          }),
        });
        reqNoteInput.value = "";
        FacePay.showAlert(
          alertEl,
          `Payment request ${res.payment_request.request_id} created for ${Number(res.payment_request.amount).toFixed(2)} NR.`,
          "success"
        );
        await loadMerchantPortal();
      } catch (err) {
        FacePay.showAlert(alertEl, err.message);
      }
    });
  }

  refreshBtn.addEventListener("click", loadMerchantPortal);
  await loadMerchantPortal();
});
