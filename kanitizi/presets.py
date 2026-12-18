"""Denetim profilleri — standartlara göre kural kümesi ve katalog.

Kavramlar:
- **Preset (geriye dönük uyumlu):** motorun davranışını yöneten kural
  kümesi — hangi kimlik önekleri gereksinim sayılır, hangileri uyarı
  düzeyinde, hangi izlenebilirlik bağlantı alanları zorunlu.
- **Profil:** preset + standart üstverisi (sürüm, kaynak, lisans notu,
  kanıt beklentileri, kontrol eşleştirmesi). YAML dosyaları
  ``kanitizi/presets/*.yaml``.
- **Katalog (STANDARDS_CATALOG):** desteklenen + planlanan tüm
  standartların destek düzeyiyle kaydı (rapor ve ``--list-standards``).

Çoklu seçim: ``load_profiles("iso26262,iec62304")`` (virgül ya da '+')
— önekler ve zorunlu bağlantı alanları BİRLEŞİM (union) alınır: herhangi
bir profilde zorunlu olan alan denetimde zorunlu kalır (katı taraf).

Dürüstlük sınırları:
- Profiller standartların metnini veya madde numaralarını İÇERMEZ;
  yalnızca yaygın kullanım pratiğinden derlenen gereksinim kimliği
  kalıpları ve izlenebilirlik alan adlarını tanımlar.
- Bir profil, o standardın tamamının uygunluk denetimi DEĞİLDİR;
  Kanıtİzi'nin C1–C7 doküman/izlenebilirlik denetimini o standardın
  yapısal beklentilerine uyarlar. Raporlar bu sınırı açıkça belirtir.

Yükleyici sırası: mutlak yol → paket içi presets/<ad>.yaml → 'generic'.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ._deps import MISSING_YAML_MSG, yaml

PRESETS_DIR = Path(__file__).parent / "presets"

# Destek düzeyleri — KODLAR geriye dönük uyumludur (FULL/PARTIAL/
# PLANNED), görünen ETİKETLER kapsamı yanıltmamak için açıklayıcıdır.
FULL = "full"          # izlenebilirlik profili uygulanmış (YAML var)
PARTIAL = "partial"    # yapısal alt küme: 2. dalga adayı
PLANNED = "planned"    # yol haritasında; motor yeteneği gerekli

# Seviye kodu → kullanıcıya görünen açıklayıcı etiket ve kapsam tanımı.
# Önemli: "full" bir standardın TAMAMININ uygunluk değerlendirmesi
# anlamına GELMEZ; yalnızca o standardın sektördeki ortak izlenebilirlik
# pratiğine uyarlanmış bir denetim profilinin uygulanmış olduğunu söyler.
LEVEL_LABELS: dict[str, dict] = {
    FULL: {
        "label": "İzlenebilirlik profili",
        "short": "profil",
        "meaning": "Profil uygulanmıştır: bu standardın sektördeki ortak "
                   "gereksinim kimlik kalıpları ve izlenebilirlik alan "
                   "beklentileriyle C1–C7 denetimi koşar. Standardın "
                   "tamamının uygunluk değerlendirmesi DEĞİLDİR; "
                   "sertifikasyon veya sözde-uygunluk beyanı üretmez.",
    },
    PARTIAL: {
        "label": "Yapısal alt küme (2. dalga adayı)",
        "short": "alt küme",
        "meaning": "Doküman yapısının bir bölümü Kanıtİzi denetimine "
                   "oturur; profil henüz uygulanmamıştır. Süreç onayı "
                   "gerektiren bölümler hiçbir zaman kapsam dışında "
                   "tutulmaz iddiasıyla sunulmaz.",
    },
    PLANNED: {
        "label": "Yol haritasında",
        "short": "planlı",
        "meaning": "Katalogda kayıtlı; profil için gerekli kimlik kalıbı "
                   "araştırması/motor yeteneği henüz yapılmadı.",
    },
}


@dataclass
class Preset:
    name: str
    description: str = ""
    requirement_prefixes: list[str] = field(default_factory=list)
    warning_prefixes: list[str] = field(default_factory=list)
    required_link_fields: list[str] = field(default_factory=list)
    # ---- profil üstverisi (opsiyonel; eski YAML'lar boş bırakabilir) ----
    standards: list[dict] = field(default_factory=list)
    support_level: str = ""
    evidence_expectations: list[str] = field(default_factory=list)
    check_mapping: dict = field(default_factory=dict)

    def hard_prefixes(self) -> list[str]:
        return [p for p in self.requirement_prefixes
                if p not in self.warning_prefixes]

    def standards_line(self) -> str:
        """Raporda gösterilecek tek satır standart künyesi."""
        return "; ".join(
            f"{s.get('code', '?')}:{s.get('edition', '?')} "
            f"({s.get('year', '?')})" for s in self.standards)


def default_preset() -> Preset:
    return Preset(
        name="generic",
        description="Genel amaçlı izlenebilirlik denetimi (varsayılan)",
        requirement_prefixes=["PRD", "FR", "NFR", "REQ", "UR", "SYS", "SRS"],
        warning_prefixes=["PRD"],
        required_link_fields=["design", "contract", "tests", "evals",
                              "evidence"],
    )


def _load_one(name_or_path: str, allow_file_path: bool = True) -> Preset:
    """Tek profili yükler (eski load_preset davranışının aynısı +
    yeni üstveri alanları).

    allow_file_path=False (web/SaaS modu): yalnızca paket içi hazır
    profiller (available()) kabul edilir; keyfi yerel dosya yolu reddedilir.
    """
    if not name_or_path or name_or_path == "generic":
        return default_preset()
    if not allow_file_path:
        if name_or_path not in available():
            raise ValueError(
                f"Geçersiz profil adı: {name_or_path!r} "
                f"(hazır olanlar: {', '.join(available())})")
        p = PRESETS_DIR / f"{name_or_path}.yaml"
    else:
        p = Path(name_or_path)
        if not p.is_file():
            p = PRESETS_DIR / f"{name_or_path}.yaml"
        if not p.is_file():
            raise FileNotFoundError(
                f"Profil bulunamadı: {name_or_path} "
                f"(arandı: {p}; hazır olanlar: {available()})")
    if yaml is None:
        raise ValueError(MISSING_YAML_MSG)
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    base = default_preset()
    standards = data.get("standards") or []
    if isinstance(standards, dict):
        standards = [standards]
    return Preset(
        name=str(data.get("name", p.stem)),
        description=str(data.get("description", "")),
        requirement_prefixes=[str(x).upper() for x in
                              data.get("requirement_prefixes",
                                       base.requirement_prefixes)],
        warning_prefixes=[str(x).upper() for x in
                          data.get("warning_prefixes",
                                   base.warning_prefixes)],
        required_link_fields=[str(x).lower() for x in
                              data.get("required_link_fields",
                                       base.required_link_fields)],
        standards=[dict(s) for s in standards],
        support_level=str(data.get("support_level", "")),
        evidence_expectations=[str(x) for x in
                               data.get("evidence_expectations", [])],
        check_mapping={str(k): str(v) for k, v in
                       (data.get("check_mapping") or {}).items()},
    )


def load_preset(name_or_path: str | None) -> Preset:
    """Geriye dönük uyumlu tek-profil API'si (eski çağrılar aynı çalışır)."""
    return _load_one(name_or_path or "generic")


_SEPARATORS = (",", "+")


def load_profiles(spec: str | None, allow_file_path: bool = True) -> Preset:
    """Bir veya birden çok profili yükleyip birleştirir.

    ``"iso26262"`` → tek profil (load_preset ile aynı).
    ``"iso26262,iec62304"`` / ``"iso26262+iec62304"`` → birleşik profil:
    önekler ve zorunlu bağlantı alanları birleşim (katı taraf) alınır;
    üstveri (standards, kanıt beklentileri) sırayla korunur.
    """
    spec = (spec or "").strip()
    if not spec:
        return default_preset()
    for sep in _SEPARATORS:
        if sep in spec:
            parts = [p.strip() for p in spec.split(sep) if p.strip()]
            if not parts:
                return default_preset()
            presets = [_load_one(p, allow_file_path=allow_file_path) for p in parts]
            return _merge(presets)
    return _load_one(spec, allow_file_path=allow_file_path)


def _merge(presets: list[Preset]) -> Preset:
    merged = Preset(name="+".join(p.name for p in presets))
    merged.description = " | ".join(
        f"{p.name}: {p.description}" for p in presets if p.description)
    # Birleşim — sıra korunur, yinelenenler atılır
    for attr in ("requirement_prefixes", "warning_prefixes"):
        seen: list[str] = []
        for p in presets:
            for x in getattr(p, attr):
                if x not in seen:
                    seen.append(x)
        setattr(merged, attr, seen)
    link_seen: list[str] = []
    for p in presets:
        for x in p.required_link_fields:
            if x not in link_seen:
                link_seen.append(x)
    merged.required_link_fields = link_seen
    merged.standards = [s for p in presets for s in p.standards]
    merged.evidence_expectations = [
        e for p in presets for e in p.evidence_expectations]
    cm: dict = {}
    for p in presets:
        for k, v in p.check_mapping.items():
            if k not in cm:
                cm[k] = v
            elif cm[k] != v:
                cm[k] = cm[k] + " | " + v
    merged.check_mapping = cm
    levels = {p.support_level for p in presets if p.support_level}
    if FULL in levels:
        merged.support_level = FULL
    elif len(levels) == 1:
        merged.support_level = levels.pop()
    return merged


def available() -> list[str]:
    names = ["generic"]
    if PRESETS_DIR.is_dir():
        names += sorted(p.stem for p in PRESETS_DIR.glob("*.yaml"))
    return names


# ------------------------------------------------------------------ katalog
# Kullanıcının verdiği liste + eksik görülen yaygın standartlar
# (IEC 61511, ISO/IEC/IEEE 15289, IEEE 1012). Sürüm/yıl bilgileri
# 2026-10-31 itibarıyla resmî yayıncı sayfalarından (ISO/IEC web mağazası)
# doğrulanmıştır; "full" kayıtların YAML profili mevcuttur.
STANDARDS_CATALOG: list[dict] = [
    # --- uygulanmış (full) ---
    {"code": "generic", "title": "Genel izlenebilirlik (varsayılan)",
     "sector": "genel", "support": FULL,
     "rationale": "Standart bağımsız taban denetim."},
    {"code": "iso26262", "title": "ISO 26262 — Fonksiyonel güvenlik",
     "sector": "otomotiv", "support": FULL,
     "edition": "2018 (2. baskı)", "publisher": "ISO",
     "rationale": "Güvenlik gereksinimi→doğrulama izlenebilirlik kapanışı."},
    {"code": "iec62304", "title": "IEC 62304 — Medikal yazılım yaşam döngüsü",
     "sector": "medikal", "support": FULL,
     "edition": "2006 (ed.1.1:2015)", "publisher": "IEC",
     "rationale": "Yazılım sınıfı bazlı gereksinim doğrulama izleri."},
    {"code": "do178c", "title": "DO-178C — Havacılık yazılımı",
     "sector": "havacılık", "support": FULL,
     "edition": "2011", "publisher": "RTCA/EUROCAE",
     "rationale": "DO seviyesine göre gereksinim/vaka izlenebilirliği."},
    {"code": "iso29148", "title":
     "ISO/IEC/IEEE 29148 — Gereksinim mühendisliği",
     "sector": "yazılım/sistem", "support": FULL,
     "edition": "2018 (2. baskı; 2024 teyitli)", "publisher": "ISO/IEC/IEEE",
     "rationale": "Çekirdek yetkinlik: gereksinim kalitesi ve izlenebilirlik "
                  "her sektörün ortak paydası."},
    {"code": "iso14971", "title": "ISO 14971 — Risk yönetimi (medikal)",
     "sector": "medikal", "support": FULL,
     "edition": "2019", "publisher": "ISO",
     "rationale": "Risk→kontrol önlemi→doğrulama izi tablo yapısıyla "
                  "doğal Kanıtİzi alanı."},
    {"code": "iso21434", "title": "ISO/SAE 21434 — Otomotiv siber güvenlik",
     "sector": "otomotiv/güvenlik", "support": FULL,
     "edition": "2021 (revizyon sürecinde)", "publisher": "ISO/SAE",
     "rationale": "TARA/güvenlik gereksinimi izlenebilirliği; 26262 "
                  "müşteri tabanına doğal ekleme."},
    {"code": "iec61508", "title": "IEC 61508 — Fonksiyonel güvenlik (E/E/PE)",
     "sector": "endüstriyel", "support": FULL,
     "edition": "2010 (ed. 2.0; ed. 3.0 yayın sürecinde)",
     "publisher": "IEC",
     "rationale": "SIL gereksinimlerinin yapısal izlenebilirliği; sektör "
                  "uygulamalarının ortak atası."},
    {"code": "iso29119", "title": "ISO/IEC/IEEE 29119 — Yazılım testi",
     "sector": "yazılım", "support": FULL,
     "edition": "seri (2013; kısımları 2022'de revize)",
     "publisher": "ISO/IEC/IEEE",
     "rationale": "Test temeli→test vaka kapsamı izlenebilirliği "
                  "(C5'in test ağırlıklı profili)."},
    # --- kısmi (ikinci dalga adayı) ---
    {"code": "iso27001", "title": "ISO/IEC 27001 — Bilgi güvenliği YS",
     "sector": "bilgi güvenliği", "support": PARTIAL,
     "edition": "2022", "publisher": "ISO/IEC",
     "rationale": "Dokümante bilgi + kontrol seti yapı denetimi; "
                  "süreç onay denetimi kapsam dışı."},
    {"code": "iso9001", "title": "ISO 9001 — Kalite yönetim sistemi",
     "sector": "kalite", "support": PARTIAL, "edition": "2015",
     "publisher": "ISO",
     "rationale": "Dokümante bilgi yapısı ve prosedür izleri kısmen "
                  "denetlenebilir."},
    {"code": "iso13485", "title": "ISO 13485 — Medikal kalite YS",
     "sector": "medikal", "support": PARTIAL, "edition": "2016",
     "publisher": "ISO",
     "rationale": "Teknik dosya artifaktlarının varlık/iz denetimi."},
    {"code": "iso42001", "title": "ISO/IEC 42001 — AI yönetim sistemi",
     "sector": "yapay zekâ", "support": PARTIAL, "edition": "2023",
     "publisher": "ISO/IEC",
     "rationale": "AI sistem dokümantasyonu (model kartı, risk kaydı) "
                  "yapısı kısmen denetlenebilir."},
    {"code": "iso12207", "title": "ISO/IEC/IEEE 12207 — Yazılım yaşam döngüsü",
     "sector": "yazılım", "support": PARTIAL,
     "edition": "2017", "publisher": "ISO/IEC/IEEE",
     "rationale": "Süreç artifaktı (plan, SRS, STR) varlık denetimi."},
    {"code": "iso15288", "title": "ISO/IEC/IEEE 15288 — Sistem yaşam döngüsü",
     "sector": "sistem", "support": PARTIAL,
     "edition": "2023", "publisher": "ISO/IEC/IEEE",
     "rationale": "Süreç artifaktı varlık denetimi (12207'nin sistem "
                  "kardeşi)."},
    {"code": "iso25010", "title": "ISO/IEC 25010 — Ürün kalite modeli",
     "sector": "yazılım", "support": PARTIAL,
     "edition": "2011 (rev. sürecinde)", "publisher": "ISO/IEC",
     "rationale": "Kalite karakteristiği→gereksinim kapsamı eşlemesi "
                  "kısmen denetlenebilir."},
    {"code": "iso21448", "title": "ISO 21448 — SOTIF",
     "sector": "otomotiv", "support": PARTIAL, "edition": "2022",
     "publisher": "ISO",
     "rationale": "Senaryo kaydı izlenebilirliği kısmen denetlenebilir."},
    {"code": "as9100", "title": "AS9100 — Havacılık kalite YS",
     "sector": "havacılık", "support": PARTIAL,
     "edition": "D (2016)", "publisher": "SAE/IAQG",
     "rationale": "Dokümante bilgi yapısı kısmen denetlenebilir."},
    {"code": "en50128", "title": "EN 50128 — Demiryolu yazılımı",
     "sector": "demiryolu", "support": PARTIAL, "edition": "2011",
     "publisher": "CENELEC",
     "rationale": "SIL bazlı yazılım gereksinim izleri (61508 benzeri "
                  "yapı)."},
    {"code": "en50126", "title": "EN 50126 — RAMS",
     "sector": "demiryolu", "support": PARTIAL,
     "edition": "2017", "publisher": "CENELEC",
     "rationale": "Tehlike kaydı→güvenlik hedefi izi kısmen denetlenebilir."},
    {"code": "iec62443", "title": "IEC 62443 — Endüstriyel otomasyon "
     "güvenliği", "sector": "endüstriyel/güvenlik", "support": PARTIAL,
     "edition": "seri (62443-2-1 4.0: 2024)", "publisher": "IEC",
     "rationale": "SR/FR gereksinim yapısı denetlenebilir; süreç onayı "
                  "kapsam dışı."},
    {"code": "ieee1012", "title": "IEEE 1012 — V&V",
     "sector": "yazılım/sistem", "support": PARTIAL,
     "edition": "2016", "publisher": "IEEE",
     "rationale": "V&V görev→gerekçe→rapor izleri tablo yapısına uygun."},
    {"code": "iso15289", "title": "ISO/IEC/IEEE 15289 — Yaşam döngüsü "
     "bilgi öğeleri", "sector": "yazılım/sistem", "support": PARTIAL,
     "edition": "2019", "publisher": "ISO/IEC/IEEE",
     "rationale": "Bilgi öğesi şablonlarının varlık/tutarlılık denetimi."},
    {"code": "iso23894", "title": "ISO/IEC 23894 — AI risk yönetimi",
     "sector": "yapay zekâ", "support": PARTIAL, "edition": "2023",
     "publisher": "ISO/IEC",
     "rationale": "AI risk kaydı yapısı (14971 benzeri iz mantığı)."},
    {"code": "iso27701", "title": "ISO/IEC 27701 — Gizlilik (PIMS)",
     "sector": "gizlilik", "support": PARTIAL, "edition": "2019",
     "publisher": "ISO/IEC",
     "rationale": "Gizlilik kontrol dokümantasyonu kısmen denetlenebilir."},
    {"code": "iso24089", "title": "ISO 24089 — Sürüm mühendisliği",
     "sector": "yazılım", "support": PARTIAL, "edition": "2023",
     "publisher": "ISO",
     "rationale": "Sürüm planı/artifakt yapısı kısmen denetlenebilir."},
    {"code": "iatf16949", "title": "IATF 16949 — Otomotiv kalite YS",
     "sector": "otomotiv", "support": PARTIAL, "edition": "2016",
     "publisher": "IATF",
     "rationale": "Müşteri gereksinim→PPAP artifakt izleri kısmen "
                  "denetlenebilir."},
    {"code": "iso82304", "title": "IEC 82304-1 — Sağlık yazılımı",
     "sector": "medikal", "support": PARTIAL, "edition": "2016",
     "publisher": "IEC",
     "rationale": "Ürün bilgisi/etiket yapısı kısmen denetlenebilir."},
    {"code": "aspice", "title": "Automotive SPICE",
     "sector": "otomotiv", "support": PARTIAL,
     "edition": "4.0 (2023)", "publisher": "VDA/Automotive SPICE",
     "rationale": "Süreç artifaktı varlık denetimi; yetkinlik düzeyi "
                  "değerlendirmesi kapsam dışı."},
    # --- planlanan ---
    {"code": "do254", "title": "DO-254 — Havacılık donanımı",
     "sector": "havacılık", "support": PLANNED, "edition": "2000",
     "publisher": "RTCA",
     "rationale": "Donanım gereksinim izleri; gereksinim kalıbı "
                  "tanımlandıktan sonra profile dönüşür."},
    {"code": "arp4754b", "title": "ARP4754B — Sistem mühendisliği (havacılık)",
     "sector": "havacılık", "support": PLANNED,
     "edition": "B (2023)", "publisher": "SAE",
     "rationale": "Sistem gereksinim izleri; DO-178C/DO-254 paketiyle "
                  "birlikte ele alınmalı."},
    {"code": "iec61511", "title": "IEC 61511 — Proses endüstrisi fonksiyonel "
     "güvenlik", "sector": "endüstriyel", "support": PLANNED,
     "edition": "2016", "publisher": "IEC",
     "rationale": "SIF/SIS gereksinim kalıpları tanımlandığında 61508 "
                  "profili türetilir."},
]


def catalog(support: str | None = None) -> list[dict]:
    """Standart katalog (isteğe bağlı destek düzeyi süzgeci).

    'full' kayıtlar, YAML profillerinden dinamik olarak zenginleştirilir:
    source (resmî yayıncı sayfası), note (güncellik durumu), verified
    (meta doğrulama tarihi) ve coverage (prof ilin gerçekten denetlediği
    önek kalıpları / zorunlu iz alanları). Katalog ile YAML'lar asla
    ayrışamaz.
    """
    out = []
    avail = {name: None for name in available()}
    for s in STANDARDS_CATALOG:
        row = dict(s)
        code = row.get("code")
        if support and row.get("support") != support:
            continue
        if row.get("support") == FULL and code in avail:
            p = _load_one(code)
            if p.standards:
                st = p.standards[0]
                row.setdefault("edition", f"{st.get('edition', '?')} "
                                           f"({st.get('year', '?')})")
                row["source"] = st.get("source")
                if st.get("note"):
                    row["note"] = st["note"]
                row["verified"] = str(st.get("verified", "2026-10-31"))
                row["publisher"] = st.get("publisher", row.get("publisher"))
            row["coverage"] = {
                "denetler": (
                    "gereksinim kimlik kalıpları: "
                    + ", ".join(p.requirement_prefixes)
                    + " · zorunlu iz alanları: "
                    + ", ".join(p.required_link_fields)),
                "denetlemez": (
                    "standardın tamamı, süreç onayı, sözde-uygunluk "
                    "veya sertifikasyon değerlendirmesi"),
            }
            row["check_mapping"] = dict(p.check_mapping)
            row["evidence_expectations"] = list(p.evidence_expectations)
            row["prerequisites"] = [
                "Gereksinim kimlikleri: " + ", ".join(p.requirement_prefixes),
                "Zorunlu iz alanları: " + ", ".join(p.required_link_fields),
            ]
        out.append(row)
    return out


# ------------------------------------------------------------------ atıf
import re as _re

_ID_RX = _re.compile(r"\b([A-Z][A-Z0-9]{1,7})-\d+\b")
_FIELD_RX = _re.compile(r"\.([a-z_]+)\s*(boş|eksik)", _re.IGNORECASE)
# Profil-bağımsız kontroller: kuralı profiller değil motorun kendisi
# tanımlar (YAML'daki check_mapping yalnızca yorumdur).
_PROFILE_INDEPENDENT = {"C1", "C2", "C3", "C4", "C7"}


def attribute_message(check_id: str, message: str,
                      profiles: list[Preset]) -> list[str] | None:
    """Bir bulgunun hangi seçili profillerin kuralından kaynaklandığını
    bulur (bulgu → profil atfı).

    Döndürür: profil adı listesi; boş liste = profil-bağımsız bulgu
    (motor kuralı); None = atıf hesaplanamadı (bilinmeyen biçim).

    Kurallar (C5/C6 profil duyarlıdır; C1-C4/C7 profil-bağımsızdır):
    - kapanış/orphan bulgusu: mesajdaki <ÖNEK>-nn id'lerinin önekini
      requirement_prefixes'te barındıran profiller sorumludur;
    - 'eksik bağlantı: <id>.<alan> boş' bulgusu: o alanı zorunlu
      kılan (required_link_fields) profiller sorumludur.
    """
    if not profiles:
        return None
    if check_id.upper() in _PROFILE_INDEPENDENT:
        return []
    # daha spesifik desen önce: '<id>.<alan> boş' bulgusunda alanı
    # zorunlu kılan TÜM profiller sorumludur (id sahibi + alan zorunlu
    # kılan); id kalıbı yalnız kapanış/orphan bulgularında kullanılır.
    m = _FIELD_RX.search(message or "")
    if m:
        field = m.group(1).lower()
        owners = [p.name for p in profiles
                  if field in p.required_link_fields]
        return owners or None
    ids = _ID_RX.findall(message or "")
    if ids:
        owners = [p.name for p in profiles
                  if any(i in p.requirement_prefixes for i in ids)]
        return owners or None
    if check_id.upper() in ("C5", "C6"):
        return None
    return []
