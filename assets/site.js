(function () {
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var header = document.querySelector(".site-header");
  var toggle = document.querySelector(".nav-toggle");
  var nav = document.querySelector("#site-nav");
  var narrow = window.matchMedia("(max-width: 768px)");

  function setSolid() {
    if (!header) {
      return;
    }
    header.classList.toggle("is-solid", window.scrollY > 24);
  }

  function focusable() {
    return nav ? Array.prototype.slice.call(nav.querySelectorAll("a")) : [];
  }

  function closeNav(restore) {
    if (!nav || !toggle) {
      return;
    }
    nav.classList.remove("is-open");
    toggle.setAttribute("aria-expanded", "false");
    document.body.classList.remove("nav-open");
    if (restore) {
      toggle.focus();
    }
  }

  function openNav() {
    if (!nav || !toggle) {
      return;
    }
    nav.classList.add("is-open");
    toggle.setAttribute("aria-expanded", "true");
    document.body.classList.add("nav-open");
    var links = focusable();
    if (links.length) {
      links[0].focus();
    }
  }

  if (toggle && nav) {
    toggle.addEventListener("click", function () {
      if (!narrow.matches) {
        return;
      }
      if (toggle.getAttribute("aria-expanded") === "true") {
        closeNav(false);
      } else {
        openNav();
      }
    });

    document.addEventListener("keydown", function (event) {
      if (!narrow.matches || toggle.getAttribute("aria-expanded") !== "true") {
        return;
      }
      if (event.key === "Escape") {
        closeNav(true);
        return;
      }
      if (event.key !== "Tab") {
        return;
      }
      var items = [toggle].concat(focusable());
      var first = items[0];
      var last = items[items.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    });

    nav.addEventListener("click", function (event) {
      if (event.target.closest("a")) {
        closeNav(false);
      }
    });

    narrow.addEventListener("change", function () {
      if (!narrow.matches) {
        closeNav(false);
      }
    });
  }

  setSolid();
  window.addEventListener("scroll", setSolid, { passive: true });

  var heroBg = document.querySelector(".hero-bg");
  if (!reduce && heroBg) {
    window.addEventListener(
      "scroll",
      function () {
        var shift = Math.min(window.scrollY, 700) * 0.16;
        heroBg.style.transform = "translateY(" + shift + "px)";
      },
      { passive: true }
    );
  }

  if (reduce || !("IntersectionObserver" in window)) {
    document.documentElement.classList.add("js");
    return;
  }

  var nodes = document.querySelectorAll(".reveal");
  Array.prototype.forEach.call(nodes, function (node, index) {
    var rect = node.getBoundingClientRect();
    if (rect.top < window.innerHeight * 0.9 && rect.bottom > 0) {
      node.classList.add("is-visible");
    } else {
      node.style.transitionDelay = (index % 4) * 80 + "ms";
    }
  });

  var observer = new IntersectionObserver(
    function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) {
          return;
        }
        entry.target.classList.add("is-visible");
        observer.unobserve(entry.target);
      });
    },
    { threshold: 0.14 }
  );

  Array.prototype.forEach.call(nodes, function (node) {
    if (!node.classList.contains("is-visible")) {
      observer.observe(node);
    }
  });

  document.documentElement.classList.add("js");
})();
