"""C1 — YAML parse ve sözleşme doğrulama.

Kural kaynağı: validation-protocol.md §1 (schema validation).
Her *.yaml dosyası parse edilebilmeli ve dosya tipine göre beklenen
üst-düzey alanlara sahip olmalı. command-catalog / workflow-profiles
arasındaki komut referansları kapalı olmalı.
"""

from ..models import Finding

CHECK_ID = "C1"
CHECK_NAME = "yaml_parse_contract"

EXPECTED_TOP_KEYS = {
    "traceability-registry.yaml": {"version", "requirements"},
    "command-catalog.yaml": {"version", "commands"},
    "command-parameters.yaml": {"version", "parameters"},
    "workflow-profiles.yaml": {"version", "profiles"},
}

COMMAND_ENTRY_KEYS = {"name", "family", "purpose", "parameters", "maps_to",
                      "output", "risk", "side_effect"}


def run(ctx) -> list[Finding]:
    findings: list[Finding] = []
    yaml_files = sorted(set(ctx.glob(".yaml") + ctx.glob(".yml")))
    catalog_cmds: set[str] = set()
    profiles: list[dict] = []

    for rel in yaml_files:
        ok, data = ctx.parse_yaml(rel)
        if not ok:
            findings.append(Finding(
                CHECK_ID, CHECK_NAME, "error",
                f"YAML parse hatası: {rel}",
                file=rel, line=1, evidence=str(data)[:300],
                remedy="Dosyayı sözdizimi hatasından arındır."))
            continue
        if not isinstance(data, dict):
            findings.append(Finding(
                CHECK_ID, CHECK_NAME, "warning",
                f"YAML kök nesnesi mapping değil: {rel}",
                file=rel, line=1, evidence=f"type={type(data).__name__}"))
            continue

        name = rel.split("/")[-1]
        expected = EXPECTED_TOP_KEYS.get(name)
        if expected:
            missing = expected - set(data.keys())
            if missing:
                findings.append(Finding(
                    CHECK_ID, CHECK_NAME, "error",
                    f"Beklenen üst-düzey alan(lar) eksik: {rel} → {sorted(missing)}",
                    file=rel, line=1,
                    evidence=f"mevcut alanlar: {sorted(data.keys())}"))

        if name == "command-catalog.yaml":
            for i, cmd in enumerate(data.get("commands") or []):
                if not isinstance(cmd, dict):
                    continue
                miss = COMMAND_ENTRY_KEYS - set(cmd.keys())
                if miss:
                    findings.append(Finding(
                        CHECK_ID, CHECK_NAME, "warning",
                        f"Komut girdisinde eksik alan(lar): {cmd.get('name', i)} → {sorted(miss)}",
                        file=rel, line=1))
                if cmd.get("name"):
                    catalog_cmds.add(cmd["name"])
        if name == "workflow-profiles.yaml":
            profiles = [p for p in (data.get("profiles") or [])
                        if isinstance(p, dict)]

    # profil zincirleri katalogdaki komutlara bağlanmalı (dangling reference)
    for prof in profiles:
        pname = prof.get("name", "?")
        for step in prof.get("chain") or []:
            if step not in catalog_cmds:
                findings.append(Finding(
                    CHECK_ID, CHECK_NAME, "error",
                    f"Profil zinciri tanımsız komuta referans veriyor: {pname} → {step}",
                    evidence=(f"'{step}' command-catalog.yaml içinde tanımlı değil"),
                    remedy="Kataloğa komutu ekle veya zinciri düzelt."))

    # okunamayan / ayrıştırılamayan kaynak dosyalar sessiz kalmamalı
    for rel, err in sorted(ctx.all_text_errors().items()):
        findings.append(Finding(
            CHECK_ID, CHECK_NAME, "error",
            f"Kaynak dosya işlenemedi: {rel}",
            evidence=err[:300],
            remedy="Dosyanın kilidini çözüp koşumu tekrarla; bozuksa "
                   "paketten çıkar veya onar."))
    return findings
