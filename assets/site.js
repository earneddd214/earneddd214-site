(function () {
  var motion = window.matchMedia("(prefers-reduced-motion: reduce)");
  if (motion.matches) {
    return;
  }

  var header = document.querySelector(".site-header");
  if (header) {
    var compact = function () {
      header.classList.toggle("is-compact", window.scrollY > 12);
    };
    compact();
    window.addEventListener("scroll", compact, { passive: true });
  }

  var nodes = document.querySelectorAll(".reveal");
  if (!nodes.length) {
    return;
  }

  if (!("IntersectionObserver" in window)) {
    return;
  }

  Array.prototype.forEach.call(nodes, function (node) {
    var rect = node.getBoundingClientRect();
    if (rect.top < window.innerHeight * 0.92 && rect.bottom > 0) {
      node.classList.add("is-visible");
    }
  });

  document.documentElement.classList.add("js");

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
    { threshold: 0.16 }
  );

  Array.prototype.forEach.call(nodes, function (node) {
    if (!node.classList.contains("is-visible")) {
      observer.observe(node);
    }
  });
})();
