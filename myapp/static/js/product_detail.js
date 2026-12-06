document.addEventListener("DOMContentLoaded", () => {
  const image = document.getElementById("mainProductImage");
  const thumbnails = document.querySelectorAll(".thumbnail-item");
  thumbnails[0]?.classList.add("active");
  thumbnails.forEach(thumbnail => {
    thumbnail.addEventListener("click", () => {
      image.src = thumbnail.dataset.image;
      thumbnails.forEach(item => item.classList.toggle("active", item === thumbnail));
    });
    thumbnail.addEventListener("keydown", event => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        thumbnail.click();
      }
    });
  });

  const quantity = document.getElementById("productQuantity");
  document.getElementById("decreaseQty")?.addEventListener("click", () => {
    quantity.value = Math.max(1, (Number(quantity.value) || 1) - 1);
  });
  document.getElementById("increaseQty")?.addEventListener("click", () => {
    quantity.value = Math.min(Number(quantity.max), (Number(quantity.value) || 0) + 1);
  });
});
