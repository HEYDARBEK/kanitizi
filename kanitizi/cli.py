"""Kanıtİzi CLI — tek komutla uçtan uca salt-okunur denetim koşusu.

Akış (D01 §6 işletim modeli):
  keşif → hash öncesi → deterministik check'ler → triaj → (opsiyonel LLM özeti)
  → hash sonrası (read-only kanıtı) → rapor + findings.jsonl + run_manifest.json
run_audit() hem CLI hem serve.py (web arayüzü) tarafından kullanılır.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from . import __version__, TOOL_NAME
from .agent import _template_summary, llm_summary, triage
from .checks import ALL_CHECKS, run_checks
from .discovery import TargetContext
from .hashutil import digest_target
from .models import RunManifest
from .presets import FULL, PARTIAL, PLANNED
from .presets import available as available_presets
from .presets import attribute_message, load_profiles, load_preset
from .presets import catalog as standards_catalog
from .render import write_index, write_reports


def _member_presets(preset_name: str, allow_file_path: bool = True) -> list:
    """Bir preset ifadesinin bileşen profillerini döndürür.

    'a,b' / 'a+b' → [preset a, preset b]; tek isim → [preset]; boş ya da
    'generic' → [generic preset]. Atıf ve kapsam raporlaması bunu kullanır.
    """
    import re as _re
    spec = (preset_name or "generic").strip()
    if "," in spec or "+" in spec:
        parts = [p.strip() for p in _re.split(r"[,+]", spec) if p.strip()]
        return [load_profiles(p, allow_file_path=allow_file_path) for p in parts] if parts \
            else [load_preset(None)]
    return [load_profiles(spec, allow_file_path=allow_file_path)]

KNOWN_LIMITATIONS = [
    "Denetim yapısal ve deterministiktir; doküman içeriğinin anlamsal "
    "(semantik) kalitesi ölçülmez.",
    "Aynı sayfa içi çapalar (#anchor) ve dış (http/https) bağlantılar "
    "kapsam dışıdır.",
    "Word/Excel bulgularındaki satır numaraları paragraf/satır "
    "indeksidir; dosya biçimi gerçek satır numarası taşımaz.",
    "Yönetici özeti LLM ile üretildiyse Observed seviyesindedir; bulgu "
    "kümesi bundan etkilenmez.",
    "LLM özeti etkinse bulgu metinleri (dosya adları ve kanıt satırları "
    "dahil) yapılandırılmış biçimde LLM sağlayıcısına gönderilir; "
    "hassas paketlerde --no-llm kullanın.",
    "Rapor dili Türkçedir.",
]


def evaluability_reasons(ctx, preset, member_presets, results,
                         c5_selected, prefix_override=False):
    """v4.4 — değerlendirilebilirlik gerekçeleri (yanlış OK'nun önlenmesi).

    INCOMPLETE koşulları (HOLD önceliği korunur — P0/P1 bulgu varsa
    karar HOLD'dur, gerekçeler yalnız kaydedilir):
      check_error            — bir kontrol teknik hata ile çalışamadı
      profile_not_applicable — üye profilin gereksinim önekleri pakette
                               hiçbir gereksinimle eşleşmedi
      missing_link_column    — profilin zorunlu kıldığı iz kolonu
                               registry'de hiç yok (kapanış bu alan için
                               doğrulanamaz)

    Salt okuma yapar ve BULGU ÜRETMEZ: bulgu seti v4.3 ile birebir aynı
    kalır (GT/eval ve rapor karşılaştırılabilirliği korunur). Yalnız
    C5 seçili koşumlarda kapsam koşulu değerlendirilir — bilinçli check
    alt kümesi koşan kullanıcı bilinçli kısmi denetim yapmıştır.
    """
    reasons: list[dict] = []
    for r in results:
        if r.status == "error":
            reasons.append({
                "code": "check_error", "check": r.check_id,
                "message": (f"{r.check_id} teknik hata ile "
                            f"çalıştırılamadı: {r.error}")})
    if not c5_selected:
        return reasons
    from .checks.c5_traceability import coverage
    schemes, _required, _covered, reg, _errors = coverage(ctx, preset)
    scheme_prefixes = set(schemes)
    if prefix_override:
        targets = [(preset.name, preset.requirement_prefixes)]
    else:
        targets = [(p.name, p.requirement_prefixes)
                   for p in member_presets]
    for name, prefixes in targets:
        if not (set(prefixes) & scheme_prefixes):
            reasons.append({
                "code": "profile_not_applicable", "profile": name,
                "message": (f"profil {name} gereksinim önekleri "
                            f"({', '.join(prefixes)}) pakette hiçbir "
                            f"gereksinimle eşleşmedi — paket bu profil "
                            f"için değerlendirilemedi (yanlış profil "
                            f"seçimi olabilir)")})
    if reg is not None and not reg.error and reg.entries:
        for fieldname in preset.required_link_fields:
            if fieldname in reg.fields_present:
                continue
            owners = [p.name for p in member_presets
                      if fieldname in p.required_link_fields] \
                or [preset.name]
            reasons.append({
                "code": "missing_link_column", "field": fieldname,
                "profiles": owners,
                "message": (f"zorunlu iz kolonu '{fieldname}' registry'de "
                            f"yok — bu alan için kapanış doğrulanamadı "
                            f"(zorunlu kılan: {', '.join(owners)})")})
    return reasons


def run_audit(target: str, out: str = "output", checks: list[str] | None = None,
              no_llm: bool = False, preset_name: str = "generic",
              req_prefixes: str | None = None, quiet: bool = False,
              draft_registry: bool = False, compare: str | None = None,
              brand: str = "", target_label: str = "",
              allow_file_preset: bool = True) -> dict:
    """Bir denetim koşumu yürütür ve sonuç özeti döner.

    Dönen sözlük: run_id, out_dir, manifest (RunManifest), findings.
    Hedef pakete asla yazılmaz; tüm çıktı out/<run_id>/ altındadır.
    draft_registry: eksik gereksinimler için T1 onaylı kayıt taslağı
    üretir (yalnız çıktı klasörüne). compare: önceki koşum kimliği —
    yeni/çözülen bulgu farkı raporlanır. brand: white-label etiketi.
    """
    t_start = time.perf_counter()
    started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" \
        + uuid.uuid4().hex[:6]

    preset = load_profiles(preset_name, allow_file_path=allow_file_preset)
    if req_prefixes:
        preset.requirement_prefixes = [p.strip().upper()
                                       for p in req_prefixes.split(",") if p.strip()]

    ctx = TargetContext(target, preset)

    # read-only kanıtı: koşum öncesi hedef özeti
    digest_before, file_count = digest_target(ctx.root)
    out_root = Path(out)
    if out_root.resolve().is_relative_to(ctx.root):
        raise ValueError("çıktı klasörü hedef paketin içinde olamaz")

    selected = checks
    if selected:
        unknown = [c for c in selected if c not in ALL_CHECKS]
        if unknown:
            raise ValueError(f"bilinmeyen check: {unknown}")

    # --draft-registry C5 kapanış hesabına dayanır: C5 seçilmemişse
    # otomatik eklenir ki taslak, aynı raporda görünen C5 bulgularıyla
    # her zaman tutarlı olsun (kullanıcı karışıklığı önlenir).
    c5_auto_added = False
    if draft_registry and selected and "C5" not in selected:
        selected = [*selected, "C5"]
        c5_auto_added = True

    results = run_checks(ctx, selected)
    findings = triage([f for r in results for f in r.findings])
    for i, f in enumerate(findings, 1):
        f.finding_id = f"F-{i:04d}"

    by_priority: dict[str, int] = {}
    for f in findings:
        by_priority[f.priority] = by_priority.get(f.priority, 0) + 1

    # v4.4 — değerlendirilebilirlik: sessiz geçişler OK üretemez.
    member_presets = _member_presets(preset_name, allow_file_path=allow_file_preset)
    c5_selected = not selected or "C5" in selected
    reasons = evaluability_reasons(ctx, preset, member_presets, results,
                                   c5_selected,
                                   prefix_override=bool(req_prefixes))
    verdict = "HOLD" if (by_priority.get("P0", 0) or by_priority.get("P1", 0)) \
        else ("INCOMPLETE" if reasons else "OK")

    # ajan katmanı (opsiyonel LLM) — check sonuçlarını asla değiştirmez
    summary_text, llm_info = (None, None)
    if not no_llm:
        summary_text, llm_info = llm_summary(findings, {
            "target_file_count": file_count,
            "verdict": verdict,
            "incomplete_reasons": reasons,
            "run_id": run_id,
            "preset": preset.name,
        })
    agent_mode = ("llm" if llm_info and llm_info.get("model")
                  else "fallback" if llm_info else "disabled")
    if summary_text is None:
        summary_text = _template_summary(findings, {
            "target_file_count": file_count, "verdict": verdict,
            "incomplete_reasons": reasons, "preset": preset.name})

    # read-only kanıtı: koşum sonrası hedef özeti
    digest_after, _ = digest_target(ctx.root)
    readonly_ok = digest_after == digest_before

    out_dir = out_root / run_id
    out_dir.mkdir(parents=True, exist_ok=True)

    # v2 — kayıt taslağı (T1: yalnız çıktıya; hedefe asla)
    draft_info = None
    if draft_registry:
        from .draft import build_draft
        draft_result = build_draft(ctx, preset, run_id)
        if draft_result:
            draft_text, draft_info = draft_result
            (out_dir / "registry-draft.yaml").write_text(
                draft_text, encoding="utf-8")
            # Gizlilik: rapor/manifest yalnız dosya adını taşır (sunucu yolu
            # sızmaz); mutlak yol konsol çıktısında verilir.
            draft_info = {**draft_info, "c5_auto_added": c5_auto_added,
                          "path": "registry-draft.yaml"}

    # v2 — önceki koşumla karşılaştırma (yeni/çözülen bulgular)
    comparison = None
    if compare:
        prev_dir = out_root / compare
        prev_file = prev_dir / "findings.jsonl"
        if not prev_file.is_file():
            raise ValueError(f"karşılaştırma koşumu bulunamadı: {compare}")
        prev_keys = {json.loads(line)["check_id"] + "|" +
                     json.loads(line)["message"]
                     for line in prev_file.read_text(
                         encoding="utf-8").splitlines() if line.strip()}
        cur_keys = {f.check_id + "|" + f.message for f in findings}
        new_items = sorted(k.split("|", 1)[1]
                           for k in cur_keys - prev_keys)[:20]
        resolved_items = sorted(k.split("|", 1)[1]
                                for k in prev_keys - cur_keys)[:20]
        comparison = {
            "compared_run": compare,
            "new_count": len(cur_keys - prev_keys),
            "resolved_count": len(prev_keys - cur_keys),
            "unchanged_count": len(cur_keys & prev_keys),
            "new": new_items,
            "resolved": resolved_items,
        }

    with open(out_dir / "findings.jsonl", "w", encoding="utf-8") as fh:
        for f in findings:
            fh.write(json.dumps(f.to_dict(), ensure_ascii=False) + "\n")

    finished_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    manifest = RunManifest(
        run_id=run_id, tool=TOOL_NAME, tool_version=__version__,
        started_at=started_at, finished_at=finished_at,
        target_path=ctx.root.name,  # yalnız dizin adı — mutlak yerel yol
                                   # müşteri raporlarına/manifestine sızmaz
        target_file_count=file_count,
        target_digest_before=digest_before, target_digest_after=digest_after,
        target_readonly_verified=readonly_ok,
        checks=[r.to_dict() for r in results],
        findings_total=len(findings), findings_by_priority=by_priority,
        verdict=verdict, incomplete_reasons=reasons,
        agent_mode=agent_mode, llm=llm_info,
        duration_s=time.perf_counter() - t_start,
        known_limitations=KNOWN_LIMITATIONS,
        claim_levels_note=("Check bulguları Verified (deterministik, tekrarlanabilir); "
                           "LLM özeti Observed; Accepted iddiası üretilmez."),
        preset=preset.name,
        target_label=target_label or None,
        registry_draft=draft_info,
        comparison=comparison,
        brand=brand,
    )
    manifest.write(out_dir / "run_manifest.json")

    # ---- bulgu → profil atfı (S4): her bulgunun hangi seçili profil(ler)
    # kuralından kaynaklandığı rapora yazılır. Motor (C1–C7) değişmez;
    # atıf, bulgu mesajları ile profil kuralları eşleştirilerek hesaplanır.
    # (member_presets yukarıda, değerlendirilebilirlik hesabında
    # hesaplandı ve burada yeniden kullanılır.)
    finding_profiles: dict[str, list[str]] = {}
    for f in findings:
        fid = getattr(f, "finding_id", None)
        if not fid:
            continue
        owners = attribute_message(f.check_id, f.message, member_presets)
        if owners is None:
            continue          # atıf hesaplanamadı — raporda gösterilmez
        finding_profiles[fid] = owners
    # 'generic' tek başına: standart bağlamı yok — rapor önceki
    # sürümlerle birebir aynı kalır (geriye dönük uyum).
    if len(member_presets) == 1 and member_presets[0].name == "generic":
        profile_context = None
    else:
        profile_context = {
            "profiles": [
                {"name": p.name,
                 "standards_line": p.standards_line(),
                 "prefixes": p.requirement_prefixes,
                 "required_fields": p.required_link_fields}
                for p in member_presets],
            "finding_profiles": finding_profiles,
        }
    p_md, p_html = write_reports(out_dir, manifest, findings,
                                 summary_text, agent_mode,
                                 profile_context=profile_context)
    write_index(out_root)

    if not quiet:
        print(f"Koşum: {run_id}  (ön ayar: {preset.name})")
        print(f"Hedef: {ctx.root} ({file_count} dosya)")
        for r in results:
            print(f"  [{r.check_id}] {r.check_name:24s} {r.status:7s} "
                  f"{len(r.findings)} bulgu")
        print(f"Toplam: {len(findings)} bulgu {by_priority}")
        print(f"Salt-okunur kanıtı: "
              f"{'✅ hedef değişmedi' if readonly_ok else '❌ DOĞRULANAMADI'}")
        print(f"Kapı kararı: {verdict}")
        if verdict == "INCOMPLETE":
            print("Değerlendirilemedi — bu karar uygunluk kanıtı değildir:")
            for r in reasons:
                print(f"  - [{r['code']}] {r['message']}")
        elif reasons:
            print(f"Not: {len(reasons)} değerlendirilebilirlik gerekçesi "
                  f"kaydedildi (kararı ezmedi)")
        if draft_info:
            print(f"Kayıt taslağı (T1 — onay bekler): "
                  f"{out_dir / 'registry-draft.yaml'} "
                  f"({draft_info['missing_total']} id)")
            if draft_info.get("c5_auto_added"):
                print("Not: --draft-registry, C5'i otomatik ekledi "
                      "(kapanış hesabı için)")
        if comparison:
            print(f"Karşılaştırma ({comparison['compared_run']}): "
                  f"+{comparison['new_count']} yeni, "
                  f"-{comparison['resolved_count']} çözülen, "
                  f"{comparison['unchanged_count']} değişmeyen")
        if brand:
            print(f"Hazırlayan: {brand}")
        print(f"Rapor: {p_md}")
        print(f"       {p_html}")
        print(f"Manifest: {out_dir / 'run_manifest.json'}")
    return {"run_id": run_id, "out_dir": out_dir, "manifest": manifest,
            "findings": findings, "verdict": verdict,
            "incomplete_reasons": reasons,
            "readonly_verified": readonly_ok}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog=TOOL_NAME,
        description="Kanıtİzi — kanıtlı izlenebilirlik denetçisi (salt-okunur)")
    ap.add_argument("--target",
                    help="Denetlenecek paket klasörü (--list-standards "
                         "kullanılıyorsa opsiyonel)")
    ap.add_argument("--out", default="output",
                    help="Çıktı kök klasörü (default: ./output)")
    ap.add_argument("--checks",
                    help="Virgülle ayrılmış check listesi (default: hepsi)")
    ap.add_argument("--no-llm", action="store_true",
                    help="LLM özetini atla (yalnızca deterministik çekirdek)")
    ap.add_argument("--preset", default="generic",
                    help=f"Denetim profili: {', '.join(available_presets())} "
                         "veya yaml yolu. Çoklu: 'iso26262,iec62304' "
                         "(default: generic)")
    ap.add_argument("--req-prefixes",
                    help="Gereksinim öneklerini geçersiz kıl: ÖR 'FR,NFR,REQ'")
    ap.add_argument("--draft-registry", action="store_true",
                    help="Eksik gereksinimler için kayıt taslağı üret "
                         "(T1 — yalnız çıktı klasörüne, hedefe asla)")
    ap.add_argument("--compare", metavar="RUN_ID",
                    help="Önceki koşumla karşılaştır: yeni/çözülen bulgular")
    ap.add_argument("--brand", default="",
                    help="White-label: raporda 'Hazırlayan' etiketi")
    ap.add_argument("--fail-on-hold", action="store_true",
                    help="Kapı kararı HOLD ise çıkış kodu 1 (CI tetikleyici)")
    ap.add_argument("--list-standards", action="store_true",
                    help="Standart kataloğunu (destek düzeyleriyle) yaz ve çık")
    ap.add_argument("-V", "--version", action="version",
                    version=f"{TOOL_NAME} {__version__}",
                    help="Sürümü yaz ve çık")
    args = ap.parse_args(argv)
    if args.list_standards:
        from kanitizi.presets import LEVEL_LABELS
        print("Kanıtİzi standart kataloğu — destek düzeyleri:\n")
        for lvl in (FULL, PARTIAL, PLANNED):
            print(f"  {LEVEL_LABELS[lvl]['label']} [{lvl}]: "
                  f"{LEVEL_LABELS[lvl]['meaning']}\n")
        print(f"{'profil':<13}{'destek':<26}{'standart':<50}"
              f"{'baskı/yıl':<28}kaynak")
        for s in standards_catalog():
            label = LEVEL_LABELS[s["support"]]["label"]
            print(f"{s['code']:<13}{label:<26}{s['title'][:50]:<50}"
                  f"{s.get('edition', '—')[:28]:<28}"
                  f"{s.get('source', '—')}")
        print("\nNot: 'İzlenebilirlik profili' bir standardın tamamına "
              "uygunluk değerlendirmesi DEĞİLDİR; standartlara uygunluk "
              "veya sertifikasyon garantisi verilmez.")
        return 0
    if not args.target:
        ap.error("--target gereklidir (--list-standards hariç)")
    checks = [c.strip().upper() for c in args.checks.split(",")] \
        if args.checks else None
    try:
        result = run_audit(args.target, args.out, checks, args.no_llm,
                           args.preset, args.req_prefixes,
                           draft_registry=args.draft_registry,
                           compare=args.compare, brand=args.brand)
    except (NotADirectoryError, FileNotFoundError, ValueError) as exc:
        print(f"HATA: {exc}", file=sys.stderr)
        return 2
    if args.fail_on_hold and result["verdict"] in ("HOLD", "INCOMPLETE"):
        print(f"CI: kapı kararı {result['verdict']} — çıkış kodu 1",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
