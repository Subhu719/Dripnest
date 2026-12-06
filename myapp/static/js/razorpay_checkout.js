const paymentForm = document.querySelector(".razorpay-payment");
const paymentButton = paymentForm.querySelector("button");
const paymentStatus = paymentForm.querySelector("[data-payment-status]");

async function postPayment(url, data) {
  const response = await fetch(url, {
    method: "POST", body: data, headers: { Accept: "application/json" },
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.message || "Payment could not be verified.");
  return result;
}

paymentForm.addEventListener("submit", async event => {
  event.preventDefault();
  if (!window.Razorpay) {
    paymentStatus.textContent = "Razorpay could not load. Please refresh and try again.";
    return;
  }
  paymentButton.disabled = true;
  paymentStatus.textContent = "Opening secure checkout…";
  let verifying = false;
  try {
    const details = await postPayment(paymentForm.action, new FormData(paymentForm));
    const checkout = new window.Razorpay({
      ...details,
      modal: { ondismiss: () => {
        if (!verifying) {
          paymentButton.disabled = false;
          paymentStatus.textContent = "Payment window closed. You can try again from this order.";
        }
      } },
      handler: async result => {
        verifying = true;
        paymentStatus.textContent = "Verifying your payment…";
        const data = new FormData(paymentForm);
        for (const name of ["razorpay_order_id", "razorpay_payment_id", "razorpay_signature"]) {
          data.set(name, result[name]);
        }
        try {
          const verified = await postPayment(paymentForm.dataset.verifyUrl, data);
          window.location.assign(verified.redirect);
        } catch (error) {
          paymentStatus.textContent = error.message;
        }
      },
    });
    checkout.on("payment.failed", () => {
      paymentStatus.textContent = "Payment failed. You can retry in the Razorpay window.";
    });
    checkout.open();
  } catch (error) {
    paymentStatus.textContent = error.message;
    paymentButton.disabled = false;
  }
});
