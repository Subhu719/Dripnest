const addLine = document.getElementById("add-order-line");
addLine.hidden = !document.querySelector(".manual-line[hidden]");
addLine.addEventListener("click", () => {
  const next = document.querySelector(".manual-line[hidden]");
  if (!next) return;
  next.hidden = false;
  next.querySelector("select").focus();
  addLine.hidden = !document.querySelector(".manual-line[hidden]");
});
