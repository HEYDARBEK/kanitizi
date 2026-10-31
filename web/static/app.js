/* Kanıtİzi Web — ilerleme yoklaması, bulgu filtreleri, sekmeler */
"use strict";

function $(sel, root) { return (root || document).querySelector(sel); }

/* --- koşum durumu yoklaması --- */
(function pollStatus() {
  var el = $("#run-status");
  if (!el) return;
  var runId = el.getAttribute("data-run");
  var t0 = Date.now();
  var timer = setInterval(function () {
    fetch("/api/runs/" + runId, { credentials: "same-origin" })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (d.status === "done") { clearInterval(timer); location.reload(); }
        else if (d.status === "error") {
          clearInterval(timer); el.textContent =
            "Koşum hatası: " + (d.error || "bilinmeyen");
        } else {
          var s = Math.round((Date.now() - t0) / 1000);
          el.textContent = "Paket denetleniyor… (" + s + sn(s) + " sürdü)";
        }
      })
      .catch(function () { /* ağ hatasında sıradaki tike bırak */ });
  }, 1500);
  function sn(s) { return s === 1 ? " saniye" : " saniye"; }
})();

/* --- bulgu tablosu --- */
(function findings() {
  var box = $("#findings-table");
  if (!box) return;
  var runId = box.getAttribute("data-run");
  fetch("/runs/" + runId + "/files/findings.jsonl",
        { credentials: "same-origin" })
    .then(function (r) { return r.text(); })
    .then(function (text) {
      var rows = text.split("\n").filter(Boolean).map(function (l) {
        try { return JSON.parse(l); } catch (e) { return null; }
      }).filter(Boolean);
      renderControls(rows);
      apply(rows);
    });

  function renderControls(rows) {
    var checks = {};
    rows.forEach(function (f) { checks[f.check_id] = true; });
    var sel = $("#f-check");
    Object.keys(checks).sort().forEach(function (c) {
      var o = document.createElement("option");
      o.textContent = c; sel.appendChild(o);
    });
    ["f-priority", "f-check", "f-severity"].forEach(function (id) {
      $("#" + id).addEventListener("change", function () { apply(); });
    });
    $("#f-search").addEventListener("input", function () { apply(); });
    box._rows = rows;
  }

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;",
               "'": "&#39;" }[c];
    });
  }

  function apply(cached) {
    var rows = cached || box._rows || [];
    var p = $("#f-priority").value, c = $("#f-check").value,
        s = $("#f-severity").value, q = $("#f-search").value.toLowerCase();
    var shown = rows.filter(function (f) {
      if (p && f.priority !== p) return false;
      if (c && f.check_id !== c) return false;
      if (s && f.severity !== s) return false;
      if (q && ((f.message || "") + " " + (f.evidence || "") + " " +
                (f.file || "")).toLowerCase().indexOf(q) < 0) return false;
      return true;
    });
    $("#f-count").textContent = shown.length + " / " + rows.length + " bulgu";
    box.innerHTML = shown.length ? shown.map(function (f) {
      var loc = f.file ? '<span class="f-loc">' + esc(f.file) +
        (f.line ? ":" + f.line : "") + "</span> " : "";
      return '<div class="f-row"><div class="f-head">' +
        '<span class="badge badge-' + esc(f.priority) + '">' +
        esc(f.priority) + "</span>" +
        '<span class="badge badge-muted">' + esc(f.check_id) + "</span>" +
        "<span class=\"small muted\">" + esc(f.severity) +
        " · " + esc(f.claim_level || "Verified") + "</span>" + loc +
        '</div><div class="f-msg">' + esc(f.message) + "</div>" +
        (f.evidence ? '<div class="f-ev">Kanıt: ' + esc(f.evidence) +
         "</div>" : "") +
        (f.remedy ? '<div class="f-ev">Öneri: ' + esc(f.remedy) +
         "</div>" : "") + "</div>";
    }).join("") : '<p class="muted">Filtreye uyan bulgu yok.</p>';
  }
})();

/* --- sekmeler --- */
(function tabs() {
  var ts = document.querySelectorAll(".tab");
  if (!ts.length) return;
  ts.forEach(function (t) {
    t.addEventListener("click", function () {
      ts.forEach(function (x) { x.classList.remove("active"); });
      t.classList.add("active");
      ["findings", "report"].forEach(function (name) {
        var panel = $("#tab-" + name);
        if (panel) panel.hidden = (t.getAttribute("data-tab") !== name);
      });
    });
  });
})();

/* --- yıkıcı formlar için onay (data-confirm="...") — CSP inline-handler
   izin vermediği için event delegation ile --- */
document.addEventListener("submit", function (ev) {
  var f = ev.target;
  if (f && f.getAttribute && f.getAttribute("data-confirm") &&
      !window.confirm(f.getAttribute("data-confirm"))) {
    ev.preventDefault();
  }
});
