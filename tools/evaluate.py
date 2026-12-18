"""Kanıtİzi doğruluk değerlendirmesi — ground truth vs gerçek bulgular.

Kullanım:
  python tools/evaluate.py                      # eval/*.json tamamı
  python tools/evaluate.py --gt eval/customer-package.json
  python tools/evaluate.py --min-f1 0.9         # CI eşiği (default 1.0)
  python tools/evaluate.py --tmp-dir ./tmp      # geçici dosya kökü

Ground-truth dosya biçimi:
  {
    "package": "demo/customer-package",        # repo köküne göre
    "preset": "iso26262",                       # isteğe bağlı
    "expected": [
      {"check_id": "C5", "contains": "REQ-004",
       "why": "bilinçli eklenmiş eksik gereksinim"}
    ]
  }

Her paket araçla denetlenir (--no-llm; çıktı geçici klasöre) ve bulgular
beklenen kusurlarla eşleştirilerek precision/recall/F1 hesaplanır.
Sonuç: konsol tablosu + JSON rapor. FP/FN listeleri 'why' notlarıyla
birlikte raporlanır. F1 eşiğin altındaysa çıkış kodu 1 (CI).
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from kanitizi.cli import run_audit            # noqa: E402
from kanitizi.evalharness import evaluate_findings  # noqa: E402


def load_ground_truths(paths: list[Path]) -> list[dict]:
    out = []
    for p in paths:
        data = json.loads(p.read_text(encoding="utf-8"))
        if "package" not in data or "expected" not in data:
            raise ValueError(f"GT dosyasında 'package'/'expected' eksik: {p}")
        seen: set[tuple] = set()
        for exp in data["expected"]:
            key = (exp.get("check_id"), exp.get("contains"))
            if key in seen:
                raise ValueError(
                    f"GT dosyasında yinelenen beklenti {key}: {p}")
            seen.add(key)
        data["_gt_path"] = str(p)
        out.append(data)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="kanitizi-eval",
        description="Ground-truth doğruluk değerlendirmesi (P/R/F1)")
    ap.add_argument("--gt", nargs="*", default=None,
                    help="GT json dosya(ları) (default: eval/*.json)")
    ap.add_argument("--min-f1", type=float, default=1.0,
                    help="Kabul eşiği (default 1.0; altında çıkış 1)")
    ap.add_argument("--report", default="output/eval-report.json",
                    help="JSON rapor yolu")
    ap.add_argument("--tmp-dir", default=None,
                    help="Denetim çıktıları için yazılabilir geçici klasör")
    args = ap.parse_args(argv)

    gt_paths = ([Path(p) for p in args.gt] if args.gt
                else sorted((REPO_ROOT / "eval").glob("*.json")))
    if not gt_paths:
        print("GT dosyası bulunamadı (eval/*.json)", file=sys.stderr)
        return 2
    gts = load_ground_truths(gt_paths)

    results = []
    reg_results = []
    failed = []
    for gt in gts:
        pkg = (REPO_ROOT / gt["package"]).resolve()
        if not pkg.is_dir():
            print(f"ATLANDI (paket yok): {gt['package']}", file=sys.stderr)
            continue
        with tempfile.TemporaryDirectory(
                prefix="kanitizi-eval-", dir=args.tmp_dir,
                ignore_cleanup_errors=True) as tmp:
            run = run_audit(str(pkg), out=tmp, no_llm=True, quiet=True,
                            preset_name=gt.get("preset", "generic"))
        res = evaluate_findings(run["findings"], gt["expected"],
                                package=gt["package"],
                                ground_truth=gt["_gt_path"],
                                defects_only=gt.get("defects_only", False))
        bucket = reg_results if gt.get("regression") else results
        bucket.append(res)
        kind = "REGRESYON " if gt.get("regression") else "DOĞRULUK  "
        # Windows CP1254/CP850 konsolları sembol karakterlerini yazamayabilir.
        # Değerlendirme çıktısı makine ve CI ortamlarında ASCII kalmalıdır.
        flag = "[OK]" if res.f1 >= args.min_f1 else "[FAIL]"
        print(f"{flag} [{kind}] {gt['package']:48s} P={res.precision:.2f} "
              f"R={res.recall:.2f} F1={res.f1:.2f} "
              f"(TP={res.tp} FP={res.fp} FN={res.fn})")
        for m in res.missed:
            print(f"     FN (kaçırılan): {m}")
        for s in res.spurious:
            print(f"     FP (fazladan):  {s[:120]}")
        if res.f1 < args.min_f1:
            failed.append(gt["package"])

    if not results and not reg_results:
        print("Değerlendirilebilir paket kalmadı", file=sys.stderr)
        return 2
    report = {
        "min_f1": args.min_f1,
        "packages": len(results) + len(reg_results),
        "failed": failed,
        "accuracy_note": ("Doğruluk F1'i yalnız seeder/belge kaynaklı bağımsız "
                          "kusur listeli GT'lerden hesaplanır (defects_only); "
                          "regression:true dosyalar doğruluk iddiasına girmez."),
        "accuracy": {"packages": len(results),
                     "results": [r.to_dict() for r in results]},
        "regression": {"packages": len(reg_results),
                       "results": [r.to_dict() for r in reg_results]},
    }
    rp = Path(args.report)
    rp.parent.mkdir(parents=True, exist_ok=True)
    rp.write_text(json.dumps(report, ensure_ascii=False, indent=2),
                  encoding="utf-8")
    print(f"Rapor: {rp}")
    if failed:
        print(f"[FAIL] {len(failed)} paket F1 eşiğinin altında: {failed}",
              file=sys.stderr)
        return 1
    print(f"[OK] Tümü F1 >= {args.min_f1}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
