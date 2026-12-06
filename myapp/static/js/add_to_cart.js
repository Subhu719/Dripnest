let cartRequest = Promise.resolve();

document.addEventListener("submit", event => {
  const form = event.target;
  if (!form.matches("[data-add-to-cart]") || event.submitter?.hasAttribute("formaction")) return;

  event.preventDefault();
  const button = event.submitter || form.querySelector("button[type='submit']");
  if (button.disabled) return;

  const feedback = form.nextElementSibling;
  const body = new FormData(form);
  button.disabled = true;
  feedback.classList.remove("cart-feedback-error");
  feedback.textContent = "Adding…";

  cartRequest = cartRequest.then(async () => {
    try {
      const response = await fetch(form.action, {
        method: "POST",
        headers: { Accept: "application/json" },
        body,
      });
      if (!response.headers.get("content-type")?.includes("application/json")) {
        throw new Error("Unexpected cart response");
      }
      const result = await response.json();
      document.querySelectorAll("[data-cart-count]").forEach(badge => {
        badge.textContent = result.cart_count;
      });
      feedback.classList.toggle("cart-feedback-error", !response.ok);
      feedback.textContent = result.message;
    } catch {
      feedback.classList.add("cart-feedback-error");
      feedback.textContent = "Could not confirm the update. Check your cart or try again.";
    } finally {
      button.disabled = false;
    }
  });
});
