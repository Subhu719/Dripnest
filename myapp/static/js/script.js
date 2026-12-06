function initNavbar() {
  const navbar = document.querySelector(".navbar");
  const hamburger = document.getElementById("hamburger");
  const mobileMenu = document.getElementById("mobile-menu");

  if (navbar) {
    window.addEventListener("scroll", () => {
      navbar.classList.toggle("scrolled", window.scrollY > 10);
    });
  }
  if (hamburger && mobileMenu) {
    hamburger.addEventListener("click", () => {
      hamburger.classList.toggle("open");
      mobileMenu.classList.toggle("open");
    });
    // Close on nav link click
    mobileMenu.querySelectorAll("a").forEach(a => {
      a.addEventListener("click", () => {
        hamburger.classList.remove("open");
        mobileMenu.classList.remove("open");
      });
    });
  }
  // Active link
  const current = location.pathname.split("/").pop() || "index.html";
  document.querySelectorAll(".nav-links a, .mobile-menu a").forEach(a => {
    const href = a.getAttribute("href");
    if (href === current || (current === "" && href === "index.html")) {
      a.classList.add("active");
    }
  });

}

// ===== SCROLL ANIMATIONS =====
function initScrollAnimations() {
  if (!("IntersectionObserver" in window)) return;
  const observer = new IntersectionObserver((entries) => {
    entries.forEach(e => {
      if (e.isIntersecting) { e.target.classList.add("visible"); }
    });
  }, { threshold: 0.12 });
  document.querySelectorAll(".anim").forEach(el => observer.observe(el));
}


document.addEventListener("DOMContentLoaded", () => {
  initNavbar();
  initScrollAnimations();
  document.querySelectorAll(".faq-item button").forEach(button => {
    button.addEventListener("click", () => {
      const open = button.closest(".faq-item").classList.toggle("open");
      button.setAttribute("aria-expanded", open);
    });
  });
});
