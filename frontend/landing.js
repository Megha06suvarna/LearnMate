/**
 * LearnMate — public landing interactions.
 *
 * Handles only marketing-page behaviour: navigation state, scroll reveal,
 * the companion's expression/parallax response, and the understanding-profile
 * bars. Signed-in workspace behaviour lives in app.js.
 */
(function () {
  "use strict";

  const prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  const NAV_SCROLL_THRESHOLD = 12;
  const PARALLAX_FACTOR = 0.06;
  const PARALLAX_LIMIT = 40;
  const REVEAL_THRESHOLD = 0.16;

  const nav = document.getElementById("public-header");
  const navLinks = document.getElementById("lm-nav-links");
  const navToggle = document.getElementById("lm-nav-toggle");
  const robot = document.querySelector("[data-robot]");
  const stage = document.querySelector("[data-robot-stage]");

  /* ------------------------------------------------------------- navigation */

  function setMenuOpen(open) {
    if (!navLinks || !navToggle) return;
    navLinks.classList.toggle("is-open", open);
    navToggle.setAttribute("aria-expanded", String(open));
    navToggle.setAttribute("aria-label", open ? "Close navigation menu" : "Open navigation menu");
  }

  function bindNavigation() {
    if (navToggle) {
      navToggle.addEventListener("click", () => {
        setMenuOpen(!navLinks.classList.contains("is-open"));
      });
    }

    if (navLinks) {
      navLinks.addEventListener("click", (event) => {
        if (event.target.closest("a")) setMenuOpen(false);
      });
    }

    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") setMenuOpen(false);
    });

    document.addEventListener("click", (event) => {
      if (!navLinks || !navLinks.classList.contains("is-open")) return;
      if (nav.contains(event.target)) return;
      setMenuOpen(false);
    });

    window.addEventListener("resize", () => {
      if (window.innerWidth > 1024) setMenuOpen(false);
    });

    updateNavOnScroll();
  }

  function updateNavOnScroll() {
    if (!nav) return;
    nav.classList.toggle("is-scrolled", window.scrollY > NAV_SCROLL_THRESHOLD);
  }

  /* --------------------------------------------------------- scroll spy */

  const SPY_SECTIONS = ["home", "features", "how-it-works", "inclusive", "about"];

  function bindScrollSpy() {
    if (!("IntersectionObserver" in window) || !navLinks) return;
    const links = new Map();
    navLinks.querySelectorAll("[data-nav-link]").forEach((link) => {
      const id = (link.getAttribute("href") || "").replace("#", "");
      if (id) links.set(id, link);
    });
    if (links.size === 0) return;

    const visible = new Map();
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          visible.set(entry.target.id, entry.isIntersecting ? entry.intersectionRatio : 0);
        });

        let activeId = null;
        let bestRatio = 0;
        SPY_SECTIONS.forEach((id) => {
          const ratio = visible.get(id) || 0;
          if (ratio > bestRatio) {
            bestRatio = ratio;
            activeId = id;
          }
        });

        if (!activeId) return;
        links.forEach((link, id) => {
          link.classList.toggle("is-active", id === activeId);
          if (id === activeId) link.setAttribute("aria-current", "true");
          else link.removeAttribute("aria-current");
        });
      },
      { threshold: [0, 0.2, 0.5, 0.8], rootMargin: "-72px 0px -35% 0px" },
    );

    SPY_SECTIONS.forEach((id) => {
      const section = document.getElementById(id);
      if (section) observer.observe(section);
    });
  }

  /* ------------------------------------------------------------ scroll reveal */

  function bindReveals() {
    const elements = Array.from(document.querySelectorAll("[data-reveal]"));
    const profile = document.querySelector(".lm-profile");

    if (prefersReducedMotion.matches || !("IntersectionObserver" in window)) {
      elements.forEach((element) => element.classList.add("is-revealed"));
      if (profile) profile.classList.add("is-active");
      return;
    }

    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (!entry.isIntersecting) return;
          const element = entry.target;
          const siblings = Array.from(element.parentElement ? element.parentElement.children : []);
          const index = Math.max(0, siblings.indexOf(element));
          element.style.transitionDelay = `${Math.min(index * 70, 280)}ms`;
          element.classList.add("is-revealed");
          observer.unobserve(element);
        });
      },
      { threshold: REVEAL_THRESHOLD, rootMargin: "0px 0px -8% 0px" },
    );

    elements.forEach((element) => observer.observe(element));

    if (profile) {
      const profileObserver = new IntersectionObserver(
        (entries) => {
          entries.forEach((entry) => {
            if (!entry.isIntersecting) return;
            profile.classList.add("is-active");
            profileObserver.disconnect();
          });
        },
        { threshold: 0.3 },
      );
      profileObserver.observe(profile);
    }
  }

  /* ------------------------------------------------------------- the robot */

  function bindRobot() {
    if (!robot || !stage) return;
    if (prefersReducedMotion.matches) return;

    let frame = null;

    const applyParallax = () => {
      frame = null;
      const rect = stage.getBoundingClientRect();
      if (rect.bottom < -200 || rect.top > window.innerHeight + 200) return;
      const offset = Math.max(
        -PARALLAX_LIMIT,
        Math.min(PARALLAX_LIMIT, -rect.top * PARALLAX_FACTOR),
      );
      stage.style.setProperty("--lm-parallax", `${offset.toFixed(1)}px`);
    };

    window.addEventListener(
      "scroll",
      () => {
        if (frame !== null) return;
        frame = window.requestAnimationFrame(applyParallax);
      },
      { passive: true },
    );
    applyParallax();

    // Gentle head tracking toward the pointer; disabled on touch-only devices.
    if (window.matchMedia("(hover: hover) and (pointer: fine)").matches) {
      let headFrame = null;
      let pointerX = 0;
      let pointerY = 0;

      const applyTilt = () => {
        headFrame = null;
        const rect = stage.getBoundingClientRect();
        if (rect.width === 0) return;
        const centreX = rect.left + rect.width / 2;
        const centreY = rect.top + rect.height / 2;
        const normalX = Math.max(-1, Math.min(1, (pointerX - centreX) / (rect.width / 2)));
        const normalY = Math.max(-1, Math.min(1, (pointerY - centreY) / (rect.height / 2)));
        robot.style.setProperty("--lm-tilt", `${(normalX * 3.2).toFixed(2)}deg`);
        robot.style.setProperty("--lm-look", `${(normalX * 6).toFixed(1)}px`);
        robot.style.setProperty("--lm-lean", `${(normalY * 2).toFixed(2)}deg`);
      };

      window.addEventListener(
        "pointermove",
        (event) => {
          pointerX = event.clientX;
          pointerY = event.clientY;
          if (headFrame !== null) return;
          headFrame = window.requestAnimationFrame(applyTilt);
        },
        { passive: true },
      );
    }

    // Expression changes with the section being read.
    const moodOf = (element) => {
      if (!element) return null;
      if (element.id === "features") return "thinking";
      if (element.id === "inclusive" || element.id === "problem") return "care";
      if (element.id === "home") return "welcome";
      return null;
    };

    if (!("IntersectionObserver" in window)) return;
    const moodObserver = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (!entry.isIntersecting) return;
          const mood = moodOf(entry.target);
          if (mood) {
            robot.dataset.mood = mood;
            if (stage.dataset) stage.dataset.mood = mood;
          }
        });
      },
      { threshold: 0.4 },
    );

    ["home", "problem", "features", "inclusive"].forEach((id) => {
      const section = document.getElementById(id);
      if (section) moodObserver.observe(section);
    });
  }

  /* ------------------------------------------------------------------ smooth */

  function bindSmoothAnchors() {
    if (prefersReducedMotion.matches) return;
    document.addEventListener("click", (event) => {
      const link = event.target.closest('a[href^="#"]');
      if (!link) return;
      const id = link.getAttribute("href").slice(1);
      if (!id) return;
      const target = document.getElementById(id);
      if (!target) return;
      event.preventDefault();
      target.scrollIntoView({ behavior: "smooth", block: "start" });
      if (window.history && typeof window.history.replaceState === "function") {
        window.history.replaceState(null, "", `#${id}`);
      }
    });
  }

  /* -------------------------------------------------------------------- boot */

  function init() {
    bindNavigation();
    bindScrollSpy();
    bindReveals();
    bindRobot();
    bindSmoothAnchors();
    window.addEventListener("scroll", updateNavOnScroll, { passive: true });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init, { once: true });
  } else {
    init();
  }
})();
