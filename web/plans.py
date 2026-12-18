"""SaaS plan tanımları ve organizasyon bazlı kotalar.

Gelir modeli için yalın, şeffaf kademeler:
  - free       : Ücretsiz Başlangıç (bireysel deneme / küçük paket)
  - pilot      : Kontrollü Pilot (varsayılan geliştirme/pilot planı)
  - pro        : Profesyonel Ekip (sınırsız proje/koşum, white-label, ekip)
  - enterprise : Kurumsal / Danışmanlık (özel kota ve on-premise)
"""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class PlanSpec:
    code: str
    title: str
    price_label: str
    max_projects: int          # 0 = sınırsız
    max_runs_per_month: int    # 0 = sınırsız
    max_storage_mb: int        # 0 = sınırsız
    max_users: int             # 0 = sınırsız
    allow_white_label: bool
    tagline: str


PLANS: dict[str, PlanSpec] = {
    "free": PlanSpec(
        code="free",
        title="Başlangıç",
        price_label="0 ₺ / ay",
        max_projects=2,
        max_runs_per_month=10,
        max_storage_mb=50,
        max_users=1,
        allow_white_label=False,
        tagline="İlk doküman paketinizi dakikalar içinde kanıtlı denetleyin.",
    ),
    "pilot": PlanSpec(
        code="pilot",
        title="Pilot",
        price_label="Pilot",
        max_projects=25,
        max_runs_per_month=200,
        max_storage_mb=500,
        max_users=10,
        allow_white_label=True,
        tagline="Kontrollü pilot ve erken erişim ekipleri için.",
    ),
    "pro": PlanSpec(
        code="pro",
        title="Pro Ekip",
        price_label="1.490 ₺ / ay",
        max_projects=0,
        max_runs_per_month=0,
        max_storage_mb=2048,
        max_users=10,
        allow_white_label=True,
        tagline="Mühendislik ve kalite ekipleri için sınırsız denetim ve white-label raporlar.",
    ),
    "enterprise": PlanSpec(
        code="enterprise",
        title="Kurumsal & Danışmanlık",
        price_label="Özel Teklif",
        max_projects=0,
        max_runs_per_month=0,
        max_storage_mb=10240,
        max_users=0,
        allow_white_label=True,
        tagline="Çoklu müşteri projesi, on-premise Docker kurulumu ve özel profil desteği.",
    ),
}


def default_plan_code() -> str:
    code = os.environ.get("KANITIZI_DEFAULT_PLAN", "pilot").strip().lower()
    return code if code in PLANS else "pilot"


def get_plan(code: str | None) -> PlanSpec:
    return PLANS.get((code or "pilot").strip().lower(), PLANS["pilot"])


def upgrade_contact() -> str:
    return os.environ.get(
        "KANITIZI_SALES_EMAIL", "satis@kanitizi.com").strip()
