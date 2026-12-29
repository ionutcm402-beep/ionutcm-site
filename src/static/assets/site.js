/* ionutcm.com: progressive enhancements for galleries, downloads, sharing and support.
   All content and navigation remain available without JavaScript. No analytics or requests to external services. */
(function () {
  "use strict";
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // Put the matching store first on a phone or tablet. Never redirect, hide a store,
  // store device information or send it anywhere. Desktop retains the original order.
  var ua = navigator.userAgent || "";
  var platform = /Android/i.test(ua) ? "android" :
    (/iPhone|iPad|iPod/i.test(ua) || (/Macintosh/i.test(ua) && navigator.maxTouchPoints > 1)) ? "ios" : "";
  if (platform) {
    document.querySelectorAll("[data-download-group]").forEach(function (group) {
      var preferred = group.querySelector('[data-platform="' + platform + '"]');
      if (preferred && preferred !== group.firstElementChild) {
        group.insertBefore(preferred, group.firstElementChild);
      }
    });
  }

  // Gallery controls are scoped to the current product page.
  document.querySelectorAll(".gallery").forEach(function (g) {
    var head = g.previousElementSibling;
    var nav = head && head.querySelector(".gallery-nav");
    if (!nav) return;
    var prev = nav.querySelector("[data-gallery-prev]");
    var next = nav.querySelector("[data-gallery-next]");
    var items = Array.from(g.querySelectorAll(".gallery-item"));
    var filters = head.querySelector("[data-gallery-filter]");
    function step() {
      var item = items.find(function (el) { return !el.hidden; });
      return item ? item.getBoundingClientRect().width + 20 : 240;
    }
    function update() {
      var max = g.scrollWidth - g.clientWidth - 2;
      nav.hidden = max <= 0;
      prev.disabled = g.scrollLeft <= 2;
      next.disabled = g.scrollLeft >= max;
    }
    prev.addEventListener("click", function () { g.scrollBy({ left: -step(), behavior: reduce ? "auto" : "smooth" }); });
    next.addEventListener("click", function () { g.scrollBy({ left: step(), behavior: reduce ? "auto" : "smooth" }); });
    g.addEventListener("scroll", update, { passive: true });
    window.addEventListener("resize", update);

    if (filters) {
      var buttons = Array.from(filters.querySelectorAll("[data-appearance-select]"));
      function select(theme) {
        items.forEach(function (item) { item.hidden = item.dataset.appearance !== theme; });
        buttons.forEach(function (button) { button.setAttribute("aria-pressed", String(button.dataset.appearanceSelect === theme)); });
        g.scrollLeft = 0;
        update();
      }
      buttons.forEach(function (button) {
        button.addEventListener("click", function () { select(button.dataset.appearanceSelect); });
      });
      var prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
      select(prefersDark ? "dark" : "light");
      filters.hidden = false;
    }
    update();

    // Native dialog: keyboard focus is contained by the browser, Escape closes it.
    // Keep the original file links as a fallback in older browsers and when JS is off.
    var viewer = g.parentElement.querySelector("[data-screen-viewer]");
    if (!viewer || typeof viewer.showModal !== "function") return;
    var title = viewer.querySelector("[data-viewer-title]");
    var count = viewer.querySelector("[data-viewer-count]");
    var pic = viewer.querySelector("[data-viewer-image]");
    var original = viewer.querySelector("[data-viewer-original]");
    var close = viewer.querySelector("[data-viewer-close]");
    var viewPrev = viewer.querySelector("[data-viewer-prev]");
    var viewNext = viewer.querySelector("[data-viewer-next]");
    var active = [], index = 0, trigger = null;

    function render() {
      var link = active[index];
      if (!link) return;
      var image = link.querySelector("img");
      title.textContent = link.dataset.screenCaption;
      count.textContent = (index + 1) + " of " + active.length;
      pic.alt = image ? image.alt : link.dataset.screenCaption;
      pic.src = link.href;
      original.href = link.href;
      viewPrev.disabled = viewNext.disabled = active.length < 2;
    }
    function move(by) {
      if (!active.length) return;
      index = (index + by + active.length) % active.length;
      render();
    }
    items.forEach(function (item) {
      var link = item.querySelector(".product-screen-link");
      if (!link) return;
      link.addEventListener("click", function (event) {
        if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        active = items.filter(function (el) { return !el.hidden; }).map(function (el) { return el.querySelector(".product-screen-link"); }).filter(Boolean);
        index = active.indexOf(link);
        if (index < 0) return;
        trigger = link;
        render();
        try { viewer.showModal(); } catch (_) { return; }
        event.preventDefault();
        document.documentElement.classList.add("viewer-open");
        close.focus();
      });
      link.setAttribute("aria-haspopup", "dialog");
    });
    viewPrev.addEventListener("click", function () { move(-1); });
    viewNext.addEventListener("click", function () { move(1); });
    close.addEventListener("click", function () { viewer.close(); });
    viewer.addEventListener("keydown", function (event) {
      if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
        event.preventDefault();
        move(event.key === "ArrowLeft" ? -1 : 1);
      }
    });
    viewer.addEventListener("close", function () {
      document.documentElement.classList.remove("viewer-open");
      pic.removeAttribute("src");
      if (trigger) trigger.focus({ preventScroll: true });
      trigger = null;
    });
  });

  // User-initiated native sharing, clipboard fallback, or a selectable canonical
  // app URL. Never share the current catalogue URL or collect visitor data.
  document.querySelectorAll("[data-share-wrapper]").forEach(function (wrapper) {
    var button = wrapper.querySelector("[data-share-url]");
    var status = wrapper.querySelector("[data-share-status]");
    var manual = wrapper.querySelector("[data-share-manual]");
    var field = wrapper.querySelector("[data-share-manual-url]");
    var payload = { title: button.dataset.shareTitle, url: button.dataset.shareUrl };
    var nativeShare = typeof navigator.share === "function";
    if (nativeShare && typeof navigator.canShare === "function") {
      try { nativeShare = navigator.canShare(payload); } catch (_) { nativeShare = false; }
    }
    var canCopy = navigator.clipboard && typeof navigator.clipboard.writeText === "function";
    if (!nativeShare) {
      button.textContent = canCopy ? "Copy link" : "App link";
      button.setAttribute("aria-label", (canCopy ? "Copy " : "Show ") + payload.title + " app link");
    }
    wrapper.hidden = false;
    function showManualLink() {
      manual.hidden = false;
      status.textContent = "Select and copy the link below.";
      field.focus();
      field.select();
    }
    button.addEventListener("click", async function () {
      status.textContent = "";
      manual.hidden = true;
      if (nativeShare) {
        try {
          await navigator.share(payload);
          return;
        } catch (error) {
          if (error && error.name === "AbortError") return;
        }
      }
      if (canCopy) {
        try {
          await navigator.clipboard.writeText(payload.url);
          status.textContent = "Link copied.";
          return;
        } catch (_) {}
      }
      showManualLink();
    });
  });

  // Copy the fixed canonical support answer link only when a visitor requests it.
  // The ordinary link remains available even if the Clipboard API is unsupported.
  document.querySelectorAll("[data-copy-answer-link]").forEach(function (button) {
    if (!navigator.clipboard || typeof navigator.clipboard.writeText !== "function") return;
    var status = button.parentElement.querySelector("[data-answer-status]");
    button.hidden = false;
    button.addEventListener("click", async function () {
      status.textContent = "";
      try {
        await navigator.clipboard.writeText(button.dataset.copyAnswerLink);
        status.textContent = "Answer link copied.";
      } catch (_) {
        status.textContent = "Could not copy. Use the direct link.";
      }
    });
  });

  // Local-only support search. The typed query never leaves the page.
  var search = document.querySelector("[data-support-search]");
  if (search) {
    var input = search.querySelector("input");
    var clear = search.querySelector("[data-search-clear]");
    var status = search.querySelector("[data-search-status]");
    var empty = document.querySelector("[data-search-empty]");
    var apps = Array.from(document.querySelectorAll(".support-app"));
    function filter() {
      var terms = input.value.toLowerCase().trim().split(/\s+/).filter(Boolean);
      var total = 0;
      apps.forEach(function (app) {
        var matches = 0;
        var appName = app.querySelector("h2").textContent.toLowerCase();
        app.querySelectorAll(".qa").forEach(function (question) {
          var summary = question.querySelector("summary");
          var answer = question.querySelector(".qa-answer");
          var text = appName + " " + (summary ? summary.textContent : "") + " " + (answer ? answer.textContent : "");
          text = text.toLowerCase();
          var visible = terms.every(function (term) { return text.indexOf(term) !== -1; });
          question.hidden = !visible;
          if (visible) matches++;
        });
        app.hidden = matches === 0;
        total += matches;
      });
      clear.hidden = input.value.length === 0;
      empty.hidden = total !== 0;
      status.textContent = terms.length ? total + (total === 1 ? " matching answer" : " matching answers") : "";
    }
    function reset() { input.value = ""; filter(); }
    input.addEventListener("input", filter);
    clear.addEventListener("click", function () { reset(); input.focus(); });
    document.querySelectorAll("[data-support-jump]").forEach(function (link) {
      link.addEventListener("click", reset);
    });
    window.addEventListener("hashchange", function () { if (input.value) reset(); });
    search.hidden = false;
    filter();
  }

  // A direct answer URL opens that exact answer. Existing section and guide anchors
  // keep their normal behaviour, and without JavaScript the summary is still visible.
  function openHashAnswer() {
    var hash = window.location && window.location.hash;
    if (!hash || hash.length < 2) return;
    var id;
    try { id = decodeURIComponent(hash.slice(1)); } catch (_) { return; }
    var details = document.getElementById(id);
    if (!details || !details.hasAttribute("data-faq-answer")) return;
    details.open = true;
    function scrollToAnswer() {
      if (typeof details.scrollIntoView === "function") details.scrollIntoView({ block: "start", behavior: "auto" });
    }
    if (typeof window.requestAnimationFrame === "function") window.requestAnimationFrame(scrollToAnswer);
    else scrollToAnswer();
  }
  window.addEventListener("hashchange", openHashAnswer);
  openHashAnswer();
})();
