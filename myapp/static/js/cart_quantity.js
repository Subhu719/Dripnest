const cartRegion = document.getElementById("cart-live");
const cartStatus = document.getElementById("cart-update-status");

cartRegion.addEventListener("submit", async event => {
  const form = event.target;
  const button = event.submitter;
  if (!form.matches("[data-cart-stepper]") || !button) return;

  event.preventDefault();
  if (cartRegion.getAttribute("aria-busy") === "true") return;

  const body = new FormData(form);
  body.set(button.name, button.value);
  const direction = Array.from(form.querySelectorAll("button")).indexOf(button);
  cartRegion.setAttribute("aria-busy", "true");
  cartStatus.textContent = "";
  try {
    const response = await fetch(form.action, {
      method: "POST",
      headers: { Accept: "application/json" },
      body,
    });
    const result = await response.json();
    if (typeof result.cart_html !== "string") throw new Error("Unexpected cart response");
    cartRegion.innerHTML = result.cart_html;
    document.querySelectorAll("[data-cart-count]").forEach(badge => {
      badge.textContent = result.cart_count;
    });
    const updatedForm = Array.from(cartRegion.querySelectorAll("[data-cart-stepper]"))
      .find(item => item.action === form.action);
    const buttons = updatedForm?.querySelectorAll("button");
    const focus = buttons?.[direction];
    (focus?.disabled ? updatedForm.querySelector("button:enabled") : focus)?.focus();
    cartStatus.textContent = result.message;
  } catch {
    cartStatus.textContent = "Could not confirm the quantity. Refresh your cart to check it.";
  } finally {
    cartRegion.setAttribute("aria-busy", "false");
  }
});
