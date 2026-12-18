"""HTML şablonları — sunucu tarafı üretilir, tüm dış veri kaçışlanır."""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone

from . import auditlog, plans
# INCOMPLETE gerekçe eşlemeleri — rapor ve web aynı kaynağı kullanır
from kanitizi.render import _NEXT_STEP, _REASON_TR

e = html.escape

MUTED_SPAN = '<span class="muted">—</span>'
_VERDICT_BADGE = {"HOLD": "badge-hold", "OK": "badge-ok",
                  "INCOMPLETE": "badge-incomplete"}
# karar durumları yalnız renkle değil ikon ve metinle de ayırt edilir
_VERDICT_ICON = {"HOLD": "⛔", "OK": "✓", "INCOMPLETE": "⚠"}
_VERDICT_DESC = {"HOLD": "geçmez", "OK": "geçti",
                 "INCOMPLETE": "değerlendirilemedi"}
_STATUS_BADGE = {"queued": "badge-muted", "running": "badge-run",
                 "done": "badge-ok", "error": "badge-hold"}


def page(title: str, body: str, user: dict | None = None,
         flash: str = "", flash_kind: str = "error") -> bytes:
    nav = ""
    if user:
        admin_links = ""
        if user.get("role") == "owner":
            admin_links = (
                '<a href="/users">Kullanıcılar</a>'
                '<a href="/audit-log">Denetim kaydı</a>')
        nav = f"""
<nav class="topnav">
  <a class="brand" href="/projects" aria-label="Kanıtİzi ana sayfa">
    <svg class="logo" viewBox="0 0 64 24" aria-hidden="true">
      <line x1="11" y1="12" x2="49" y2="12" stroke="currentColor" stroke-width="2" opacity=".35"/>
      <circle cx="6" cy="12" r="4.5" fill="none" stroke="currentColor" stroke-width="2"/>
      <circle cx="22" cy="12" r="4.5" fill="none" stroke="currentColor" stroke-width="2"/>
      <circle cx="38" cy="12" r="4.5" fill="none" stroke="currentColor" stroke-width="2"/>
      <circle cx="54" cy="12" r="7" fill="#0e9384"/>
      <path d="M50.9 12l2.2 2.2 4-4.4" stroke="#fff" stroke-width="1.9" fill="none" stroke-linecap="round" stroke-linejoin="round"/>
    </svg><span>Kanıtİzi</span></a>
  <button class="nav-toggle" type="button" aria-label="Menüyü aç veya kapat"
          aria-expanded="false" aria-controls="navMenu"><span class="nav-toggle-bar" aria-hidden="true"></span></button>
  <div class="nav-right" id="navMenu">
    {admin_links}
    <a href="/standards" title="Standart kataloğu ve destek seviyeleri">Standartlar</a>
    <a href="/pricing" title="Planlar ve kotalar">Planlar</a>
    <span class="nav-org" title="Organizasyon">{e(user['org_name'])}
      <small>· {e(user.get('org_plan', 'pilot'))}</small></span>
    <span class="nav-user">{e(user['email'])}</span>
    <form method="post" action="/logout" class="inline">
      <button class="btn btn-ghost btn-sm" type="submit">Çıkış</button>
    </form>
  </div>
</nav>"""
    flash_html = (f'<div class="flash flash-{e(flash_kind)}"'
                  + (' role="alert"' if flash_kind == "error"
                     else ' aria-live="polite"')
                  + f'>{e(flash)}</div>'
                  if flash else "")
    return f"""<!DOCTYPE html>
<html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)} · Kanıtİzi</title>
<link rel="stylesheet" href="/static/style.css">
</head><body>
{nav}
{flash_html}
<main class="container">
{body}
</main>
<footer class="footer">
  <span>Kanıtİzi — kanıtlı izlenebilirlik denetçisi · denetimler salt-okunur</span>
  <span class="footer-links">
    <a href="/pricing">Planlar</a> ·
    <a href="/privacy">Gizlilik &amp; KVKK</a> ·
    <a href="/terms">Kullanım Koşulları</a>
  </span>
</footer>
<script src="/static/app.js"></script>
</body></html>""".encode("utf-8")


def landing_page(standards: list[tuple]) -> bytes:
    """Anonim `GET /` — ürün landing page (uygulama içi, gerçek verilerle).

    standards: (code, title) demetleri — presets.catalog() kaynaklı;
    yalnızca gerçek katalog içerikleri gösterilir.
    """
    chips = "".join(
        f'<span class="std-chip" title="profil: {e(str(code))}">{e(str(title))}</span>'
        for code, title in standards)
    return page("Kanıtİzi — kanıtlı izlenebilirlik denetçisi", f"""
<nav class="topnav landing-nav" aria-label="Üst gezinme">
  <a class="brand" href="/" aria-label="Kanıtİzi ana sayfa">
    <svg class="logo" viewBox="0 0 64 24" aria-hidden="true">
      <line x1="11" y1="12" x2="49" y2="12" stroke="currentColor" stroke-width="2" opacity=".35"/>
      <circle cx="6" cy="12" r="4.5" fill="none" stroke="currentColor" stroke-width="2"/>
      <circle cx="22" cy="12" r="4.5" fill="none" stroke="currentColor" stroke-width="2"/>
      <circle cx="38" cy="12" r="4.5" fill="none" stroke="currentColor" stroke-width="2"/>
      <circle cx="54" cy="12" r="7" fill="#0e9384"/>
      <path d="M50.9 12l2.2 2.2 4-4.4" stroke="#fff" stroke-width="1.9" fill="none" stroke-linecap="round" stroke-linejoin="round"/>
    </svg><span>Kanıtİzi</span></a>
  <div class="nav-right">
    <a href="/pricing">Planlar</a>
    <a href="/login">Giriş yap</a>
    <a class="btn btn-primary btn-sm" href="/register">Ücretsiz başla</a>
  </div>
</nav>
<header class="hero">
  <div class="hero-inner">
    <span class="hero-pill">Denetim Öncesi İzlenebilirlik Kapısı</span>
    <h1>Gereksinim izlenebilirliğini
        <span class="hero-accent">kanıtıyla</span> denetleyin</h1>
    <p class="hero-sub">Kanıtİzi, Word, Excel, Markdown, YAML ve ReqIF
      doküman paketlerinizdeki gereksinim, tasarım ve doğrulama bağlantılarını
      deterministik kurallarla denetler; her bulguyu dosya ve satır kanıtıyla
      raporlar. Paketleriniz salt-okunur işlenir.</p>
    <div class="hero-cta">
      <a class="btn btn-primary" href="/register">Ücretsiz dene</a>
      <a class="btn btn-ghost-light" href="/sample-report">Örnek raporu incele</a>
      <a class="btn btn-ghost-light" href="/login">Giriş yap</a>
    </div>
    <div class="hero-trust">
      <span>✓ %100 deterministik (yapay zekâ uydurması yok)</span>
      <span>✓ Verileriniz dış servise gönderilmez</span>
      <span>✓ SHA-256 salt-okunur dosya garantisi</span>
    </div>
  </div>
</header>
<section class="landing-section">
  <h2>Kanıtİzi tam olarak ne yapar?</h2>
  <p class="muted">Mühendislik ve kalite dokümanlarınızı (Word, Excel, Markdown, YAML, ReqIF)
  tek seferde tarar; denetimden önce gözden kaçan 4 kritik sorunu dosya ve satır kanıtıyla bulur:</p>
  <div class="catch-grid">
    <div class="catch-card">
      <span class="catch-icon">1</span>
      <h3>Unutulan gereksinimleri yakalar</h3>
      <p>Word (SRS) dokümanınızda <code>REQ-004</code> yazıyor ama Excel izlenebilirlik
      matrisinde unutulmuşsa bunu anında <b>Kritik Engelleyici</b> olarak işaretler.</p>
    </div>
    <div class="catch-card">
      <span class="catch-icon">2</span>
      <h3>Eksik test ve tasarım kanıtlarını bulur</h3>
      <p>Matriste gereksinim var ama tasarım, test veya doğrulama sütunu boş bırakılmışsa
      hangi satırın eksik kaldığını tek tek listeler.</p>
    </div>
    <div class="catch-card">
      <span class="catch-icon">3</span>
      <h3>Kırık ve hayalet referansları ayıklar</h3>
      <p>Matriste <code>TEST-099</code> yazıyor ama paketteki hiçbir dokümanda böyle bir
      test yoksa ya da dosya bağlantısı kırıksa sizi uyarır.</p>
    </div>
    <div class="catch-card">
      <span class="catch-icon">4</span>
      <h3>Bozuk dosya ve sürüm eksiklerini bildirir</h3>
      <p>Açılmayan/bozuk Word, Excel, YAML dosyalarını ve sürüm/durum başlığı unutulmuş
      dokümanları tek raporda toplar.</p>
    </div>
  </div>
</section>
<section class="landing-section">
  <h2>Kimler için tasarlandı?</h2>
  <div class="steps">
    <div class="step">
      <h3>Kalite &amp; Denetim Danışmanları</h3>
      <p>Müşteri doküman paketlerini denetim öncesi dakikalar içinde tarayın;
      kendi firma adınızla (white-label) kanıtlı ön-denetim raporu teslim edin.</p></div>
    <div class="step">
      <h3>Sistem &amp; Yazılım Mühendisleri</h3>
      <p>Eksik gereksinim kapanışlarını, kırık bağlantıları ve tanımsız test
      referanslarını sürüm çıkmadan yakalayın.</p></div>
    <div class="step">
      <h3>Regülasyonlu Ürün Ekipleri</h3>
      <p>Otomotiv, medikal, havacılık ve endüstriyel projelerde izlenebilirlik
      matrisi hijyenini tekrarlanabilir biçimde koruyun.</p></div>
  </div>
</section>
<section class="landing-section">
  <h2>3 adımda nasıl çalışır?</h2>
  <div class="steps">
    <div class="step"><span class="step-no" aria-hidden="true">1</span>
      <h3>Doküman paketinizi yükleyin</h3>
      <p>Gereksinim dokümanlarınızı ve Excel/YAML izlenebilirlik matrisinizi
      (.zip veya tekil dosyalar) yükleyin. Dosyalarınız asla değiştirilmez.</p></div>
    <div class="step"><span class="step-no" aria-hidden="true">2</span>
      <h3>7 otomatik kontrol çalışsın</h3>
      <p>Dosya doğruluğu, kimlik benzersizliği, kırık bağlantılar, sürüm başlıkları
      ve gereksinim→test kapanışı tamamen deterministik kurallarla kontrol edilir.</p></div>
    <div class="step"><span class="step-no" aria-hidden="true">3</span>
      <h3>Yönetici raporunu indirin</h3>
      <p>Her eksik; dosya adı, satır numarası ve çözüm önerisiyle sunulur.
      Sonuç <b>Geçti (OK)</b>, <b>Yayınlanamaz (HOLD)</b> veya
      <b>Değerlendirilemedi (INCOMPLETE)</b> olarak net bildirilir.</p></div>
  </div>
</section>
<section class="landing-section">
  <h2>Gerçek bir denetim raporu önizlemesi</h2>
  <p class="muted">Aşağıdaki önizleme, gerçek bir denetim koşumundan
  üretilmiş örnek rapordur (kritik eksikler nedeniyle yayınlanamaz / HOLD kararıyla).</p>
  <div class="report-preview">
    <iframe src="/sample-report" title="Örnek Kanıtİzi denetim raporu"
      loading="lazy" sandbox=""></iframe>
  </div>
  <p><a class="btn btn-ghost" href="/sample-report">Raporu tam ekranda aç</a></p>
</section>
<section class="landing-section">
  <h2>Çalıştığı standart profilleri</h2>
  <p class="muted">Profiller, standart metnini içermez; sektörün ortak
  gereksinim kimlik kalıpları ve izlenebilirlik alan beklentileriyle
  çalışır. Ayrıntılı kapsam için giriş sonrası
  <a href="/standards">standart kataloğuna</a> bakın.</p>
  <div class="std-chips">{chips}</div>
</section>
<section class="landing-section">
  <h2>Şeffaf planlar</h2>
  <p class="muted">Ücretsiz başlayın; ekibiniz veya danışmanlık müşterileriniz
  büyüdükçe yükseltin.</p>
  {_pricing_cards_html()}
</section>
<section class="landing-section">
  <div class="honesty-box">
    <h2>Kapsam ve sınırlar — dürüstçe</h2>
    <ul>
      <li>Kanıtİzi <b>yapısal izlenebilirlik ve doküman denetimi</b>
      yapar; standartların tüm maddelerini değerlendirmez.</li>
      <li><b>Uygunluk, sertifikasyon veya kabul garantisi vermez.</b>
      Kabul, sahip onayı ve release kapısına aittir.</li>
      <li>OK = kritik bulgu yok; HOLD = P0/P1 bulgu var;
      INCOMPLETE = denetim kapsam koşulları sağlanmadan tamamlandı
      (uygunluk kararı değildir).</li>
    </ul>
  </div>
</section>
<section class="landing-section landing-final">
  <h2>Kanıtlı denetime geçmeye hazır mısınız?</h2>
  <div class="hero-cta">
    <a class="btn btn-primary" href="/register">Ücretsiz kayıt olun</a>
    <a class="btn btn-ghost" href="/pricing">Planları incele</a>
  </div>
</section>""")


def login_page(error: str = "", email: str = "") -> bytes:
    return page("Giriş", f"""
<div class="card card-narrow login-card">
<div class="login-brand">
  <svg viewBox="0 0 64 24" aria-hidden="true">
    <line x1="11" y1="12" x2="49" y2="12" stroke="#16232e" stroke-width="2" opacity=".3"/>
    <circle cx="6" cy="12" r="4.5" fill="none" stroke="#16232e" stroke-width="2"/>
    <circle cx="22" cy="12" r="4.5" fill="none" stroke="#16232e" stroke-width="2"/>
    <circle cx="38" cy="12" r="4.5" fill="none" stroke="#16232e" stroke-width="2"/>
    <circle cx="54" cy="12" r="7" fill="#0e9384"/>
    <path d="M50.9 12l2.2 2.2 4-4.4" stroke="#fff" stroke-width="1.9" fill="none" stroke-linecap="round" stroke-linejoin="round"/>
  </svg>
  <div><h1>Giriş</h1>
  <p class="muted small login-tag">Kanıtlı izlenebilirlik denetçisi</p></div>
</div>
<form method="post" action="/login">
  <label>E-posta<input type="email" name="email" required
    value="{e(email)}" autofocus></label>
  <label>Parola<input type="password" name="password" required></label>
  <button class="btn btn-primary" type="submit">Giriş yap</button>
</form>
<p class="muted">Hesabınız yok mu? <a href="/register">Kayıt olun</a> ·
<a href="/forgot">Parolamı unuttum</a></p>
</div>""", flash=error)


def register_page(error: str = "", form: dict | None = None,
                  invite: dict | None = None,
                  invite_token: str = "") -> bytes:
    if invite:
        # Davetli kayıt: org ve rol davetten gelir, e-posta eşleşmeli
        return page("Davetli kayıt", f"""
<div class="card card-narrow">
<h1>Davetli kayıt</h1>
<p class="muted"><b>{e(invite['org_name'] if 'org_name' in invite else '')}</b>
kuruluşuna davet edildiniz
(<b>{e(invite['email'])}</b>, rol: <b>{e(invite['role'])}</b>).</p>
<form method="post" action="/register">
  <input type="hidden" name="invite" value="{e(invite_token)}">
  <label>E-posta <small>(davetteki adresle aynı olmalı)</small>
    <input type="email" name="email" required maxlength="120"
    value="{e(invite['email'])}"></label>
  <label>Parola <small>(en az 8 karakter)</small>
    <input type="password" name="password" required minlength="8"></label>
  <button class="btn btn-primary" type="submit">Hesabımı oluştur</button>
</form>
</div>""", flash=error)
    f = form or {}
    return page("Kayıt", f"""
<div class="card card-narrow">
<h1>Kayıt</h1>
<p class="muted">Kayıt, bir organizasyon (danışmanlık/şirket) ve onun
sahip kullanıcısını oluşturur. Verileriniz organizasyonunuza ayrılır.
Kuruluşunuza davet edildiyseniz e-postanızdaki davet bağlantısını
kullanın.</p>
<form method="post" action="/register">
  <label>Organizasyon adı<input type="text" name="org" required maxlength="120"
    value="{e(f.get('org', ''))}"></label>
  <label>E-posta<input type="email" name="email" required maxlength="120"
    value="{e(f.get('email', ''))}"></label>
  <label>Parola <small>(en az 8 karakter)</small>
    <input type="password" name="password" required minlength="8"></label>
  <label>Raporlarda görünecek firma adı <small>(white-label, opsiyonel)</small>
    <input type="text" name="brand" maxlength="80"
      value="{e(f.get('brand', ''))}"
      placeholder="ÖR: ACME Kalite Danışmanlık"></label>
  <p class="muted small">Hesap oluşturarak <a href="/terms">Kullanım Koşulları</a>
    ve <a href="/privacy">Gizlilik &amp; KVKK Aydınlatma Metni</a>'ni kabul
    etmiş olursunuz.</p>
  <button class="btn btn-primary" type="submit">Hesap oluştur</button>
</form>
<p class="muted">Zaten hesabınız var mı? <a href="/login">Giriş yapın</a></p>
</div>""", flash=error)


def standards_page(user: dict, catalog_rows: list[dict],
                   level_labels: dict) -> bytes:
    """Standart kataloğu sayfası — destek seviyeleri ve kapsam şeffaflığı.

    catalog_rows: kanitizi.presets.catalog() çıktısı; level_labels:
    LEVEL_LABELS sözlüğü (kod → etiket/anlam).
    """
    from kanitizi.presets import FULL, PARTIAL, PLANNED
    lvl_badge = {
        FULL: '<span class="badge badge-ok">İzlenebilirlik profili</span>',
        PARTIAL: '<span class="badge badge-P2">Yapısal alt küme</span>',
        PLANNED: '<span class="badge badge-muted">Yol haritasında</span>',
    }
    meaning = "".join(
        f"<div class='card level-card level-{e(lvl)}'><h3>{e(level_labels[lvl]['label'])}</h3>"
        f"<p>{e(level_labels[lvl]['meaning'])}</p></div>"
        for lvl in (FULL, PARTIAL, PLANNED))
    rows = ""
    for s in catalog_rows:
        cov = s.get("coverage")
        cov_html = ""
        if cov:
            cov_html = (f"<small class='muted'>Denetler: "
                        f"{e(cov['denetler'])}</small><br>"
                        f"<small class='muted'>Denetlemez: "
                        f"{e(cov['denetlemez'])}</small>")
        src = s.get("source")
        src_html = (f"<a href='{e(src)}' rel='noopener' target='_blank'>"
                    f"yayıncı</a> <small class='muted'>(doğrulandı "
                    f"{e(s.get('verified', '—'))})</small>") if src \
            else "<span class='muted'>—</span>"
        note = f"<br><small class='muted'>{e(s['note'])}</small>" \
            if s.get("note") else ""
        detail = ""
        if s.get("check_mapping"):
            checks = "".join(
                f"<li><code>{e(cid)}</code> {e(label)}</li>"
                for cid, label in s["check_mapping"].items())
            prerequisites = "".join(
                f"<li>{e(item)}</li>" for item in s.get("prerequisites", []))
            evidence = "".join(
                f"<li>{e(item)}</li>"
                for item in s.get("evidence_expectations", []))
            detail = ("<details><summary>Profil ayrıntıları</summary>"
                      "<p><b>Kontrollerin anlamı</b></p><ul>" + checks +
                      "</ul><p><b>Başlamak için gerekenler</b></p><ul>" +
                      prerequisites + "</ul><p><b>Beklenen kanıt örnekleri</b></p><ul>" +
                      (evidence or "<li>Profil YAML'ında belirtilmemiş</li>") +
                      "</ul><p class='muted'>Bu liste uygunluk kanıtı değildir; "
                      "profilin C1–C7 için kullandığı yapısal beklentileri gösterir.</p>"
                      "</details>")
        rows += (
            f"<tr><td><code>{e(s['code'])}</code></td>"
            f"<td>{lvl_badge.get(s['support'], e(s['support']))}</td>"
            f"<td>{e(s['title'])}{note}</td>"
            f"<td>{e(s.get('edition', '—'))}</td>"
            f"<td>{e(s.get('publisher', '—'))}</td>"
            f"<td>{cov_html or MUTED_SPAN}{detail}</td>"
            f"<td>{src_html}</td></tr>")
    n_full = sum(1 for s in catalog_rows if s["support"] == FULL)
    n_part = sum(1 for s in catalog_rows if s["support"] == PARTIAL)
    n_plan = sum(1 for s in catalog_rows if s["support"] == PLANNED)
    return page("Standart kataloğu", f"""
<h1>Standart kataloğu</h1>
<p class="muted">{n_full} izlenebilirlik profili · {n_part} yapısal alt
küme · {n_plan} yol haritasında. Bir denetimde birden çok profil birlikte
seçilebilir.</p>
<div class="warn">Kanıtİzi <b>standartlara uygunluk veya sertifikasyon
garantisi vermez</b>. Bir profil, o standardın sektördeki ortak gereksinim
kimlik kalıpları ve izlenebilirlik alan beklentileriyle C1–C7 denetimini
koşar; standardın tamamının uygunluk değerlendirmesi değildir. Profiller
standart metnini içermez.</div>
<div class="level-grid">{meaning}</div>
<div class="card"><h2>C1–C7 neyi kontrol eder?</h2>
<p class="muted">Bu kontroller doküman paketinin yapısını ve izlerini inceler;
standart maddelerini, süreç uygulamasını veya ürünün gerçek dünyadaki güvenliğini
tek başına doğrulamaz.</p>
<ul>
<li><b>C1</b> YAML/şema ve zorunlu sözleşme alanları</li>
<li><b>C2</b> yapı ve alan tutarlılığı</li>
<li><b>C3</b> dokümanlar arası referans ve çapraz belge izleri</li>
<li><b>C4</b> bağlantıların hedefe ulaşması</li>
<li><b>C5</b> gereksinimden tasarım/test/kanıta izlenebilirlik</li>
<li><b>C6</b> kimlik benzersizliği ve tanımsız izlerin yakalanması</li>
<li><b>C7</b> başlıkta sürüm/durum beyanı</li>
</ul></div>
<div class="card" style="overflow-x:auto">
<table class="tbl">
<tr><th>Profil</th><th>Destek</th><th>Standart</th><th>Baskı/yıl</th>
<th>Yayıncı</th><th>Denetim kapsamı</th><th>Kaynak</th></tr>
{rows}
</table>
</div>
<p class="muted small">Kaynak bağlantıları resmî yayıncı sayfalarına
açılır; sürüm bilgileri kataloğa eklenmeden önce doğrulanmıştır.
&quot;Yapısal alt küme&quot; ve &quot;yol haritasında&quot; kayıtları
henüz denetlenebilir profil taşımaz — tahmini destek değil, dürüst
durum bildirimidir.</p>""", user=user)


def _run_badge(verdict: str) -> str:
    """Son denetimler tablosu için gerçek karar rozeti."""
    icon = _VERDICT_ICON.get(verdict, "")
    desc = _VERDICT_DESC.get(verdict, "")
    cls = _VERDICT_BADGE.get(verdict, "badge-muted")
    return (f'<span class="badge {cls}">{icon} {e(verdict)}'
            + (f' — {e(desc)}' if desc else "") + "</span>")


def projects_page(user: dict, projects: list[dict],
                  flash: str = "", recent_runs: list[dict] | None = None,
                  usage: dict | None = None
                  ) -> bytes:
    recent_runs = recent_runs or []
    usage_html = ""
    if usage:
        pl = usage["plan"]
        mb_used = usage["org_bytes"] / (1024 * 1024)
        mb_cap = f"{pl.max_storage_mb} MB" if pl.max_storage_mb else "sınırsız"
        run_cap = f"{pl.max_runs_per_month}" if pl.max_runs_per_month else "sınırsız"
        proj_cap = f"{pl.max_projects}" if pl.max_projects else "sınırsız"
        usage_html = f"""
<div class="usage-bar">
  <div><b>Plan:</b> <span class="badge badge-ok">{e(pl.title)}</span></div>
  <div><b>Proje:</b> {len(projects)} / {proj_cap}</div>
  <div><b>Aylık denetim:</b> {usage['runs_month']} / {run_cap}</div>
  <div><b>Depolama:</b> {mb_used:.1f} MB / {mb_cap}</div>
  <a class="btn btn-ghost btn-sm" href="/pricing">Planı yükselt</a>
</div>"""
    rows = "".join(f"""
<tr>
  <td><a class="proj-link" href="/projects/{p['id']}">{e(p['name'])}</a>
      <div class="muted small">{e(p['description'][:120])}</div></td>
  <td><span class="badge badge-muted">{e(p['preset'])}</span></td>
  <td class="muted">{e((p['created_at'] or '')[:10])}</td>
</tr>""" for p in projects)
    if projects:
        proj_html = (f'<h2>Projeleriniz ({len(projects)})</h2>'
                     f'<table class="tbl">{rows}</table>')
    else:
        proj_html = f"""
<div class="empty-state">
  <h3>Henüz projeniz yok</h3>
  <p class="muted">İlk projenizi oluşturun, doküman paketinizi yükleyin
  ve kanıtlı izlenebilirlik denetiminizi başlatın. Gösterilecek başka
  bir şey uydurmayız — veri yoksa burası boş kalır.</p>
</div>"""
    if recent_runs:
        run_rows = "".join(f"""
<tr>
  <td><a href="/runs/{r['id']}">{e(r.get('project_name') or r['id'][:8])}</a></td>
  <td>{_run_badge(str(r.get('verdict') or ''))}</td>
  <td class="muted">{r.get('findings_total', 0)} bulgu</td>
  <td class="muted">{e(str(r.get('preset') or ''))}</td>
  <td class="muted">{e((r.get('finished_at') or '')[:19].replace('T', ' '))}</td>
</tr>""" for r in recent_runs)
        recent_html = (f"<h2>Son denetimler</h2>"
                       f'<table class="tbl">{run_rows}</table>')
    else:
        recent_html = """
<div class="empty-state">
  <h3>Henüz denetim yok</h3>
  <p class="muted">Bir projeye paket yükleyip denetim başlattığınızda
  sonuçlar — gerçek kararlarıyla — burada listelenir.</p>
</div>"""
    return page("Projeler", f"""
<div class="page-head">
  <div>
    <h1>Denetim masası</h1>
    <p class="muted">{e(user['org_name'])} kuruluşu için projeler ve
    denetimler. Tüm veriler yalnızca kuruluşunuza aittir.</p>
  </div>
  <a class="btn btn-ghost btn-sm" href="/templates/traceability-matrix.csv">⬇ Başlangıç şablonu (CSV)</a>
</div>
{usage_html}
<div class="grid-2">
  <div class="card">
    <h2>Yeni proje</h2>
    <form method="post" action="/projects">
      <label>Proje adı<input type="text" name="name" required
        maxlength="120" placeholder="ÖR: Müşteri A — SRS denetimi"></label>
      <label>Açıklama <small>(opsiyonel)</small>
        <input type="text" name="description" maxlength="300"></label>
      <label>Varsayılan ön ayar
        <select name="preset">{_preset_options(default='generic')}</select>
      </label>
      <button class="btn btn-primary" type="submit">Proje oluştur</button>
    </form>
  </div>
  <div class="card">
    {proj_html}
  </div>
</div>
<div class="card dashboard-runs">
  {recent_html}
</div>""", user=user, flash=flash)


def _preset_options(default: str = "generic",
                    selected: str | None = None) -> str:
    from kanitizi.presets import available
    cur = selected if selected is not None else default
    # virgüllü çoklu seçim ('a,b') desteği
    chosen = {s.strip() for s in str(cur).split(",") if s.strip()}
    return "".join(
        f'<option value="{e(p)}"{" selected" if p in chosen else ""}>'
        f'{e(p)}</option>'
        for p in available())


def project_page(user: dict, project: dict, packages: list[dict],
                 runs: list[dict], error: str = "") -> bytes:
    pid = project["id"]
    is_owner = user.get("role") == "owner"

    def _del_pkg_form(p: dict) -> str:
        if not is_owner:
            return ""
        run_note = (" Koşum geçmişi de silinir." if p.get("run_count") else "")
        return (f'<form method="post" action="/projects/{pid}/packages/'
                f'{p["id"]}/delete" class="inline" '
                f'data-confirm="Paket ve dosyaları kalıcı olarak '
                f'silinsin mi?{run_note} Bu işlem geri alınamaz.">'
                f'<button class="btn btn-ghost btn-sm" type="submit">'
                f'Sil</button></form>')

    pkg_rows = "".join(f"""
<tr>
  <td><b>{e(p['display_name'])}</b>
    <details class="package-files"><summary>Dosyaları göster</summary>
    <ul>{''.join(f'<li>{e(n)}</li>' for n in p.get('file_names', [])) or '<li class="muted">Dosya listesi yok</li>'}</ul>
    </details></td>
  <td>{p['file_count']} dosya</td>
  <td class="muted">{p['size_bytes'] / 1024:.0f} KB</td>
  <td class="muted">{e((p['created_at'] or '')[:16].replace('T', ' '))}</td>
  <td>{_del_pkg_form(p)}</td>
</tr>""" for p in packages)
    pkg_opts = "".join(
        f'<option value="{e(p["id"])}">{e(p["display_name"])}'
        f' ({p["file_count"]} dosya)</option>' for p in packages)
    pkg_preview = "".join(
        f'<details class="package-files"><summary>{e(p["display_name"])} — '
        f'{p["file_count"]} dosya</summary><ul>'
        f'{"".join(f"<li>{e(n)}</li>" for n in p.get("file_names", []))}'
        f'</ul></details>' for p in packages)
    run_rows = "".join(_run_row(r, is_owner) for r in runs)
    empty_runs = ('<p class="muted">Henüz denetim koşulmadı.</p>'
                  if not runs else "")
    no_pkg = (f"""
<div class="demo-banner">
  <div><b>Henüz doküman paketi yok mu?</b>
    <span class="muted small">Örnek SRS (Word) + İzlenebilirlik Matrisi (Excel) paketiyle 10 saniyede gerçek denetim sonucunu görün.</span>
  </div>
  <form method="post" action="/projects/{pid}/demo" class="inline">
    <button class="btn btn-primary btn-sm" type="submit">⚡ Örnek paketle dene</button>
  </form>
</div>""" if not packages else "")
    del_project = (f"""
  <form method="post" action="/projects/{pid}/delete" class="inline"
    data-confirm="Proje kalıcı olarak silinsin mi? (Yalnız paketsiz projeler silinebilir.)">
    <button class="btn btn-ghost btn-sm" type="submit">Projeyi sil</button>
  </form>""" if is_owner else "")
    pkg_head = ("<tr><th>Paket</th><th>İçerik</th><th>Boyut</th>"
                "<th>Yüklenme</th><th></th></tr>" if is_owner else
                "<tr><th>Paket</th><th>İçerik</th><th>Boyut</th>"
                "<th>Yüklenme</th></tr>")
    return page(project["name"], f"""
<div class="page-head">
  <h1>{e(project['name'])}</h1>
  <a class="btn btn-ghost" href="/projects">← Projeler</a>
  {del_project}
</div>
<div class="grid-2">
  <div class="card">
    <h2>Doküman paketi yükle</h2>
    <p class="muted small">Bir <b>.zip</b> yükleyin (klasörün tamamı) veya
    birden çok dosya seçin. Yüklenen paket salt-okunur denetlenir;
    üzerinde değişiklik yapılmaz.</p>
    <form method="post" action="/projects/{pid}/packages"
      enctype="multipart/form-data">
      <label>Dosya(lar)<input id="package-files" type="file" name="files" multiple required
        accept=".zip,.md,.txt,.yaml,.yml,.json,.csv,.docx,.xlsx,.reqif"></label>
      <div id="drop-zone" class="drop-zone" tabindex="0">
        Dosyaları buraya sürükleyip bırakın veya yukarıdaki düğmeyle seçin.
        <span id="selected-files" class="muted small"></span>
      </div>
      <button class="btn btn-primary" type="submit">Yükle</button>
      <a class="btn btn-ghost btn-sm" href="/templates/traceability-matrix.csv">⬇ Şablon CSV indir</a>
    </form>
  </div>
  <div class="card">
    <h2>Yeni denetim</h2>
    {no_pkg}
    <form method="post" action="/projects/{pid}/runs">
      <label>Paket<select name="package" required>{pkg_opts}</select></label>
      <p class="muted small">Seçilebilir paketlerin tam dosya listesi:</p>
      {pkg_preview}
      <label>Profiller <small>(Ctrl ile birden çok seçilebilir)</small>
        <select name="preset" size="5" multiple>{_preset_options(
          default=project['preset'])}</select></label>
      <label>Önceki koşumla karşılaştır <small>(opsiyonel)</small>
        <select name="compare"><option value="">— yok —</option>
        {"".join(f'<option value="{e(r["engine_run_id"])}">'
                 f'{e((r["queued_at"] or "")[:16].replace("T", " "))} · '
                 f'{e(r.get("package_name", ""))} · {e(r.get("verdict") or r["status"])}</option>'
                 for r in runs if r["engine_run_id"])}</select></label>
      <label>Hazırlayan (white-label)
        <input type="text" name="brand" maxlength="80"
          value="{e(user.get('org_brand', ''))}"></label>
      <button class="btn btn-primary" type="submit"
        {'disabled' if not packages else ''}>Denetimi başlat</button>
    </form>
    <p class="muted small">%100 deterministik kural motoru: dokümanlarınız
    hiçbir dış yapay zekâ servisine gönderilmez; aynı pakette her zaman aynı
    kanıtlı sonucu verir.</p>
  </div>
</div>
<div class="card">
  <h2>Paketler ({len(packages)})</h2>
  {f'<table class="tbl">{pkg_head}{pkg_rows}</table>' if packages else '<p class="muted">Paket yok.</p>'}
</div>
<div class="card">
  <h2>Denetim geçmişi ({len(runs)})</h2>
  {empty_runs}
  <table class="tbl">
  <tr><th>Koşum</th><th>Paket</th><th>Ön ayar</th><th>Durum</th>
  <th>Karar</th><th>Bulgu</th><th>Zaman</th></tr>
  {run_rows}</table>
</div>""", user=user, flash=error)


def _run_row(r: dict, is_owner: bool = False) -> str:
    verdict = r.get("verdict")
    vb = (f'<span class="badge {_VERDICT_BADGE.get(verdict, "badge-muted")}">'
          f'{e(verdict or "")}</span>' if verdict else "")
    st = (f'<span class="badge '
          f'{_STATUS_BADGE.get(r["status"], "badge-muted")}">'
          f'{e(r["status"])}</span>')
    prio = r.get("findings_by_priority") or "{}"
    try:
        prio = json.loads(prio) if isinstance(prio, str) else prio
    except ValueError:
        prio = {}
    dist = ", ".join(f"{k}:{v}" for k, v in sorted(prio.items()))
    link = (f'<a href="/runs/{e(r["id"])}">{e(r["id"][:8])}…</a>'
            if r["status"] == "done" else e(r["id"][:8]) + "…")
    return f"""<tr>
<td>{link}</td><td>{e(r.get('package_name', ''))}</td>
<td><span class="badge badge-muted">{e(r['preset'])}</span></td>
<td>{st}</td><td>{vb}</td>
<td>{r.get('findings_total') if r.get('findings_total') is not None else '—'}
  <small class="muted">{e(dist)}</small></td>
<td class="muted small">{e((r.get('queued_at') or '')[:16].replace('T', ' '))}
  {((f'<form method="post" action="/runs/{e(r["id"])}/delete" class="inline" '
      f'data-confirm="Bu koşum ve raporları kalıcı olarak silinsin mi?">'
      f'<button class="btn btn-ghost btn-sm" type="submit">Koşumu sil</button></form>') if is_owner else '')}
</td>
</tr>"""


def run_page(user: dict, run: dict) -> bytes:
    rid = run["id"]
    is_owner = user.get("role") == "owner"
    del_form = (f"""
  <form method="post" action="/runs/{e(rid)}/delete" class="inline"
    data-confirm="Koşum, raporları ve dosyalarıyla kalıcı olarak silinsin mi?">
    <button class="btn btn-ghost btn-sm" type="submit">Koşumu sil</button>
  </form>""" if is_owner else "")
    if run["status"] in ("queued", "running"):
        return page("Denetim sürüyor", f"""
<div class="card">
  <h1>Denetim sürüyor <span class="spinner"></span></h1>
  <p id="run-status" data-run="{e(rid)}">Paket denetleniyor…</p>
  <p class="muted">Bu sayfa otomatik güncellenir; kapatmayabilirsiniz.</p>
  <p><a class="btn btn-ghost" href="/projects/{e(run['project_id'])}">← Projeye dön</a></p>
</div>""", user=user)
    if run["status"] == "error":
        return page("Koşum hatası", f"""
<div class="card">
  <h1>Koşum hatası</h1>
  <p class="warn">{e(run.get('error') or 'bilinmeyen hata')}</p>
  <form method="post" action="/runs/{e(rid)}/retry" class="inline">
    <button class="btn btn-primary" type="submit">Yeniden dene</button>
  </form>
  <a class="btn btn-ghost" href="/projects/{e(run['project_id'])}">← Projeye dön</a>
  {del_form}
</div>""", user=user)
    # done
    verdict = run.get("verdict") or ""
    vb = ""
    if verdict:
        icon = _VERDICT_ICON.get(verdict, "")
        desc = _VERDICT_DESC.get(verdict, "")
        vb = (f'<span class="badge {_VERDICT_BADGE.get(verdict, "badge-muted")}">'
              f'KAPI KARARI: {icon} {e(verdict)}'
              + (f' — {e(desc)}' if desc else "") + '</span>')
    # v4.4 — INCOMPLETE gerekçeleri (app.py manifest'ten ekler)
    inc_html = ""
    reasons = run.get("incomplete_reasons") or []
    if reasons:
        items = "".join(
            f"<li><b>{e(_REASON_TR.get(str(r.get('code') or ''), str(r.get('code') or '?')))}:</b> "
            f"{e(str(r.get('message', '')))}</li>" for r in reasons)
        kodlar = [str(r.get("code") or "") for r in reasons]
        oneri = next((_NEXT_STEP.get(k) for k in kodlar if k in _NEXT_STEP),
                     None)
        oneri_html = (f'<p><b>Sonraki adım:</b> {e(oneri)}</p>'
                      if oneri else "")
        inc_html = (f'<div class="warn"><b>Değerlendirilemedi — nedenler'
                    f'</b><ul>{items}</ul>'
                    f'Bu koşum uygunluk kanıtı olarak kullanılamaz.'
                    f'{oneri_html}</div>')
    prio = run.get("findings_by_priority") or "{}"
    try:
        prio = json.loads(prio) if isinstance(prio, str) else prio
    except ValueError:
        prio = {}
    crit_n = prio.get("P0", 0) + prio.get("P1", 0)
    warn_n = prio.get("P2", 0) + prio.get("P3", 0)
    dist = " · ".join(f"{k}: {v}" for k, v in sorted(prio.items())) or "bulgu yok"
    return page("Koşum " + rid[:8], f"""
<div class="page-head">
  <div>
    <h1>Denetim sonucu <small class="muted">({e(run.get('package_name', ''))})</small></h1>
    <p class="muted small">Profil: <b>{e(run['preset'])}</b> · Tamamlanma: {e((run.get('finished_at') or '')[:19].replace('T', ' '))}</p>
  </div>
  <a class="btn btn-ghost" href="/projects/{e(run['project_id'])}">← Projeye dön</a>
</div>
<div class="run-kpi-grid">
  <div class="run-kpi {'run-kpi-crit' if verdict == 'HOLD' else ('run-kpi-ok' if verdict == 'OK' else 'run-kpi-warn')}">
    <span class="kpi-lbl">Denetim Kararı</span>
    <div class="run-kpi-badge">{vb}</div>
  </div>
  <div class="run-kpi {'run-kpi-crit' if crit_n else 'run-kpi-ok'}">
    <span class="kpi-lbl">Kritik Eksikler (P0 / P1)</span>
    <div class="run-kpi-val">{crit_n}</div>
    <span class="muted small">{'Yayın öncesi kapatılmalı' if crit_n else 'Engelleyici eksik yok'}</span>
  </div>
  <div class="run-kpi run-kpi-warn">
    <span class="kpi-lbl">Uyarı &amp; İyileştirme (P2 / P3)</span>
    <div class="run-kpi-val">{warn_n}</div>
    <span class="muted small">İnceleme önerilir</span>
  </div>
  <div class="run-kpi run-kpi-info">
    <span class="kpi-lbl">Toplam Bulgu</span>
    <div class="run-kpi-val">{run.get('findings_total', 0)}</div>
    <span class="muted small">{e(dist)}</span>
  </div>
</div>
{inc_html}
<div class="card">
  <div class="downloads" style="margin-top:0;padding-top:0;border-top:0">
    <a class="btn btn-primary btn-sm" href="/runs/{e(rid)}/files/report.html" target="_blank" rel="noopener">🖨️ Raporu Aç / PDF Kaydet</a>
    <a class="btn btn-sm" href="/runs/{e(rid)}/files/report.md">📝 Markdown Rapor</a>
    <a class="btn btn-sm" href="/runs/{e(rid)}/archive.zip">⬇️ Tüm Dosyalar (ZIP)</a>
    <a class="btn btn-sm" href="/runs/{e(rid)}/files/registry-draft.yaml">📋 Eksik Kayıt Taslağı</a>
    <a class="btn btn-sm" href="/runs/{e(rid)}/files/findings.jsonl">🔢 Ham Bulgular (JSONL)</a>
    <a class="btn btn-sm" href="/runs/{e(rid)}/files/run_manifest.json">🗃️ Teknik Manifest</a>
    {del_form}
  </div>
</div>
<div class="tabs">
  <button class="tab active" data-tab="findings">Bulgular ({run.get('findings_total', 0)})</button>
  <button class="tab" data-tab="report">Yönetici Raporu Önizleme</button>
</div>
<div id="tab-findings" class="card tab-panel">
  <div class="filters">
    <select id="f-priority">
      <option value="">Tüm öncelikler</option>
      <option value="P0">P0 — Kritik Engelleyici</option>
      <option value="P1">P1 — Yüksek Öncelik</option>
      <option value="P2">P2 — Orta Uyarı</option>
      <option value="P3">P3 — Bilgi</option>
    </select>
    <select id="f-check"><option value="">Tüm kontroller</option></select>
    <select id="f-severity">
      <option value="">Tüm önemler</option>
      <option value="error">Hata (error)</option>
      <option value="warning">Uyarı (warning)</option>
      <option value="info">Bilgi (info)</option>
    </select>
    <input id="f-search" type="search" placeholder="Dosya, ID veya metin ara…">
    <span id="f-count" class="muted small"></span>
  </div>
  <div id="findings-table" data-run="{e(rid)}"></div>
</div>
<div id="tab-report" class="tab-panel" hidden>
  <iframe class="report-frame" src="/runs/{e(rid)}/files/report.html"
    title="Denetim raporu" sandbox=""></iframe>
</div>""", user=user)


def error_page(user: dict | None, code: int, message: str) -> bytes:
    return page(f"Hata {code}", f"""
<div class="card card-narrow">
<h1>{code}</h1>
<p>{e(message)}</p>
<p><a class="btn btn-ghost" href="/">Ana sayfa</a></p>
</div>""", user=user)


def forgot_page() -> bytes:
    return page("Parola sıfırlama", f"""
<div class="card card-narrow">
<h1>Parolamı unuttum</h1>
<p class="muted">Parola sıfırlama bağlantısı yalnızca kuruluşunuzun
sahibi (owner) ya da Kanıtİzi operatörü tarafından üretilir ve güvenli
bir kanaldan size iletilir. Lütfen kuruluş yöneticinizle veya destek
hattıyla iletişime geçin.</p>
<p><a class="btn btn-ghost" href="/login">← Girişe dön</a></p>
</div>""")


def reset_page(token: str) -> bytes:
    return page("Parola sıfırla", f"""
<div class="card card-narrow">
<h1>Yeni parola belirle</h1>
<form method="post" action="/reset/{e(token)}">
  <label>Yeni parola <small>(en az 8 karakter)</small>
    <input type="password" name="password" required minlength="8"
    autofocus></label>
  <button class="btn btn-primary" type="submit">Parolayı güncelle</button>
</form>
<p class="muted small">Bağlantı tek kullanımlıktır; parola değişince
tüm açık oturumlarınız kapatılır.</p>
</div>""")


def users_page(user: dict, users: list[dict], invitations: list[dict],
               error: str = "", notice: str = "") -> bytes:
    rows = "".join(f"""
<tr>
  <td>{e(u['email'])}{' <span class="badge badge-muted">siz</span>' if u['id'] == user['id'] else ''}</td>
  <td><span class="badge {'badge-ok' if u['role'] == 'owner' else 'badge-muted'}">{e(u['role'])}</span></td>
  <td class="muted">{e((u['created_at'] or '')[:10])}</td>
  <td>
    <form method="post" action="/users/{e(u['id'])}/role" class="inline">
      <input type="hidden" name="role"
        value="{'member' if u['role'] == 'owner' else 'owner'}">
      <button class="btn btn-ghost btn-sm" type="submit"
        {'disabled' if u['id'] == user['id'] else ''}
        title="Rolü değiştir">{'Member yap' if u['role'] == 'owner' else 'Owner yap'}</button>
    </form>
    <form method="post" action="/users/{e(u['id'])}/reset" class="inline"
      data-confirm="Parola sıfırlama bağlantısı üretilsin mi?">
      <button class="btn btn-ghost btn-sm" type="submit">Parola sıfırla</button>
    </form>
  </td>
</tr>""" for u in users)
    inv_rows = "".join(f"""
<tr>
  <td>{e(i['email'])}</td>
  <td><span class="badge badge-muted">{e(i['role'])}</span></td>
  <td class="muted">{e((i['created_at'] or '')[:16].replace('T', ' '))}</td>
  <td>{'<span class="badge badge-ok">kullanıldı</span>' if i['accepted_at'] else
       '<span class="badge badge-run">bekliyor</span>'}</td>
</tr>""" for i in invitations)
    return page("Kullanıcılar", f"""
<h1>Kullanıcılar</h1>
<div class="grid-2">
  <div class="card">
    <h2>Davet üret</h2>
    <p class="muted small">SMTP yapılandırıldıysa davet e-postayla gönderilir;
    değilse bağlantı ekranda gösterilir. Bağlantı 24 saat geçerlidir ve kayıt
    e-postası davetteki adresle eşleşmelidir.</p>
    <form method="post" action="/users/invite">
      <label>E-posta<input type="email" name="email" required
        maxlength="120" placeholder="kullanici@sirket.com"></label>
      <label>Rol<select name="role">
        <option value="member" selected>member — proje/koşum işlemleri</option>
        <option value="owner">owner — kullanıcı ve silme yetkisi</option>
      </select></label>
      <button class="btn btn-primary" type="submit">Davet üret</button>
    </form>
  </div>
  <div class="card">
    <h2>Kuruluş kullanıcıları ({len(users)})</h2>
    <table class="tbl">
    <tr><th>E-posta</th><th>Rol</th><th>Katılım</th><th>İşlemler</th></tr>
    {rows}</table>
  </div>
</div>
<div class="card">
  <h2>Davetler ({len(invitations)})</h2>
  {f'<table class="tbl"><tr><th>E-posta</th><th>Rol</th><th>Üretim</th><th>Durum</th></tr>{inv_rows}</table>' if invitations else '<p class="muted">Davet yok.</p>'}
</div>
<div class="card danger-zone">
  <h2>Kuruluş verilerini kalıcı olarak sil (KVKK)</h2>
  <p class="muted small">Bu işlem kuruluşunuza ait tüm kullanıcıları, projeleri,
  yüklenen doküman paketlerini, denetim raporlarını ve denetim kayıtlarını
  diskten ve veritabanından kalıcı olarak siler. Geri alınamaz.</p>
  <form method="post" action="/org/delete"
    data-confirm="DİKKAT: Kuruluşunuz ve TÜM verileri kalıcı olarak silinsin mi? Bu işlem geri alınamaz.">
    <button class="btn btn-danger btn-sm" type="submit">Kuruluşu ve tüm verileri sil</button>
  </form>
</div>""", user=user, flash=error or notice,
       flash_kind="error" if error else "info")


def audit_log_page(user: dict, events: list[dict]) -> bytes:
    def _lbl(a):
        return auditlog.ACTIONS.get(a, a)
    rows = "".join(f"""
<tr>
  <td class="muted small">{e((ev['ts'] or '')[:19].replace('T', ' '))}</td>
  <td>{e(_lbl(ev['action']))}</td>
  <td class="muted">{e(ev.get('user_email') or '—')}</td>
  <td class="muted small">{e(ev.get('target_type') or '')}
    {'<code>' + e(ev['target_id'][:10]) + '</code>' if ev.get('target_id') else ''}</td>
  <td class="muted small">{e(ev.get('detail') or '')}</td>
</tr>""" for ev in events)
    return page("Denetim kaydı", f"""
<h1>Denetim kaydı</h1>
<p class="muted">Kuruluşunuzdaki kimlik doğrulama, yükleme, koşum ve silme
olayları (son {len(events)} kayıt). Kayıtlar silinemez.</p>
<div class="card">
  {f'<table class="tbl"><tr><th>Zaman</th><th>Olay</th><th>Kullanıcı</th><th>Hedef</th><th>Ayrıntı</th></tr>{rows}</table>' if events else '<p class="muted">Kayıt yok.</p>'}
</div>""", user=user)


def _pricing_cards_html(current_plan: str = "") -> str:
    sales = e(plans.upgrade_contact())
    cards = [
        ("free", plans.PLANS["free"], False, [
            "2 aktif proje, ayda 10 denetim",
            "50 MB kuruluş depolama kotası",
            "Word, Excel, CSV, Markdown, YAML, ReqIF desteği",
            "Tüm C1–C7 kontrolleri ve 9 standart profili",
            "HTML / Markdown / PDF yazdırılabilir rapor",
        ], '<a class="btn btn-ghost" href="/register">Ücretsiz başla</a>'),
        ("pro", plans.PLANS["pro"], True, [
            "Sınırsız proje ve sınırsız aylık denetim",
            "2 GB kuruluş depolama + 10 ekip üyesi",
            "White-label firma adı ile müşteri raporları",
            "Koşumlar arası fark (karşılaştırma) raporu",
            "Öncelikli e-posta desteği",
        ], f'<a class="btn btn-primary" href="mailto:{sales}?subject=KanitIzi%20Pro%20Plan">Pro plana geç</a>'),
        ("enterprise", plans.PLANS["enterprise"], False, [
            "Sınırsız kullanıcı, 10+ GB depolama",
            "Kendi sunucunuzda (on-premise) Docker kurulumu",
            "Kuruma özel gereksinim kimlik ve iz profili",
            "Sözleşmeli veri işleme (DPA) & faturalı abonelik",
        ], f'<a class="btn btn-ghost" href="mailto:{sales}?subject=KanitIzi%20Kurumsal">Teklif iste</a>'),
    ]
    out = []
    for code, spec, featured, feats, cta in cards:
        cls = "price-card price-featured" if featured else "price-card"
        badge = ('<span class="badge badge-ok">Önerilen</span>' if featured
                 else ('<span class="badge badge-muted">Mevcut plan</span>'
                       if current_plan == code else ""))
        li = "".join(f"<li>✓ {e(f)}</li>" for f in feats)
        out.append(f"""
<div class="{cls}">
  <div class="price-head"><h3>{e(spec.title)}</h3>{badge}</div>
  <div class="price-val">{e(spec.price_label)}</div>
  <p class="muted small">{e(spec.tagline)}</p>
  <ul class="price-list">{li}</ul>
  <div class="price-cta">{cta}</div>
</div>""")
    return '<div class="pricing-grid">' + "".join(out) + "</div>"


def pricing_page(user: dict | None = None) -> bytes:
    cur = user.get("org_plan", "") if user else ""
    sales = e(plans.upgrade_contact())
    return page("Planlar ve Fiyatlandırma", f"""
<div class="page-head">
  <div>
    <h1>Planlar ve Fiyatlandırma</h1>
    <p class="muted">Ücretsiz başlayın; ilk müşteri projenizde veya ekibinizle
    Pro plana geçin. Sürpriz ücret yok, istediğiniz zaman verilerinizi silebilirsiniz.</p>
  </div>
  {'<a class="btn btn-ghost" href="/projects">← Projeler</a>' if user else '<a class="btn btn-ghost" href="/">← Ana sayfa</a>'}
</div>
{_pricing_cards_html(cur)}
<div class="card">
  <h2>Sık sorulan sorular</h2>
  <p><b>Plan yükseltme nasıl yapılır?</b> Faturalı (havale/EFT veya kurumsal fatura)
  geçiş için <a href="mailto:{sales}">{sales}</a> adresine kuruluş e-postanızı
  iletmeniz yeterlidir; hesabınız aynı gün Pro plana geçirilir.</p>
  <p><b>Dokümanlarım güvende mi?</b> Tüm paketler yalnızca kuruluşunuza ayrılmış
  alanda saklanır, salt-okunur taranır ve harici yapay zekâ modellerine gönderilmez.</p>
</div>""", user=user)


def privacy_page(user: dict | None = None) -> bytes:
    sales = e(plans.upgrade_contact())
    return page("Gizlilik Politikası ve KVKK Aydınlatma Metni", f"""
<div class="card">
  <h1>Gizlilik Politikası ve KVKK Aydınlatma Metni</h1>
  <p class="muted small">6698 sayılı Kişisel Verilerin Korunması Kanunu (KVKK) kapsamında bilgilendirme</p>
  <h2>1. İşlenen Veriler</h2>
  <ul>
    <li>Hesap bilgileri: kuruluş adı, e-posta adresi, rol ve tek yönlü özetlenmiş (PBKDF2-SHA256) parola.</li>
    <li>Hizmet verileri: yüklediğiniz teknik doküman paketleri, üretilen denetim raporları ve kuruluş içi işlem kayıtları.</li>
    <li>Oturum güvenliği: yalnızca sunucu tarafı SHA-256 özetli oturum belirteçleri (reklam/izleme çerezi kullanılmaz).</li>
  </ul>
  <h2>2. Veri İşleme Amacı ve Aktarım</h2>
  <p>Yüklenen dokümanlar yalnızca talep ettiğiniz yapısal izlenebilirlik denetimini
  gerçekleştirmek amacıyla salt-okunur işlenir. Web denetimlerinde doküman içerikleri
  harici yapay zekâ (LLM) servislerine <b>gönderilmez</b>. Üçüncü taraflarla reklam
  veya pazarlama amacıyla veri paylaşılmaz.</p>
  <h2>3. Veri Silme Hakkı</h2>
  <p>Kuruluş sahibi, <b>Kullanıcılar</b> sayfasındaki silme aracı üzerinden kuruluşuna
  ait tüm kullanıcıları, projeleri, paketleri ve raporları istediği zaman kalıcı olarak
  silebilir. Ek talepler için <a href="mailto:{sales}">{sales}</a> adresine yazabilirsiniz.</p>
</div>""", user=user)


def terms_page(user: dict | None = None) -> bytes:
    return page("Kullanım Koşulları", f"""
<div class="card">
  <h1>Kullanım Koşulları ve Sorumluluk Sınırı</h1>
  <h2>1. Hizmetin Kapsamı</h2>
  <p>Kanıtİzi, yüklenen teknik doküman paketlerinde yapısal izlenebilirlik,
  kimlik benzersizliği, bağlantı bütünlüğü ve üstbilgi kontrolleri yapan
  deterministik bir ön-denetim aracıdır.</p>
  <h2>2. Sertifikasyon ve Uygunluk Sınırı</h2>
  <p>Kanıtİzi raporları (<code>OK</code> / <code>HOLD</code> / <code>INCOMPLETE</code>)
  herhangi bir uluslararası standarda (ISO 26262, IEC 62304, DO-178C vb.) tam uygunluk
  veya resmi sertifikasyon garantisi <b>vermez</b>. Nihai mühendislik ve kalite onayı
  kullanıcı kuruluşa aittir.</p>
  <h2>3. Kullanım Kuralları</h2>
  <p>Kullanıcılar yalnızca yasal olarak işleme yetkisine sahip oldukları dokümanları
  yüklemeyi ve sistemi kötüye kullanmamayı (otomatik spam kayıt, zararlı arşiv yükleme vb.)
  kabul eder.</p>
</div>""", user=user)
