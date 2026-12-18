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
    })
    .catch(function () {
      box.innerHTML = '<p class="warn">Bulgular yüklenemedi. Rapor dosyasını indirerek tekrar deneyin.</p>';
    });

  var CHECK_TR = {
    C1: "YAML ve Dosya Doğruluğu",
    C2: "Şema Doğrulama",
    C3: "Çapraz Doküman Başvurusu",
    C4: "Bağlantı Bütünlüğü",
    C5: "İzlenebilirlik Kapanışı",
    C6: "Kimlik Benzersizliği",
    C7: "Sürüm / Durum Başlığı"
  };
  var PRIO_TR = {
    P0: "P0 · Kritik Engelleyici",
    P1: "P1 · Yüksek Öncelik",
    P2: "P2 · Orta Uyarı",
    P3: "P3 · Bilgi"
  };
  var SEV_TR = { error: "Hata", warning: "Uyarı", info: "Bilgi" };

  function renderControls(rows) {
    var checks = {};
    rows.forEach(function (f) { checks[f.check_id] = true; });
    var sel = $("#f-check");
    Object.keys(checks).sort().forEach(function (c) {
      var o = document.createElement("option");
      o.value = c;
      o.textContent = CHECK_TR[c] ? (CHECK_TR[c] + " (" + c + ")") : c;
      sel.appendChild(o);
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
      var chkLabel = CHECK_TR[f.check_id] ? (CHECK_TR[f.check_id] + " (" + f.check_id + ")") : f.check_id;
      var prioLabel = PRIO_TR[f.priority] || f.priority;
      var sevLabel = SEV_TR[f.severity] || f.severity;
      return '<div class="f-row f-row-' + esc(f.priority) + '"><div class="f-head">' +
        '<span class="badge badge-' + esc(f.priority) + '">' +
        esc(prioLabel) + "</span>" +
        '<span class="badge badge-muted">' + esc(chkLabel) + "</span>" +
        '<span class="small muted">' + esc(sevLabel) + "</span> " + loc +
        '</div><div class="f-msg">' + esc(f.message) + "</div>" +
        (f.evidence ? '<div class="f-ev f-ev-box"><b>Kanıt:</b> ' + esc(f.evidence) +
         "</div>" : "") +
        (f.remedy ? '<div class="f-ev f-rem-box"><b>Nasıl düzeltilir:</b> ' + esc(f.remedy) +
         "</div>" : "") + "</div>";
    }).join("") : '<div class="empty-state"><h3>Bulgu bulunamadı</h3><p class="muted">Seçili filtrelerle eşleşen bir kayıt yok.</p></div>';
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
      ts.forEach(function (x) { x.setAttribute("aria-selected", x === t ? "true" : "false"); });
      ["findings", "report"].forEach(function (name) {
        var panel = $("#tab-" + name);
        if (panel) panel.hidden = (t.getAttribute("data-tab") !== name);
      });
    });
  });
})();

/* --- yükleme/denetim formlarında işlem geri bildirimi --- */
document.addEventListener("submit", function (ev) {
  var f = ev.target;
  if (!f || !f.querySelector) return;
  var submit = f.querySelector('button[type="submit"]');
  if (!submit || f.getAttribute("data-confirm")) return;
  if (f.action && (f.action.indexOf("/packages") >= 0 ||
                   f.action.indexOf("/runs") >= 0)) {
    submit.disabled = true;
    submit.innerHTML = '<span class="spinner"></span> İşleniyor…';
  }
});

/* --- mobil menü (hamburger) — ≤640px'te nav paneli açılır/kapanır;
   tablet (768px) mevcut satır-bölme davranışını korur --- */
(function navToggle() {
  var t = document.querySelector(".nav-toggle");
  var m = document.getElementById("navMenu");
  if (!t || !m) return;
  function setOpen(open) {
    m.classList.toggle("open", open);
    t.setAttribute("aria-expanded", open ? "true" : "false");
  }
  t.addEventListener("click", function () {
    setOpen(!m.classList.contains("open"));
  });
  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape") setOpen(false);
  });
  document.addEventListener("click", function (ev) {
    if (m.classList.contains("open") && !m.contains(ev.target) &&
        !t.contains(ev.target)) setOpen(false);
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

(function packageDrop() {
  var input = document.getElementById("package-files");
  var zone = document.getElementById("drop-zone");
  var label = document.getElementById("selected-files");
  if (!input || !zone || !label) return;
  function show() {
    label.textContent = input.files.length ?
      (input.files.length + " dosya seçildi: " +
       Array.prototype.map.call(input.files, function (f) { return f.name; }).join(", ")) : "";
  }
  input.addEventListener("change", show);
  ["dragenter", "dragover"].forEach(function (n) { zone.addEventListener(n, function (ev) {
    ev.preventDefault(); zone.classList.add("drag-over");
  }); });
  ["dragleave", "drop"].forEach(function (n) { zone.addEventListener(n, function (ev) {
    ev.preventDefault(); zone.classList.remove("drag-over");
  }); });
  zone.addEventListener("drop", function (ev) {
    if (ev.dataTransfer.files.length) { input.files = ev.dataTransfer.files; show(); }
  });
})();
