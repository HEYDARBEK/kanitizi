"""Ajan katmanı: deterministik triaj + isteğe bağlı LLM özeti.

Blueprint ilkesi (D01 §6): model çıktısı aşağı akış için güvenilmez girdidir.
Bu yüzden öncelik/iddia-seviyesi ataması KURAL TABANLIDIR; LLM yalnızca
'yönetici özeti' metni üretir ve her zaman 'Observed' olarak etiketlenir.
LLM erişilemezse şablon özetine düşer — çekirdek check'ler etkilenmez.
"""

from __future__ import annotations

import json
import os
import urllib.request

from .models import Finding, CLAIM_VERIFIED

# (check_id, severity) → öncelik. validation-protocol.md kapıları:
# kritik deterministik hata → HOLD.
_PRIORITY = {
    ("C5", "error"): "P0",        # izlenebilirlik kapanışı = release blocker
    ("C1", "error"): "P1",
    ("C2", "error"): "P1",
    ("C5", "warning"): "P2",
    ("C6", "error"): "P2",
    ("C3", "error"): "P2",
    ("C4", "error"): "P2",
    ("C1", "warning"): "P2",
    ("C2", "warning"): "P2",
    ("C6", "warning"): "P2",
    ("C7", "warning"): "P3",
    ("C5", "info"): "P3",
}
_DEFAULT = {"error": "P2", "warning": "P3", "info": "P3"}

LLM_ENV = {
    "base_url": "KANITIZI_LLM_BASE_URL",
    "api_key": "KANITIZI_LLM_API_KEY",
    "model": "KANITIZI_LLM_MODEL",
    "timeout": "KANITIZI_LLM_TIMEOUT",
}


def triage(findings: list[Finding]) -> list[Finding]:
    """Öncelik ve iddia seviyesi atar; deterministik sıralar."""
    for f in findings:
        f.priority = _PRIORITY.get((f.check_id, f.severity)) \
            or _DEFAULT.get(f.severity, "P3")
    return sorted(findings, key=Finding.sort_key)


def _llm_config() -> dict | None:
    base = os.environ.get(LLM_ENV["base_url"], "").rstrip("/")
    key = os.environ.get(LLM_ENV["api_key"], "")
    model = os.environ.get(LLM_ENV["model"], "")
    if not (base and key and model):
        return None
    try:
        timeout = float(os.environ.get(LLM_ENV["timeout"], "90"))
    except ValueError:
        timeout = 90.0
    return {"base": base, "key": key, "model": model, "timeout": timeout}


_SYSTEM_PROMPT = (
    "Sen bir izlenebilirlik ve dokümantasyon kalitesi denetçisisin. "
    "Sana verilen deterministik denetim bulgularından Türkçe, kısa "
    "(en fazla 200 kelime) bir yönetici özeti yaz. Kurallar: (1) yalnızca "
    "verilen bulgulardan konuş, yeni iddia uydurma; (2) sayıları aynen kullan; "
    "(3) deterministik bulgular 'Verified', kendi yorumların 'Observed' "
    "seviyesindedir — bunu metinde belirt; (4) kapanış eylemi öner."
)


def llm_summary(findings: list[Finding], meta: dict) -> tuple[str, dict | None]:
    """(özet_metni, kullanım_bilgisi|None). LLM yoksa şablona düşer."""
    cfg = _llm_config()
    fallback = _template_summary(findings, meta)
    if cfg is None:
        return fallback, None
    counts: dict[str, int] = {}
    for f in findings:
        counts[f.priority] = counts.get(f.priority, 0) + 1  # type: ignore[index]
    payload = {
        "meta": meta,
        "counts_by_priority": counts,
        "findings": [
            {"priority": f.priority, "check": f.check_id,
             "severity": f.severity, "message": f.message[:220]}
            for f in findings[:60]
        ],
    }
    body = json.dumps({
        "model": cfg["model"],
        "messages": [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user",
             "content": "Bulgular (JSON):\n" + json.dumps(payload, ensure_ascii=False)},
        ],
        "temperature": 0.2,
    }).encode("utf-8")
    req = urllib.request.Request(
        cfg["base"] + "/chat/completions", data=body,
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {cfg['key']}"})
    try:
        with urllib.request.urlopen(req, timeout=cfg["timeout"]) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        text = data["choices"][0]["message"]["content"].strip()
        usage = data.get("usage") or {}
        return text or fallback, {
            "model": cfg["model"],
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
        }
    except Exception as exc:
        # gözlemlenebilirlik: düşme sebebi manifest'e yazılır, koşum sürer
        return fallback, {"error": f"{type(exc).__name__}: {exc}"[:200]}


def _template_summary(findings: list[Finding], meta: dict) -> str:
    p0 = sum(1 for f in findings if f.priority == "P0")
    p1 = sum(1 for f in findings if f.priority == "P1")
    p2 = sum(1 for f in findings if f.priority == "P2")
    p3 = sum(1 for f in findings if f.priority == "P3")
    verdict = meta.get("verdict", "?")
    return (
        f"Pakette {meta.get('target_file_count', '?')} dosya denetlendi; "
        f"{len(findings)} bulgu üretildi (P0: {p0}, P1: {p1}, P2: {p2}, P3: {p3}). "
        f"Genel kapı kararı: {verdict}. "
        + ("P0/P1 sınıfı deterministik hatalar varsa paketin kendi "
           "validation-protocol'üne göre release HOLD durumundadır. "
           if verdict == "HOLD" else
           (f"Denetim {len(meta.get('incomplete_reasons') or [])} "
            "gerekçeyle INCOMPLETE: kapsam koşulları sağlanmadan "
            "tamamlandı (profil uygulanabilirliği, eksik iz kolonu "
            "veya teknik hata). Bu koşum uygunluk kanıtı olarak "
            "kullanılamaz. "
            if verdict == "INCOMPLETE" else
            "Kritik deterministik hata bulunmadı; kalan bulgular uyarı düzeyinde. "))
        + "(Şablon özeti — LLM katmanı bu koşumda devre dışı; bulguların tamamı "
          "deterministik ve Verified seviyesindedir.)"
    )
