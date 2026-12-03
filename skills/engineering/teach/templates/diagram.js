/* 分页图：按 data-step / data-say 逐页揭示，没有 JS 时显示完整图。 */
(function () {
  "use strict";

  function firstNumber(spec, fallback) {
    var match = String(spec == null ? "" : spec).match(/\d+/);
    return match ? parseInt(match[0], 10) : fallback;
  }

  // "2" 表示第 2 页起一直在；"2-3" 表示只在第 2 到第 3 页。
  function stepRange(spec) {
    var parts = String(spec).split("-");
    var start = firstNumber(parts[0], 1);
    var end = parts.length > 1 ? firstNumber(parts[1], start) : Infinity;
    return [start, end];
  }

  function setup(figure) {
    if (figure.getAttribute("data-diagram-ready") === "true") return;

    var elements = Array.prototype.slice.call(
      figure.querySelectorAll("[data-step], [data-say]")
    );
    if (!elements.length) return;

    var pages = 0;
    elements.forEach(function (el) {
      var step = el.getAttribute("data-step");
      if (step !== null) {
        var range = stepRange(step);
        pages = Math.max(pages, range[0]);
        if (isFinite(range[1])) pages = Math.max(pages, range[1]);
      }
      var say = el.getAttribute("data-say");
      if (say !== null) pages = Math.max(pages, firstNumber(say, 1));
    });
    pages = Math.max(pages, firstNumber(figure.getAttribute("data-count"), 1));
    if (pages < 2) return;

    var current = 1;
    var bar = figure.querySelector("[data-steps-controls]");
    var prev;
    var next;
    var progress;

    if (bar) {
      bar.innerHTML = "";
      prev = document.createElement("button");
      prev.type = "button";
      prev.textContent = "上一步";
      progress = document.createElement("span");
      progress.className = "diagram-progress";
      progress.setAttribute("aria-live", "polite");
      next = document.createElement("button");
      next.type = "button";
      next.textContent = "下一步";
      bar.appendChild(prev);
      bar.appendChild(progress);
      bar.appendChild(next);
    }

    function apply() {
      elements.forEach(function (el) {
        var step = el.getAttribute("data-step");
        var say = el.getAttribute("data-say");
        var start = 1;
        var end = Infinity;

        if (step !== null) {
          var range = stepRange(step);
          start = range[0];
          end = range[1];
        } else if (say !== null) {
          start = firstNumber(say, 1);
        }

        var visible = current >= start && current <= end;
        var faded = say !== null && current > firstNumber(say, start);
        el.classList.toggle("is-hidden", !visible);
        el.classList.toggle("is-past", visible && faded);
      });

      if (progress) progress.textContent = current + " / " + pages;
      if (prev) prev.disabled = current === 1;
      if (next) next.disabled = current === pages;
      figure.setAttribute("data-page", String(current));
    }

    function go(delta) {
      var target = Math.max(1, Math.min(pages, current + delta));
      if (target === current) return;
      current = target;
      apply();
    }

    if (bar) {
      prev.addEventListener("click", function () {
        go(-1);
      });
      next.addEventListener("click", function () {
        go(1);
      });
    }

    if (!figure.hasAttribute("tabindex")) figure.setAttribute("tabindex", "0");
    figure.addEventListener("keydown", function (event) {
      if (event.key === "ArrowLeft") {
        event.preventDefault();
        go(-1);
      } else if (event.key === "ArrowRight") {
        event.preventDefault();
        go(1);
      }
    });

    figure.setAttribute("data-diagram-ready", "true");
    apply();
  }

  function boot() {
    Array.prototype.forEach.call(
      document.querySelectorAll(".diagram[data-steps]"),
      setup
    );
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
