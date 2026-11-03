"""Rapor üretimi: report.md + report.html (kendi kendine yeter, dış CSS yok)."""

from __future__ import annotations

import html
from pathlib import Path

from .models import Finding, RunManifest

_PRIORITY_LABEL = {"P0": "P0 — release blocker", "P1": "P1 — kritik",
                   "P2": "P2 — önemli", "P3": "P3 — bilgi/ufak"}
# karar durumları renkle birlikte ikon ve metinle de ayırt edilir
_V_ICON = {"HOLD": "⛔", "OK": "✓", "INCOMPLETE": "⚠"}
_V_DESC = {"HOLD": "geçmez", "OK": "geçti",
           "INCOMPLETE": "değerlendirilemedi"}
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
        f"| Koşum kimliği | `{m.run_id}` |",
        f"| Dosya sayısı | {m.target_file_count} |",
        f"| Başlangıç / süre | {m.started_at} / {m.duration_s:.1f} sn |",
        f"| Salt-okunur kanıtı | "
        f"{'✅ hedef değişmedi' if m.target_readonly_verified else '❌ DOĞRULANAMADI'} |",
        f"| Kapı kararı | **{m.verdict}** |",
        f"| Toplam bulgu | {m.findings_total} "
        f"({', '.join(f'{k}: {v}' for k, v in sorted(m.findings_by_priority.items()))}) |",
    ]
    if prof_names:
        lines.append(f"| Profil(ler) | `{prof_names}` |")
    lines += [
        "",
        "## Yönetici özeti",
        "",
        f"> Ajan modu: **{agent_mode}** — bu bölüm "
        f"{'LLM üretimidir ve *Observed* seviyesindedir' if agent_mode == 'llm' else 'şablondur (deterministik)'}.",
        "",
        summary,
        "",
    ]
    if getattr(m, "incomplete_reasons", None):
        lines += [
            "## Değerlendirilemedi — nedenler",
            "",
            "> Kapı kararı **INCOMPLETE**: denetim, kapsam koşulları "
            "sağlanmadan tamamlandı. Bu koşum uygunluk kanıtı olarak "
            "**kullanılamaz**; aşağıdaki koşullar giderilmeden paket "
            "hakkında sonuç çıkarılamaz.",
            "",
        ]
        for r in m.incomplete_reasons:
            lines.append(f"- **[{r['code']}]** {r['message']}")
        lines.append("")
    lines += [
        "## Kontrol sonuçları",
        "",
        "| Check | Ad | Durum | Bulgu | Süre |",
        "|---|---|---|---|---|",
    ]
    for c in m.checks:
        status = _STATUS_LABEL.get(c["status"], c["status"])
        err = f" — {c['error']}" if c["error"] else ""
        lines.append(f"| {c['check_id']} | {c['check_name']} | {status}{err} "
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
body{font-family:'Segoe UI',system-ui,sans-serif;margin:0;padding:24px;
color:var(--foreground,#1a1a2e);background:var(--card,#fafafa);}
h1{font-size:1.4rem;margin:0 0 4px;} h2{font-size:1.1rem;margin-top:28px;
border-bottom:2px solid var(--accent,#4a6fa5);padding-bottom:4px;}
table{border-collapse:collapse;width:100%;margin:8px 0;font-size:.9rem;}
th,td{border:1px solid var(--border,#ccc);padding:6px 10px;text-align:left;vertical-align:top;}
th{background:var(--accent,#4a6fa5);color:#fff;font-weight:600;}
.meta td:first-child{width:180px;background:#f0f2f8;}
.badge{display:inline-block;padding:2px 8px;border-radius:10px;font-size:.75rem;
font-weight:700;color:#fff;}
.P0{background:#c0392b;}.P1{background:#d35400;}.P2{background:#b7950b;}.P3{background:#7f8c8d;}
.ok{color:#1e8449;font-weight:700;}.fail{color:#c0392b;font-weight:700;}
.warn{color:#b7950b;font-weight:700;}.skip{color:#7f8c8d;font-weight:700;}
.verdict-HOLD{background:#c0392b;color:#fff;padding:6px 14px;border-radius:6px;
font-weight:700;display:inline-block;margin:6px 0;}
.verdict-OK{background:#1e8449;color:#fff;padding:6px 14px;border-radius:6px;
font-weight:700;display:inline-block;margin:6px 0;}
.verdict-INCOMPLETE{background:#8a6a00;color:#fff;padding:6px 14px;border-radius:6px;
font-weight:700;display:inline-block;margin:6px 0;}
.incomplete-box{border:1px solid #8a6a00;background:#fdf6e3;padding:8px 14px;
margin:10px 0;border-radius:6px;}
.incomplete-box ul{margin:6px 0 2px 0;}
.finding{border-left:4px solid var(--accent,#4a6fa5);padding:8px 12px;margin:10px 0;
background:var(--background,#fff);box-shadow:0 1px 2px rgba(0,0,0,.06);}
.finding .ev{color:var(--muted-foreground,#666);font-size:.85rem;margin-top:4px;}
code{background:#eef;padding:1px 4px;border-radius:3px;font-size:.85rem;}
blockquote{border-left:4px solid var(--accent,#4a6fa5);margin:8px 0;padding:4px 14px;
background:var(--background,#fff);}
footer{margin-top:32px;color:var(--muted-foreground,#888);font-size:.8rem;}
"""


def _html(m: RunManifest, findings: list[Finding],
          summary: str, agent_mode: str,
          profile_context: dict | None = None) -> str:
    e = html.escape
    target_display = getattr(m, "target_label", None) or m.target_path
    incomplete_html = ""
    if getattr(m, "incomplete_reasons", None):
        items = "".join(
            f"<li><b>[{e(str(r.get('code')))}]</b> "
            f"{e(str(r.get('message', '')))}</li>"
            for r in m.incomplete_reasons)
        incomplete_html = (
            '<div class="incomplete-box"><b>Değerlendirilemedi — nedenler.'
            "</b> Denetim kapsam koşulları sağlanmadan tamamlandı; bu "
            "koşum uygunluk kanıtı olarak kullanılamaz."
            f"<ul>{items}</ul></div>")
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
        f"<tr><td><b>{e(c['check_id'])}</b></td><td>{e(c['check_name'])}</td>"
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
        fblocks.append(f"<h2><span class='badge {p}'>{e(_PRIORITY_LABEL[p])}</span>"
                       f" — {len(grouped[p])} bulgu</h2>")
        for f in grouped[p]:
            loc = f"<code>{e(f.file)}:{f.line}</code> " if f.file else ""
            ev = f"<div class='ev'>Kanıt: {e(f.evidence)}</div>" if f.evidence else ""
            rem = f"<div class='ev'>Öneri: {e(f.remedy)}</div>" if f.remedy else ""
            owners = _finding_owners(profile_context,
                                     getattr(f, "finding_id", None))
            prof_html = ""
            if owners == []:
                prof_html = ("<div class='ev prof'>İlişkili profil: "
                             "yok — profil-bağımsız motor kuralı</div>")
            elif owners:
                prof_html = (f"<div class='ev prof'>İlişkili profil: "
                             f"<b>{e(', '.join(owners))}</b></div>")
            fblocks.append(
                f"<div class='finding'><b>[{e(f.check_id)} · {e(f.severity)} · Verified]</b> "
                f"{loc}{e(f.message)}{ev}{rem}{prof_html}</div>")
    lims = "".join(f"<li>{e(x)}</li>" for x in m.known_limitations)
    return f"""<!DOCTYPE html>
<html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Kanıtİzi Denetim Raporu — {e(target_display)}</title>
<style>{_HTML_CSS}</style></head><body>
<h1>Kanıtİzi Denetim Raporu</h1>
{f'<p>Hazırlayan: <b>{e(m.brand)}</b> (white-label)</p>' if getattr(m,'brand','') else ''}
<p><code>{e(m.run_id)}</code> · araç v{e(m.tool_version)}</p>
<div class="verdict-{e(m.verdict)}">KAPI KARARI: {_V_ICON.get(m.verdict, '')} {e(m.verdict)} — {e(_V_DESC.get(m.verdict, 'denetim tamamlandı'))}</div>
{incomplete_html}
<table class="meta"><tbody>{rows_meta}</tbody></table>
<h2>Yönetici özeti <small>(ajan modu: {e(agent_mode)} —
{'LLM, <i>Observed</i>' if agent_mode=='llm' else 'şablon, deterministik'})</small></h2>
<blockquote>{e(summary).replace(chr(10), '<br>')}</blockquote>
<h2>Kontrol sonuçları</h2>
<table><tr><th>Check</th><th>Ad</th><th>Durum</th><th>Bulgu</th><th>Süre</th></tr>
{check_rows}</table>
<p style="font-size:.85rem;color:var(--muted-foreground,#666)">{e(_STATUS_LEGEND.replace('_', ''))}</p>
{scope_html}
{''.join(fblocks)}
{_draft_html(m, e)}
{_comp_html(m, e)}
<h2>İddia seviyeleri</h2>
<p>Tüm check bulguları <b>Verified</b> (deterministik, tekrarlanabilir).
Yönetici özeti {'<b>Observed</b>' if agent_mode=='llm' else 'şablon'}.
Bu rapor <b>Accepted</b> iddiası içermez.</p>
<h2>Bilinen sınırlamalar</h2><ul>{lims}</ul>
<footer>Kanıt dosyaları: findings.jsonl · run_manifest.json ·
hedef hash öncesi/sonrası manifest içinde.</footer>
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
