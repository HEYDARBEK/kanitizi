"""Rapor üretimi: report.md + report.html (kendi kendine yeter, dış CSS yok)."""

from __future__ import annotations

import html
from pathlib import Path

from .models import Finding, RunManifest

_PRIORITY_LABEL = {"P0": "P0 — Kritik Engelleyici",
                   "P1": "P1 — Yüksek Öncelikli Hata",
                   "P2": "P2 — Orta Öncelikli Uyarı",
                   "P3": "P3 — Bilgi / İyileştirme"}
# karar durumları renkle birlikte ikon ve metinle de ayırt edilir
_V_ICON = {"HOLD": "⛔", "OK": "✓", "INCOMPLETE": "⚠"}
_V_DESC = {"HOLD": "Yayın Öncesi Kritik Eksikler Var",
           "OK": "Kritik Eksik Bulunmadı",
           "INCOMPLETE": "Değerlendirilemedi (Kapsam Eksik)"}

# v4.4.2 — müşteri yüzeyinde kontrol adları Türkçe görünür; ham İngilizce
# adlar manifest/JSON'da (check_name) aynen korunur, motor değişmez
_CHECK_TR = {
    "yaml_parse_contract": "YAML sözleşme denetimi",
    "schema_validate": "Şema doğrulama",
    "xref_docs_closure": "Çapraz başvuru kapanışı",
    "link_check": "Bağlantı denetimi",
    "traceability_closure": "İzlenebilirlik kapanışı",
    "id_uniqueness": "Kimlik benzersizliği",
    "header_meta": "Üstbilgi ve meta kontrol",
}

# INCOMPLETE gerekçe kodları → müşteri başlığı + sonraki adım önerisi
_REASON_TR = {
    "profile_not_applicable": "Profil uyuşmazlığı",
    "missing_link_column": "Eksik iz kolonu",
    "check_error": "Teknik hata",
}
_NEXT_STEP = {
    "profile_not_applicable":
        "Seçilen profil paketteki gereksinimlerle eşleşmedi. Doğru profili "
        "seçerek denetimi yeniden çalıştırın.",
    "missing_link_column":
        "Profilin zorunlu kıldığı iz kolonu kayıt defterinde yok. Bu kolonu "
        "kayıt defterine ekleyip denetimi yeniden çalıştırın.",
    "check_error":
        "Bir kontrol teknik hatayla karşılaştı. Sorun giderildikten sonra "
        "denetimi yeniden çalıştırın.",
}
_ORDER = ["P0", "P1", "P2", "P3"]
_STATUS_LABEL = {"pass": "✅ geçti", "warn": "⚠️ uyarı", "fail": "❌ bulgu",
                 "error": "💥 kontrol hatası", "skipped": "⏭️ atlandı"}
_STATUS_CLASS = {"pass": "ok", "warn": "warn", "fail": "fail",
                 "error": "fail", "skipped": "skip"}
_STATUS_LEGEND = ("_Durum gösterimi: ✅ geçti (bulgu yok) · ⚠️ uyarı (yalnız "
                  "uyarı/bilgi bulgusu) · ❌ bulgu (en az bir hata bulgusu) · "
                  "💥 kontrol hatası (check çöktü, koşum sürdü) · ⏭️ atlandı "
                  "(bu koşumda seçilmedi). Kapı kararı: HOLD = P0/P1 bulgu "
                  "var; INCOMPLETE = denetim kapsam koşulları sağlanmadan "
                  "tamamlanamadı; OK = yok._")


def _group(findings: list[Finding]) -> dict[str, list[Finding]]:
    out: dict[str, list[Finding]] = {p: [] for p in _ORDER}
    for f in findings:
        out.setdefault(getattr(f, "priority", "P3"), []).append(f)
    return out


def write_reports(out_dir: Path, manifest: RunManifest,
                  findings: list[Finding], summary_text: str,
                  agent_mode: str,
                  profile_context: dict | None = None) -> tuple[Path, Path]:
    """Raporları yazar.

    profile_context (opsiyonel, v4.3.2): bulgu→profil atfı ve profil
    kapsamı zenginleştirmesi. None verilirse çıktı önceki sürümlerle
    birebir aynıdır (geriye dönük uyum). Yapı:
      {"profiles": [{name, standards_line, prefixes, required_fields}],
       "finding_profiles": {finding_id: [profil adları] | []}}
    ([] = profil-bağımsız motor kuralı.)
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    md = _markdown(manifest, findings, summary_text, agent_mode,
                   profile_context)
    p_md = out_dir / "report.md"
    p_md.write_text(md, encoding="utf-8")
    p_html = out_dir / "report.html"
    p_html.write_text(_html(manifest, findings, summary_text, agent_mode,
                            profile_context),
                      encoding="utf-8")
    return p_md, p_html


def _profile_rows(profile_context: dict | None) -> list[dict]:
    return (profile_context or {}).get("profiles") or []


def _finding_owners(profile_context: dict | None, finding_id) \
        -> list[str] | None:
    if not profile_context:
        return None
    return profile_context.get("finding_profiles", {}).get(finding_id,
                                                           "skip")


def _md_scope_section(profile_context: dict | None) -> list[str]:
    """'Denetim kapsamı ve sınırlar' bölümü (yalnız profil bağlamı varsa)."""
    rows = _profile_rows(profile_context)
    if not rows:
        return []
    lines = [
        "## Denetim kapsamı ve sınırlar",
        "",
        "| Profil | Standart künyesi | Kimlik kalıpları | Zorunlu iz alanları |",
        "|---|---|---|---|",
    ]
    for p in rows:
        lines.append(
            f"| `{p['name']}` | {p.get('standards_line') or '—'} | "
            f"{', '.join(p['prefixes'])} | "
            f"{', '.join(p['required_fields'])} |")
    lines += [
        "",
        "> Bu koşum **yapısal izlenebilirlik denetimidir**; seçilen "
        "standartların tamamına uygunluk değerlendirmesi değildir. "
        "Profiller standart metnini içermez; sektörün ortak gereksinim "
        "kimlik kalıpları ve iz alan beklentileriyle çalışır. Bulgular "
        "deterministik kurallarla (**Verified**) üretilmiştir.",
        "",
    ]
    return lines


def _markdown(m: RunManifest, findings: list[Finding],
              summary: str, agent_mode: str,
              profile_context: dict | None = None) -> str:
    target_display = getattr(m, "target_label", None) or m.target_path
    lines = [
        f"# Kanıtİzi Denetim Raporu — {target_display}",
        "",
    ]
    if getattr(m, "brand", ""):
        lines += [f"> Hazırlayan: **{m.brand}** (white-label)", ""]
    prof_rows = _profile_rows(profile_context)
    prof_names = " + ".join(p["name"] for p in prof_rows) if prof_rows else ""
    lines += [
        "| Alan | Değer |",
        "|---|---|",
        f"| Hedef | `{target_display}` |",
    ]
    if prof_names:
        lines.append(f"| Profil(ler) | `{prof_names}` |")
    lines += [
        f"| Kapı kararı | **{m.verdict}** |",
        f"| Toplam bulgu | {m.findings_total} "
        f"({', '.join(f'{k}: {v}' for k, v in sorted(m.findings_by_priority.items()))}) |",
        f"| Dosya sayısı | {m.target_file_count} |",
        f"| Başlangıç / süre | {m.started_at} / {m.duration_s:.1f} sn |",
        f"| Salt-okunur kanıtı | "
        f"{'✅ hedef değişmedi' if m.target_readonly_verified else '❌ DOĞRULANAMADI'} |",
        "",
        f"<small>Teknik referans — koşum: `{m.run_id}` · "
        f"araç sürümü: v{m.tool_version}</small>",
        "",
    ]
    lines += [
        "",
        "## Yönetici özeti",
        "",
        summary,
        "",
    ]
    if getattr(m, "incomplete_reasons", None):
        if m.verdict == "HOLD":
            lines += [
                "## Kapsam uyarıları", "",
                "> Kapı kararı **HOLD** olduğu için P0/P1 bulguları önceliklidir. "
                "Aşağıdaki kapsam koşulları ayrıca giderilmelidir; bu koşum "
                "tamamlanmış bir uygunluk kanıtı olarak kullanılamaz.", "",
            ]
        else:
            lines += [
                "## Değerlendirilemedi — nedenler", "",
                "> Kapı kararı **INCOMPLETE**: denetim, kapsam koşulları "
                "sağlanmadan tamamlandı. Bu koşum uygunluk kanıtı olarak "
                "**kullanılamaz**; aşağıdaki koşullar giderilmeden paket "
                "hakkında sonuç çıkarılamaz.", "",
            ]
        for r in m.incomplete_reasons:
            baslik = _REASON_TR.get(r["code"], r["code"])
            lines.append(f"- **{baslik}:** {r['message']}")
        kodlar = [r["code"] for r in m.incomplete_reasons]
        oneri = next((_NEXT_STEP[k] for k in kodlar if k in _NEXT_STEP),
                     None)
        if oneri:
            lines += ["", f"**Sonraki adım:** {oneri}"]
        lines.append("")
    lines += [
        "## Kontrol sonuçları",
        "",
        "| Kod | Kontrol | Durum | Bulgu | Süre |",
        "|---|---|---|---|---|",
    ]
    for c in m.checks:
        status = _STATUS_LABEL.get(c["status"], c["status"])
        err = f" — {c['error']}" if c["error"] else ""
        ad = _CHECK_TR.get(c["check_name"], c["check_name"])
        lines.append(f"| {c['check_id']} | {ad} | {status}{err} "
                     f"| {c['finding_count']} | {c['duration_s']} sn |")
    lines += ["", _STATUS_LEGEND, "", "## Bulgular", ""]
    grouped = _group(findings)
    for p in _ORDER:
        if not grouped.get(p):
            continue
        lines.append(f"### {_PRIORITY_LABEL[p]} ({len(grouped[p])})")
        lines.append("")
        for f in grouped[p]:
            loc = f"`{f.file}:{f.line}` " if f.file else ""
            owners = _finding_owners(profile_context,
                                     getattr(f, "finding_id", None))
            prof_tag = ""
            if owners == []:
                prof_tag = " · _profil-bağımsız kontrol_"
            elif owners:
                prof_tag = f" · _profil: {', '.join(owners)}_"
            lines.append(f"- **[{f.check_id} · {f.severity} · Verified] {loc}{f.message}**{prof_tag}")
            if f.evidence:
                lines.append(f"  - Kanıt: {f.evidence}")
            if f.remedy:
                lines.append(f"  - Öneri: {f.remedy}")
        lines.append("")
    lines += _md_scope_section(profile_context)
    draft = getattr(m, "registry_draft", None)
    if draft:
        by_prefix = ", ".join(f"{p}: {n}" for p, n in
                              sorted(draft.get("by_prefix", {}).items()))
        lines += [
            "## Kayıt taslağı — insan onayı bekler",
            "",
            f"- Dosya: `{draft.get('path', 'registry-draft.yaml')}`",
            f"- Eksik gereksinim: {draft.get('missing_total', '?')} ({by_prefix})",
            f"- {draft.get('approval', '')}",
            "- Araç hedef pakete hiçbir koşulda yazmaz; taslağın registry'ye "
            "uygulanması kayıtlı bir insan onayı ile elle yapılır.",
        ]
        if draft.get("c5_auto_added"):
            lines.append("- Not: --draft-registry bu koşumda C5'i otomatik "
                         "ekledi (kapanış hesabı için); taslak, raporun C5 "
                         "bulgularıyla tutarlıdır.")
        lines.append("")
    comp = getattr(m, "comparison", None)
    if comp:
        lines += [
            f"## Önceki koşumla karşılaştırma (`{comp['compared_run']}`)",
            "",
            f"**+{comp['new_count']} yeni · -{comp['resolved_count']} çözülen · "
            f"{comp['unchanged_count']} değişmeyen**",
            "",
        ]
        if comp.get("new"):
            lines += ["Yeni bulgular:"] + \
                     [f"- ➕ {t[:160]}" for t in comp["new"]] + [""]
        if comp.get("resolved"):
            lines += ["Çözülen bulgular:"] + \
                     [f"- ✅ {t[:160]}" for t in comp["resolved"]] + [""]
    lines += [
        "## İddia seviyeleri",
        "",
        "- Tüm check bulguları **Verified**: deterministik üretilmiştir ve aynı "
        "girdiyle tekrarlanabilir.",
        "- Yönetici özeti " + ("**Observed**" if agent_mode == "llm"
                               else "şablon (deterministik)") + ".",
        "- Bu rapor **Accepted** iddiası içermez; kabul, sahip onayı ve release "
        "kapısı gerektirir.",
        "",
        "## Bilinen sınırlamalar",
        "",
    ]
    lines += [f"- {lim}" for lim in m.known_limitations]
    lines += [
        "",
        "## Kanıt dosyaları",
        "",
        "- `findings.jsonl` — makine-okunur bulgu kayıtları",
        "- `run_manifest.json` — koşum manifestı (hedef özetleri dahil)",
    ]
    return "\n".join(lines) + "\n"


_HTML_CSS = """
*{box-sizing:border-box}
body{font-family:'Segoe UI',system-ui,-apple-system,sans-serif;margin:0;padding:28px 20px 56px;
color:#16232e;background:#f2f6f7;line-height:1.55;font-size:14.5px;}
.report-wrap{max-width:980px;margin:0 auto;}
.report-hero{background:linear-gradient(135deg,#0f293a 0%,#163c52 100%);color:#fff;
border-radius:16px;padding:28px 32px;box-shadow:0 12px 32px rgba(15,41,58,.16);margin-bottom:20px;}
.hero-top{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;flex-wrap:wrap;}
.hero-kicker{font-size:.75rem;text-transform:uppercase;letter-spacing:.8px;color:#7de3d4;font-weight:700;margin-bottom:6px;}
.report-hero h1{font-size:1.65rem;margin:0 0 6px;letter-spacing:-.02em;color:#fff;}
.hero-sub{color:#c9dde6;font-size:.92rem;margin:0;}
.brand-pill{background:rgba(255,255,255,.12);border:1px solid rgba(255,255,255,.24);
color:#fff;padding:6px 12px;border-radius:999px;font-size:.82rem;font-weight:600;}
.verdict-HOLD{background:#c0392b;color:#fff;padding:8px 16px;border-radius:999px;
font-weight:700;display:inline-flex;align-items:center;gap:6px;margin-top:16px;font-size:.9rem;
box-shadow:0 4px 12px rgba(192,57,43,.35);}
.verdict-OK{background:#1e8449;color:#fff;padding:8px 16px;border-radius:999px;
font-weight:700;display:inline-flex;align-items:center;gap:6px;margin-top:16px;font-size:.9rem;
box-shadow:0 4px 12px rgba(30,132,73,.35);}
.verdict-INCOMPLETE{background:#8a6a00;color:#fff;padding:8px 16px;border-radius:999px;
font-weight:700;display:inline-flex;align-items:center;gap:6px;margin-top:16px;font-size:.9rem;}
.kpi-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin:0 0 20px;}
.kpi{background:#fff;border:1px solid #dbe5e8;border-radius:12px;padding:16px 18px;
box-shadow:0 4px 14px rgba(15,41,58,.05);}
.kpi-lbl{font-size:.76rem;text-transform:uppercase;letter-spacing:.4px;color:#5c6b78;font-weight:700;}
.kpi-val{font-size:1.55rem;font-weight:800;color:#0f293a;margin:4px 0 2px;letter-spacing:-.02em;}
.kpi-sub{font-size:.8rem;color:#5c6b78;}
.kpi-crit{border-top:4px solid #c0392b;}.kpi-crit .kpi-val{color:#c0392b;}
.kpi-ok{border-top:4px solid #1e8449;}.kpi-ok .kpi-val{color:#1e8449;}
.kpi-warn{border-top:4px solid #8a6a00;}
.kpi-info{border-top:4px solid #0e9384;}
.section-card{background:#fff;border:1px solid #dbe5e8;border-radius:14px;padding:22px 24px;
margin:18px 0;box-shadow:0 4px 16px rgba(15,41,58,.05);}
h2{font-size:1.12rem;margin:0 0 14px;color:#0f293a;display:flex;align-items:center;gap:8px;
border-bottom:1px solid #e6eef0;padding-bottom:10px;}
table{border-collapse:separate;border-spacing:0;width:100%;margin:6px 0;font-size:.88rem;
border:1px solid #e2eaec;border-radius:10px;overflow:hidden;}
th,td{padding:10px 12px;text-align:left;vertical-align:top;border-bottom:1px solid #ebf0f2;}
tr:last-child td{border-bottom:0;}
th{background:#f1f6f7;color:#3b525c;font-weight:700;font-size:.78rem;text-transform:uppercase;letter-spacing:.35px;}
.meta td:first-child{width:210px;background:#f7fafb;font-weight:600;color:#3b525c;}
.badge{display:inline-block;padding:3px 10px;border-radius:999px;font-size:.75rem;
font-weight:700;color:#fff;letter-spacing:.15px;}
.P0{background:#a93226;}.P1{background:#b34700;}.P2{background:#8a6a00;}.P3{background:#5c6b78;}
.ok{color:#1e8449;font-weight:700;}.fail{color:#c0392b;font-weight:700;}
.warn{color:#8a6a00;font-weight:700;}.skip{color:#5c6b78;font-weight:700;}
.incomplete-box{border:1px solid #e5c66b;border-left:5px solid #8a6a00;background:#fffbf0;
padding:14px 18px;margin:0 0 18px;border-radius:10px;}
.incomplete-box ul{margin:8px 0 4px;padding-left:20px;}
.finding{border:1px solid #e2eaec;border-left:5px solid #0e9384;border-radius:10px;
padding:14px 16px;margin:12px 0;background:#fff;box-shadow:0 2px 8px rgba(15,41,58,.04);}
.finding-P0{border-left-color:#a93226;}.finding-P1{border-left-color:#b34700;}
.finding-P2{border-left-color:#8a6a00;}.finding-P3{border-left-color:#5c6b78;}
.f-top{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px;}
.f-check{font-size:.8rem;font-weight:700;color:#0f293a;background:#eaf4f3;padding:2px 8px;border-radius:6px;}
.f-msg{font-size:.96rem;font-weight:600;color:#16232e;margin:4px 0 8px;}
.finding .ev{color:#4a5c68;font-size:.85rem;margin-top:6px;background:#f7fafb;
padding:8px 10px;border-radius:6px;border:1px solid #e8eff1;}
.finding .rem{color:#0d5249;font-size:.85rem;margin-top:6px;background:#eefaf7;
padding:8px 10px;border-radius:6px;border:1px solid #cdebe5;}
code{background:#eef4f6;color:#0e5c53;padding:2px 6px;border-radius:5px;font-size:.83rem;font-family:Consolas,monospace;}
blockquote{border-left:4px solid #0e9384;margin:8px 0;padding:12px 16px;
background:#f6fbfa;border-radius:0 10px 10px 0;color:#1f333f;}
.tech-ref{color:#6a7b87;font-size:.8rem;margin:10px 0 0;}
footer{margin-top:26px;color:#6a7b87;font-size:.8rem;text-align:center;
border-top:1px solid #dce6e9;padding-top:14px;}
@media(max-width:760px){.kpi-grid{grid-template-columns:repeat(2,1fr)}.report-hero{padding:20px}}
@media print{
  body{background:#fff;padding:0;color:#000;font-size:10pt;}
  .report-hero{box-shadow:none;-webkit-print-color-adjust:exact;print-color-adjust:exact;}
  .section-card,.kpi,.finding,blockquote,.incomplete-box{break-inside:avoid;box-shadow:none;}
  table{page-break-inside:auto;} tr{page-break-inside:avoid;}
  a{color:#000;text-decoration:none;}
}
"""


def _html(m: RunManifest, findings: list[Finding],
          summary: str, agent_mode: str,
          profile_context: dict | None = None) -> str:
    e = html.escape
    target_display = getattr(m, "target_label", None) or m.target_path
    incomplete_html = ""
    if getattr(m, "incomplete_reasons", None):
        items = "".join(
            f"<li><b>{e(_REASON_TR.get(str(r.get('code') or ''), str(r.get('code') or '?')))}:</b> "
            f"{e(str(r.get('message', '')))}</li>"
            for r in m.incomplete_reasons)
        kodlar = [str(r.get("code") or "") for r in m.incomplete_reasons]
        oneri = next((_NEXT_STEP[k] for k in kodlar if k in _NEXT_STEP),
                     None)
        oneri_html = (f"<p><b>Sonraki adım:</b> {e(oneri)}</p>"
                      if oneri else "")
        if m.verdict == "HOLD":
            incomplete_html = (
                '<div class="incomplete-box"><b>Kapsam uyarıları.'
                "</b> Kapı kararı <b>HOLD</b> olduğu için P0/P1 bulguları "
                "önceliklidir. Aşağıdaki kapsam koşulları ayrıca giderilmelidir; "
                "bu koşum tamamlanmış bir uygunluk kanıtı olarak kullanılamaz."
                f"<ul>{items}</ul>{oneri_html}</div>")
        else:
            incomplete_html = (
                '<div class="incomplete-box"><b>Değerlendirilemedi — nedenler.'
                "</b> Denetim kapsam koşulları sağlanmadan tamamlandı; bu "
                "koşum uygunluk kanıtı olarak kullanılamaz."
                f"<ul>{items}</ul>{oneri_html}</div>")
    rows_meta = "".join(
        f"<tr><td>{e(k)}</td><td>{e(str(v))}</td></tr>" for k, v in [
            ("Hedef", target_display),
            ("Dosya sayısı", m.target_file_count),
            ("Başlangıç", m.started_at),
            ("Süre (sn)", f"{m.duration_s:.1f}"),
            ("Salt-okunur kanıtı",
             "✅ hedef değişmedi" if m.target_readonly_verified else "❌ DOĞRULANAMADI"),
            ("Toplam bulgu", m.findings_total),
        ])
    prof_rows = _profile_rows(profile_context)
    if prof_rows:
        prof_names = " + ".join(p["name"] for p in prof_rows)
        rows_meta += (f"<tr><td>Profil(ler)</td><td><code>"
                      f"{e(prof_names)}</code></td></tr>")
    scope_html = ""
    if prof_rows:
        scope_rows = "".join(
            f"<tr><td><code>{e(p['name'])}</code></td>"
            f"<td>{e(p.get('standards_line') or '—')}</td>"
            f"<td>{e(', '.join(p['prefixes']))}</td>"
            f"<td>{e(', '.join(p['required_fields']))}</td></tr>"
            for p in prof_rows)
        scope_html = (
            "<h2>Denetim kapsamı ve sınırlar</h2>"
            "<table><tr><th>Profil</th><th>Standart künyesi</th>"
            "<th>Kimlik kalıpları</th><th>Zorunlu iz alanları</th></tr>"
            f"{scope_rows}</table>"
            "<blockquote>Bu koşum <b>yapısal izlenebilirlik denetimidir</b>; "
            "seçilen standartların tamamına uygunluk değerlendirmesi "
            "değildir. Profiller standart metnini içermez; sektörün ortak "
            "gereksinim kimlik kalıpları ve iz alan beklentileriyle "
            "çalışır. Bulgular deterministik kurallarla "
            "(<b>Verified</b>) üretilmiştir.</blockquote>")
    check_rows = "".join(
        f"<tr><td><b>{e(c['check_id'])}</b></td><td>{e(_CHECK_TR.get(c['check_name'], c['check_name']))}</td>"
        f"<td class=\"{_STATUS_CLASS.get(c['status'], 'ok')}\">"
        f"{e(_STATUS_LABEL.get(c['status'], c['status']))}"
        + (f" — {e(c.get('error') or '')}" if c.get("error") else "") +
        f"</td><td>{c['finding_count']}</td><td>{c['duration_s']} sn</td></tr>"
        for c in m.checks)
    grouped = _group(findings)
    fblocks = []
    for p in _ORDER:
        if not grouped.get(p):
            continue
        items_html = []
        for f in grouped[p]:
            loc = f"<code>{e(f.file)}:{f.line}</code>" if f.file else ""
            ev = f"<div class='ev'><b>Kanıt:</b> {e(f.evidence)}</div>" if f.evidence else ""
            rem = f"<div class='rem'><b>Nasıl düzeltilir:</b> {e(f.remedy)}</div>" if f.remedy else ""
            owners = _finding_owners(profile_context,
                                     getattr(f, "finding_id", None))
            prof_html = ""
            if owners == []:
                prof_html = ("<div class='tech-ref'>Kapsam: genel yapısal kontrol</div>")
            elif owners:
                prof_html = (f"<div class='tech-ref'>İlişkili profil: "
                             f"<b>{e(', '.join(owners))}</b></div>")
            chk_tr = _CHECK_TR.get(f.check_name, f.check_id)
            items_html.append(
                f"<div class='finding finding-{p}'>"
                f"<div class='f-top'><span class='badge {p}'>{p}</span>"
                f"<span class='f-check'>{e(chk_tr)} ({e(f.check_id)})</span>{loc}</div>"
                f"<div class='f-msg'>{e(f.message)}</div>{ev}{rem}{prof_html}</div>")
        fblocks.append(
            f"<section class='section-card'>"
            f"<h2><span class='badge {p}'>{e(_PRIORITY_LABEL[p])}</span>"
            f" <span>— {len(grouped[p])} bulgu</span></h2>"
            f"{''.join(items_html)}</section>")
    if not fblocks:
        fblocks.append(
            "<section class='section-card'><h2>Bulgular</h2>"
            "<p class='ok'>✓ Seçilen kontrollerde hiçbir eksik veya tutarsızlık bulunmadı.</p>"
            "</section>")
    crit_count = m.findings_by_priority.get("P0", 0) + m.findings_by_priority.get("P1", 0)
    warn_count = m.findings_by_priority.get("P2", 0) + m.findings_by_priority.get("P3", 0)
    brand_badge = (f"<span class='brand-pill'>Hazırlayan: {e(m.brand)}</span>"
                   if getattr(m, "brand", "") else "")
    lims = "".join(f"<li>{e(x)}</li>" for x in m.known_limitations)
    return f"""<!DOCTYPE html>
<html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Kanıtİzi Denetim Raporu — {e(target_display)}</title>
<style>{_HTML_CSS}</style></head><body>
<div class="report-wrap">
<header class="report-hero">
  <div class="hero-top">
    <div>
      <div class="hero-kicker">Kanıtİzi · Deterministik İzlenebilirlik Denetimi</div>
      <h1>Kanıtİzi Denetim Raporu</h1>
      <p class="hero-sub">Paket: <b>{e(target_display)}</b> · Tarih: {e((m.started_at or '')[:19].replace('T', ' '))}</p>
    </div>
    {brand_badge}
  </div>
  <div class="verdict-{e(m.verdict)}">KAPI KARARI: {_V_ICON.get(m.verdict, '')} {e(m.verdict)} — {e(_V_DESC.get(m.verdict, 'denetim tamamlandı'))}</div>
</header>
{incomplete_html}
<div class="kpi-grid">
  <div class="kpi {'kpi-crit' if crit_count else 'kpi-ok'}">
    <div class="kpi-lbl">Kritik Eksikler (P0/P1)</div>
    <div class="kpi-val">{crit_count}</div>
    <div class="kpi-sub">{'Yayın öncesi kapatılmalı' if crit_count else 'Engelleyici bulgu yok'}</div>
  </div>
  <div class="kpi kpi-warn">
    <div class="kpi-lbl">Uyarı &amp; İyileştirme</div>
    <div class="kpi-val">{warn_count}</div>
    <div class="kpi-sub">P2 / P3 düzeyinde kayıt</div>
  </div>
  <div class="kpi kpi-info">
    <div class="kpi-lbl">Denetlenen Dosya</div>
    <div class="kpi-val">{m.target_file_count}</div>
    <div class="kpi-sub">Süre: {m.duration_s:.1f} sn</div>
  </div>
  <div class="kpi {'kpi-ok' if m.target_readonly_verified else 'kpi-crit'}">
    <div class="kpi-lbl">Salt-Okunur Kanıtı</div>
    <div class="kpi-val">{'✓ Tamam' if m.target_readonly_verified else '✕ Hata'}</div>
    <div class="kpi-sub">SHA-256 ile doğrulandı</div>
  </div>
</div>
<section class="section-card">
  <h2>Yönetici özeti</h2>
  <blockquote>{e(summary).replace(chr(10), '<br>')}</blockquote>
  <table class="meta"><tbody>{rows_meta}</tbody></table>
  <p class="tech-ref">Teknik referans — koşum: <code>{e(m.run_id)}</code> · araç sürümü: v{e(m.tool_version)}</p>
</section>
<section class="section-card">
  <h2>Kontrol sonuçları</h2>
  <table><tr><th>Kod</th><th>Kontrol</th><th>Durum</th><th>Bulgu</th><th>Süre</th></tr>
  {check_rows}</table>
  <p class="tech-ref">{e(_STATUS_LEGEND.replace('_', ''))}</p>
</section>
{f"<section class='section-card'>{scope_html}</section>" if scope_html else ""}
{''.join(fblocks)}
{f"<section class='section-card'>{_draft_html(m, e)}</section>" if getattr(m, 'registry_draft', None) else ""}
{f"<section class='section-card'>{_comp_html(m, e)}</section>" if getattr(m, 'comparison', None) else ""}
<section class="section-card">
  <h2>Kapsam ve bilinen sınırlamalar</h2>
  <p>Tüm bulgular <b>deterministik kurallarla</b> üretilmiştir (aynı paketle her zaman aynı sonucu verir;
  harici yapay zekâ kullanılmaz). Bu rapor resmi sertifikasyon yerine geçmez.</p>
  <ul>{lims}</ul>
</section>
<footer>Kanıtİzi Denetim Raporu · Kanıt dosyaları: findings.jsonl · run_manifest.json ·
hedef dosya özetleri (SHA-256) manifest içinde saklanır.</footer>
</div>
</body></html>"""


def _draft_html(m: RunManifest, e) -> str:
    d = getattr(m, "registry_draft", None)
    if not d:
        return ""
    by_prefix = ", ".join(f"{p}: {n}" for p, n in
                          sorted(d.get("by_prefix", {}).items()))
    return (f"<h2>Kayıt taslağı <span class='badge P1'>insan onayı bekler</span></h2>"
            f"<p>Dosya: <code>{e(str(d.get('path', 'registry-draft.yaml')))}</code> · "
            f"eksik gereksinim: <b>{d.get('missing_total', '?')}</b> ({e(by_prefix)})<br>"
            f"{e(str(d.get('approval', '')))} — araç hedef pakete hiçbir koşulda yazmaz; "
            f"uygulama kayıtlı bir insan onayı ile elle yapılır.</p>"
            + ("<p>Not: --draft-registry bu koşumda C5'i otomatik ekledi "
               "(kapanış hesabı için); taslak, raporun C5 bulgularıyla "
               "tutarlıdır.</p>" if d.get("c5_auto_added") else ""))


def _comp_html(m: RunManifest, e) -> str:
    c = getattr(m, "comparison", None)
    if not c:
        return ""
    new_l = "".join(f"<li>➕ {e(t[:160])}</li>" for t in c.get("new", []))
    res_l = "".join(f"<li>✅ {e(t[:160])}</li>" for t in c.get("resolved", []))
    return (f"<h2>Önceki koşumla karşılaştırma (<code>{e(str(c['compared_run']))}</code>)</h2>"
            f"<p><b>+{c['new_count']} yeni · -{c['resolved_count']} çözülen · "
            f"{c['unchanged_count']} değişmeyen</b></p>"
            + (f"<b>Yeni bulgular:</b><ul>{new_l}</ul>" if new_l else "")
            + (f"<b>Çözülen bulgular:</b><ul>{res_l}</ul>" if res_l else ""))


def write_index(out_root) -> "Path | None":
    """Çıktı kökünde tüm koşumları listeleyen index.html üretir."""
    import json as _json
    e = html.escape
    out_root = Path(out_root)
    if not out_root.is_dir():
        return None
    runs = []
    for d in out_root.iterdir():
        mf = d / "run_manifest.json"
        if mf.is_file():
            try:
                runs.append(_json.loads(mf.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                continue
    runs.sort(key=lambda m: m.get("run_id", ""), reverse=True)
    rows = "".join(
        f"<tr><td><a href='{r['run_id']}/report.html'>{e(r['run_id'])}</a></td>"
        f"<td>{e(r.get('started_at', ''))}</td>"
        f"<td>{e(r.get('target_label') or r.get('target_path', ''))}</td>"
        f"<td class='verdict-{e(r.get('verdict', ''))}'>{e(r.get('verdict', ''))}</td>"
        f"<td>{r.get('findings_total', 0)}</td>"
        f"<td>{e(str(r.get('findings_by_priority', {})))}</td>"
        f"<td>{e(r.get('agent_mode', ''))}</td></tr>"
        for r in runs)
    html_page = f"""<!DOCTYPE html>
<html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Kanıtİzi — Koşum Dizini</title>
<style>{_HTML_CSS}</style></head><body>
<h1>Kanıtİzi — Koşum Dizini</h1>
<p>{len(runs)} koşum. Web arayüzü için: <code>python serve.py</code></p>
<table><tr><th>Koşum</th><th>Başlangıç</th><th>Hedef</th>
<th>Karar</th><th>Bulgu</th><th>Dağılım</th><th>Ajan</th></tr>
{rows}</table>
</body></html>"""
    p = out_root / "index.html"
    p.write_text(html_page, encoding="utf-8")
    return p
