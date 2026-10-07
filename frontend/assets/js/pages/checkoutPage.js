/**
 * Checkout, as four steps.
 *
 *   1  Your cart     — what is being bought, and at least one of it
 *   2  Delivery      — name, email, phone, address; all four required
 *   3  Payment       — how it gets paid for
 *   4  Confirm       — everything together, then one irreversible button
 *
 * One long form asks for everything at once and validates it all at the end,
 * which is where a shopper discovers three mistakes simultaneously. Steps
 * check as you leave each one, so a problem is found next to the field that
 * caused it.
 *
 * Nothing here trusts the step order for correctness. `canPlaceOrder()` is
 * re-checked at the final button regardless of which steps were walked
 * through, and the backend validates the same four fields again — a gate
 * that only exists in the UI is not a gate.
 */

import { cart } from "../components/cart.js";
import { placeOrder, fetchPaymentInfo } from "../api/ordersApi.js?v=3";
import { ROUTES } from "../../../config.js";
import { toastError, toastSuccess } from "../components/toast.js";
import { PLACEHOLDER_IMG } from "../utils/placeholder.js";

const STEPS = [
  { id: "cart",     label: "Your cart" },
  { id: "delivery", label: "Delivery" },
  { id: "payment",  label: "Payment" },
  { id: "confirm",  label: "Confirm" },
];

/** The four things an order cannot be placed without. */
const FIELDS = {
  name:    { label: "Full name",
             test: (v) => v.trim().length >= 2,
             error: "Please enter your full name." },
  email:   { label: "Email",
             test: (v) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v.trim()),
             error: "Please enter a valid email — the confirmation goes here." },
  phone:   { label: "Phone number",
             test: (v) => v.replace(/\D/g, "").length >= 10,
             error: "Enter at least 10 digits — you will track the order with this." },
  address: { label: "Delivery address",
             test: (v) => v.trim().length >= 10,
             error: "Enter the full address, including city." },
};

export const PAY_LABEL = { cod: "Cash on Delivery", nayapay: "NayaPay", jazzcash: "JazzCash", easypaisa: "EasyPaisa" };

/** A NayaPay transaction ID: what the backend accepts, checked here first. */
const TXN_RE = /^[A-Za-z0-9_-]{6,40}$/;

const money = (n) => `Rs. ${Number(n).toLocaleString("en-PK")}`;

function esc(s) {
  const d = document.createElement("div");
  d.textContent = String(s ?? "");
  return d.innerHTML;
}

export function initCheckoutPage(rootId = "checkout-root") {
  const root = document.getElementById(rootId);
  if (!root) return;

  const items = cart.items;
  // Rule one: an order needs something in it. Checked before anything is
  // rendered, so there is no form to fill in and no button to press.
  if (!items.length) {
    root.innerHTML = `
      <div class="checkout-empty">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.3" aria-hidden="true">
          <path d="M6 2L3 6v14a2 2 0 002 2h14a2 2 0 002-2V6l-3-4z"/>
          <line x1="3" y1="6" x2="21" y2="6"/><path d="M16 10a4 4 0 01-8 0"/>
        </svg>
        <h2>Your cart is empty</h2>
        <p>You need at least one item before you can place an order.</p>
        <a href="./products.html" class="btn btn--primary">Browse Products</a>
      </div>`;
    return;
  }

  const total = items.reduce((sum, i) => sum + Number(i.price), 0);
  const values = { name: "", email: "", phone: "", address: "" };
  let payment = "cod";
  // Where to send a NayaPay payment. Loaded from the server so the number
  // lives in one place; until it arrives (or if it never does) NayaPay is
  // simply not offered, rather than offered with nowhere to pay.
  let payInfo = null;
  // JazzCash is offered only when the backend says the gateway is set up.
  let jazzcashOn = false;
  values.txn = "";
  fetchPaymentInfo()
    .then((info) => {
      payInfo = info?.nayapay || null;
      jazzcashOn = Boolean(info?.jazzcash);
      if (STEPS[step].id === "payment") render();
    })
    .catch(() => {});
  const txnValid = () => TXN_RE.test((values.txn || "").trim());
  let step = 0;
  let placing = false;

  const invalidFields = () =>
    Object.keys(FIELDS).filter((k) => !FIELDS[k].test(values[k]));

  /** Every condition for placing an order, in one place. */
  const canPlaceOrder = () =>
    cart.items.length > 0 && invalidFields().length === 0 &&
    (payment !== "nayapay" || txnValid());

  // ── Render ──────────────────────────────────────────

  function stepper() {
    return `
      <ol class="steps" aria-label="Checkout progress">
        ${STEPS.map((s, i) => `
          <li class="steps__item${i === step ? " is-current" : ""}${i < step ? " is-done" : ""}"
              ${i === step ? 'aria-current="step"' : ""}>
            <span class="steps__dot">${i < step
              ? `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3"><polyline points="20 6 9 17 4 12"/></svg>`
              : i + 1}</span>
            <span class="steps__label">${esc(s.label)}</span>
          </li>`).join("")}
      </ol>`;
  }

  function field(key, type = "text", extra = "") {
    const bad = values[key] && !FIELDS[key].test(values[key]);
    return `
      <div class="form-group${bad ? " invalid" : ""}" data-field="${key}">
        <label for="cf-${key}">${esc(FIELDS[key].label)}</label>
        ${type === "textarea"
          ? `<textarea id="cf-${key}" rows="3" ${extra}>${esc(values[key])}</textarea>`
          : `<input id="cf-${key}" type="${type}" value="${esc(values[key])}" ${extra} />`}
        <div class="form-error">${esc(FIELDS[key].error)}</div>
      </div>`;
  }

  function summaryAside() {
    return `
      <aside class="checkout-summary">
        <h2>Order Summary</h2>
        <div class="checkout-summary__items">
          ${items.map((i) => `
            <div class="checkout-summary__item">
              <img src="${esc(i.image_url)}" alt="${esc(i.name)}" loading="lazy"
                   onerror="this.onerror=null;this.src='${PLACEHOLDER_IMG}'" />
              <div>
                <div class="name">${esc(i.name)}</div>
                <div class="price">${money(i.price)}</div>
              </div>
            </div>`).join("")}
        </div>
        <div class="checkout-summary__total"><span>Total</span><span>${money(total)}</span></div>
      </aside>`;
  }

  function stepBody() {
    if (STEPS[step].id === "cart") {
      return `
        <h2>Your cart</h2>
        <p class="checkout-step__hint">${items.length} item${items.length > 1 ? "s" : ""} · ${money(total)}</p>
        <div class="checkout-lines">
          ${items.map((i) => `
            <div class="checkout-line">
              <img src="${esc(i.image_url)}" alt="${esc(i.name)}" loading="lazy"
                   onerror="this.onerror=null;this.src='${PLACEHOLDER_IMG}'" />
              <div class="checkout-line__info">
                <p class="checkout-line__name">${esc(i.name)}</p>
                <p class="checkout-line__meta">${esc(i.category || "")}</p>
              </div>
              <p class="checkout-line__price">${money(i.price)}</p>
            </div>`).join("")}
        </div>
        <a class="checkout-step__link" href="./products.html">Add something else</a>`;
    }

    if (STEPS[step].id === "delivery") {
      return `
        <h2>Where is it going?</h2>
        <p class="checkout-step__hint">All four are required before an order can be placed.</p>
        ${field("name", "text", 'autocomplete="name"')}
        ${field("email", "email", 'autocomplete="email"')}
        ${field("phone", "tel", 'autocomplete="tel" placeholder="03XXXXXXXXX"')}
        ${field("address", "textarea", 'autocomplete="street-address"')}`;
    }

    if (STEPS[step].id === "payment") {
      return `
        <h2>How would you like to pay?</h2>
        <div class="payment-options">
          <label class="payment-option${payment === "cod" ? " is-selected" : ""}">
            <input type="radio" name="payment" value="cod" ${payment === "cod" ? "checked" : ""} />
            <div>
              <div class="payment-option__label">Cash on Delivery</div>
              <div class="payment-option__desc">Pay when your order arrives</div>
            </div>
          </label>
          ${payInfo ? `
          <label class="payment-option${payment === "nayapay" ? " is-selected" : ""}">
            <input type="radio" name="payment" value="nayapay" ${payment === "nayapay" ? "checked" : ""} />
            <div>
              <div class="payment-option__label">NayaPay</div>
              <div class="payment-option__desc">Send the amount from your NayaPay app, then enter the transaction ID</div>
            </div>
          </label>` : ""}
          ${jazzcashOn ? `
          <label class="payment-option${payment === "jazzcash" ? " is-selected" : ""}">
            <input type="radio" name="payment" value="jazzcash" ${payment === "jazzcash" ? "checked" : ""} />
            <div>
              <div class="payment-option__label">JazzCash</div>
              <div class="payment-option__desc">Pay securely on JazzCash with your mobile wallet or card</div>
            </div>
          </label>` : ""}
        </div>
        ${payment === "jazzcash" && jazzcashOn ? `
        <p class="np-box__note">After you place the order you will be taken to JazzCash to pay
          <strong>${money(total)}</strong>, then brought back here.</p>` : ""}
        ${payment === "nayapay" && payInfo ? `
        <div class="np-box">
          <p class="np-box__step"><span>1</span>Send <strong>${money(total)}</strong> on NayaPay to:</p>
          <div class="np-box__number">
            <strong id="np-number">${esc(payInfo.number)}</strong>
            <button type="button" class="btn btn--outline btn--sm" data-copy="${esc(payInfo.number)}">Copy</button>
          </div>
          ${payInfo.account_name ? `<p class="np-box__name">Account name: ${esc(payInfo.account_name)}</p>` : ""}
          <p class="np-box__step"><span>2</span>Copy the <strong>Transaction ID</strong> from your NayaPay receipt and paste it here:</p>
          <div class="form-group${values.txn && !txnValid() ? " invalid" : ""}" data-field="txn">
            <label for="cf-txn">Transaction ID</label>
            <input id="cf-txn" type="text" value="${esc(values.txn)}" maxlength="40"
                   autocomplete="off" spellcheck="false" placeholder="e.g. 9F3A27C1B0" />
            <div class="form-error">Enter the transaction ID from your receipt (6 to 40 letters or digits).</div>
          </div>
          <p class="np-box__note">We check your payment against our account. Your order is confirmed once it is matched, and you will get an email either way.</p>
        </div>` : ""}`;
    }

    const missing = invalidFields();
    return `
      <h2>Check and confirm</h2>
      ${missing.length ? `
        <p class="checkout-step__blocked">
          Still needed: ${missing.map((k) => esc(FIELDS[k].label.toLowerCase())).join(", ")}.
          <button type="button" class="checkout-step__link" data-goto="1">Go back and fix</button>
        </p>` : ""}
      ${payment === "nayapay" && !txnValid() ? `
        <p class="checkout-step__blocked">
          Still needed: the NayaPay transaction ID.
          <button type="button" class="checkout-step__link" data-goto="2">Go back and add it</button>
        </p>` : ""}
      <dl class="checkout-review">
        <div><dt>Name</dt><dd>${esc(values.name) || "—"}</dd></div>
        <div><dt>Email</dt><dd>${esc(values.email) || "—"}</dd></div>
        <div><dt>Phone</dt><dd>${esc(values.phone) || "—"}</dd></div>
        <div><dt>Address</dt><dd>${esc(values.address) || "—"}</dd></div>
        <div><dt>Payment</dt><dd>${PAY_LABEL[payment]}${payment === "nayapay" ? ` · ID ${esc(values.txn) || "—"}` : ""}</dd></div>
        <div><dt>Items</dt><dd>${items.length} · ${money(total)}</dd></div>
      </dl>
      <p class="checkout-step__hint">A confirmation goes to ${esc(values.email) || "your email"} once the order is placed.</p>`;
  }

  function nav() {
    const last = step === STEPS.length - 1;
    const blocked = last ? !canPlaceOrder() : false;
    return `
      <div class="checkout-nav">
        <button type="button" class="btn btn--outline" data-back ${step === 0 ? "disabled" : ""}>Back</button>
        ${last
          ? `<button type="button" class="btn btn--primary btn--lg" data-place
                     ${blocked || placing ? "disabled" : ""}>
               ${placing ? "Placing order…"
                 : payment === "jazzcash" ? `Pay with JazzCash — ${money(total)}`
                 : `Place Order — ${money(total)}`}
             </button>`
          : `<button type="button" class="btn btn--primary" data-next>Continue</button>`}
      </div>`;
  }

  function render({ toTop = false } = {}) {
    root.innerHTML = `
      ${stepper()}
      <div class="checkout-layout">
        <section class="checkout-form checkout-step" aria-live="polite">
          ${stepBody()}
          ${nav()}
        </section>
        ${summaryAside()}
      </div>`;
    bind();
    // Only when the step actually changes. Re-rendering for a radio button
    // should not yank the page around. scroll-padding-top on <html> keeps
    // the heading clear of the fixed header.
    if (toTop) root.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  // ── Behaviour ───────────────────────────────────────

  function markInvalid(keys) {
    keys.forEach((k) => root.querySelector(`[data-field="${k}"]`)?.classList.add("invalid"));
    const first = root.querySelector(`[data-field="${keys[0]}"] input, [data-field="${keys[0]}"] textarea`);
    first?.focus();
  }

  function bind() {
    Object.keys(FIELDS).forEach((key) => {
      const input = root.querySelector(`#cf-${key}`);
      if (!input) return;
      input.addEventListener("input", () => {
        values[key] = input.value;
        // Clear the error as soon as it is fixed, but do not raise one while
        // someone is still part-way through typing a valid value.
        const group = input.closest(".form-group");
        if (FIELDS[key].test(input.value)) group?.classList.remove("invalid");
      });
      input.addEventListener("blur", () => {
        const group = input.closest(".form-group");
        group?.classList.toggle("invalid", Boolean(input.value) && !FIELDS[key].test(input.value));
      });
    });

    const txn = root.querySelector("#cf-txn");
    if (txn) {
      txn.addEventListener("input", () => {
        values.txn = txn.value;
        if (txnValid()) txn.closest(".form-group")?.classList.remove("invalid");
      });
      txn.addEventListener("blur", () => {
        txn.closest(".form-group")?.classList.toggle("invalid", Boolean(txn.value) && !txnValid());
      });
    }
    root.querySelector("[data-copy]")?.addEventListener("click", async (e) => {
      try {
        await navigator.clipboard.writeText(e.currentTarget.dataset.copy);
        toastSuccess("Number copied.");
      } catch {
        toastError("Could not copy. Please select the number and copy it.");
      }
    });

    root.querySelectorAll('input[name="payment"]').forEach((radio) => {
      radio.addEventListener("change", () => { payment = radio.value; render(); });
    });

    root.querySelector("[data-back]")?.addEventListener("click", () => {
      if (step > 0) { step -= 1; render({ toTop: true }); }
    });

    root.querySelector("[data-next]")?.addEventListener("click", () => {
      // The delivery step is the only one that can hold you up, and it does
      // so here rather than at the end.
      if (STEPS[step].id === "delivery") {
        const bad = invalidFields();
        if (bad.length) { markInvalid(bad); return; }
      }
      if (STEPS[step].id === "payment" && payment === "nayapay" && !txnValid()) {
        root.querySelector('[data-field="txn"]')?.classList.add("invalid");
        root.querySelector("#cf-txn")?.focus();
        toastError("Enter your NayaPay transaction ID to continue.");
        return;
      }
      step += 1;
      render({ toTop: true });
    });

    root.querySelector("[data-goto]")?.addEventListener("click", (e) => {
      step = Number(e.currentTarget.dataset.goto);
      render({ toTop: true });
    });

    root.querySelector("[data-place]")?.addEventListener("click", submit);
  }

  async function submit() {
    // Re-checked here on purpose: the button being enabled is a convenience,
    // not the guarantee.
    if (placing || !canPlaceOrder()) {
      toastError("Please complete your delivery details first.");
      return;
    }
    placing = true;
    render();

    try {
      const order = await placeOrder({
        name: values.name.trim(),
        email: values.email.trim(),
        phone: values.phone.trim(),
        address: values.address.trim(),
        paymentMethod: payment,
        paymentReference: (values.txn || "").trim(),
        items: cart.items,
      });
      cart.clear();
      if (order.payment_method === "jazzcash") {
        // The order now holds its stock; paying it happens on JazzCash's own
        // page. The backend signs the request, so nothing secret passes
        // through this script.
        showRedirecting(order);
        window.location.assign(ROUTES.jazzcashStart(order.id));
        return;
      }
      showPlaced(order);
    } catch (err) {
      placing = false;
      // The server validates the same fields again. When it is the one that
      // objects, take the shopper back to the field rather than leaving a
      // toast on a page with nothing to act on.
      // 409 means the world moved between browsing and paying — the last one
      // sold while this order was being filled in. That is not a field error
      // and sending the shopper back to their address would be nonsense.
      if (err?.status === 409) {
        step = STEPS.findIndex((x) => x.id === "cart");
        render({ toTop: true });
        toastError(err.message || "An item just went out of stock.");
        return;
      }
      const serverFields = err?.details?.fields || {};
      const mapped = Object.keys(serverFields)
        .map((f) => f.replace(/^customer_/, "").replace("shipping_address", "address"))
        .filter((f) => f in FIELDS);
      if (mapped.length) {
        step = STEPS.findIndex((x) => x.id === "delivery");
        render({ toTop: true });
        markInvalid(mapped);
      } else {
        render();
      }
      toastError(err?.message || "Could not place order. Please try again.");
    }
  }

  function showRedirecting(order) {
    root.innerHTML = `
      <div class="checkout-done">
        <h2>Order #${esc(order.id)} placed</h2>
        <p>Taking you to JazzCash to pay <strong>${money(order.total_amount)}</strong>…</p>
        <p class="checkout-step__hint">If nothing happens,
          <a href="${esc(ROUTES.jazzcashStart(order.id))}">continue to JazzCash</a>.</p>
      </div>`;
  }

  function showPlaced(order) {
    // The email is reported as it actually happened. Promising a confirmation
    // that was never sent is worse than saying it did not go.
    const emailLine = order.email_sent
      ? `A confirmation has been sent to <strong>${esc(values.email)}</strong>.`
      : `We could not send the confirmation email just now — your order is safe, and you can track it with your phone number.`;
    root.innerHTML = `
      <div class="checkout-done">
        <div class="checkout-done__tick">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6"
               stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>
        </div>
        <h2>Order #${esc(order.id)} placed</h2>
        <p>${emailLine}</p>
        <dl class="checkout-review">
          <div><dt>Total</dt><dd>${money(order.total_amount)}</dd></div>
          <div><dt>Payment</dt><dd>${PAY_LABEL[order.payment_method] || esc(order.payment_method)}${order.payment_method === "nayapay" ? " · awaiting verification" : ""}</dd></div>
          <div><dt>Delivering to</dt><dd>${esc(order.shipping_address || values.address)}</dd></div>
        </dl>
        <div class="checkout-nav">
          <a class="btn btn--outline" href="./products.html">Keep shopping</a>
          <a class="btn btn--primary" href="./track-order.html?phone=${encodeURIComponent(values.phone)}">Track this order</a>
        </div>
      </div>`;
  }

  render();
}
