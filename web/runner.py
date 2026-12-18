"""Denetim koşucu — kuyruk + işçi iş parçacıkları.

Webden başlatılan denetimler arka planda koşar; durum SQLite'ta izlenir:
  queued → running → done | error
Motor (kanitizi.cli.run_audit) değişmez; web katmanı ona şu argümanları
verir: out=proje koşum klasörü, target_label=paket görüntü adı (sunucu
yolunu raporlardan gizler), no_llm=True (müşteri verisinin dış LLM'e
gönderilmesi açık onay gerektirir — MVP'de kapalı).
"""

from __future__ import annotations

import json
import queue
import threading
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path

from kanitizi.cli import run_audit

from .db import Database, utcnow
from .storage import runs_dir

WORKER_COUNT = 2
DEFAULT_RUN_TIMEOUT_S = 30 * 60      # 30 dk: takılan denetim watchdog güdümlü kurtarılır


class AuditRunner:
    def __init__(self, db: Database, data_root: Path,
                 run_timeout_s: float = DEFAULT_RUN_TIMEOUT_S,
                 watchdog_interval_s: float = 60.0):
        self.db = db
        self.data_root = Path(data_root)
        self.run_timeout_s = run_timeout_s
        self.watchdog_interval_s = watchdog_interval_s
        # Yeniden başlatma kurtarması: kuyruk bellek-içi olduğundan eski
        # 'queued'/'running' koşumlar asla tamamlanmaz. Arayüz sonsuz
        # 'çalışıyor' göstermesin diye dürüstçe hataya çevrilir; kullanıcı
        # koşumu yeniden başlatır. (Çöken koşumun kısmi çıktı klasörü
        # kalabilir — salt-okunur kanıt zaten öncesi/sonrası hash'le
        # taşındığından güvenilirlik etkilenmez.)
        db.execute(
            "UPDATE runs SET status='error', "
            "error='Sunucu yeniden başlatıldı — koşumu yeniden başlatın.', "
            "finished_at=? WHERE status IN ('queued','running')",
            (utcnow(),))
        self._queue: queue.Queue[str] = queue.Queue()
        self._stop = threading.Event()
        self._workers = [
            threading.Thread(target=self._worker, daemon=True,
                             name=f"kanitizi-worker-{i}")
            for i in range(WORKER_COUNT)]
        self._watchdog_thread = threading.Thread(
            target=self._watchdog, daemon=True, name="kanitizi-watchdog")
        for w in self._workers:
            w.start()
        self._watchdog_thread.start()

    def enqueue(self, run_id: str) -> None:
        self.db.execute(
            "UPDATE runs SET status='queued', queued_at=?, error=NULL "
            "WHERE id=?", (utcnow(), run_id))
        self._queue.put(run_id)

    def _worker(self) -> None:
        while True:
            run_id = self._queue.get()
            try:
                self._execute(run_id)
            except Exception:                     # işçi asla ölmez
                traceback.print_exc()
            finally:
                self._queue.task_done()

    def _execute(self, run_id: str) -> None:
        run = self.db.one("SELECT * FROM runs WHERE id=?", (run_id,))
        if not run or run["status"] != "queued":
            return
        pkg = self.db.one("SELECT * FROM packages WHERE id=?",
                          (run["package_id"],))
        if not pkg:
            self.db.execute(
                "UPDATE runs SET status='error', error='paket bulunamadı', "
                "finished_at=? WHERE id=?", (utcnow(), run_id))
            return
        self.db.execute(
            "UPDATE runs SET status='running', started_at=? WHERE id=?",
            (utcnow(), run_id))
        try:
            out_root = runs_dir(self.data_root, run["org_id"],
                                run["project_id"])
            # storage_path veri köküne göredir
            result = run_audit(
                str(self.data_root / pkg["storage_path"]),
                out=str(out_root),
                no_llm=True,
                preset_name=run["preset"],
                compare=run["compare_to"] or None,
                brand=run["brand"],
                target_label=pkg["display_name"],
                quiet=True,
                draft_registry=True,
                allow_file_preset=False,
            )
            m = result["manifest"]
            # Koşullu yazım: watchdog bu koşumu zaman aşımıyla error'a
            # çevirmişse sonuç ÜSTÜNE YAZMAZ (yanlış 'done' durumu engellenir)
            self.db.execute(
                "UPDATE runs SET status='done', engine_run_id=?, verdict=?, "
                "findings_total=?, findings_by_priority=?, finished_at=? "
                "WHERE id=? AND status='running'",
                (result["run_id"], result["verdict"], len(result["findings"]),
                 json.dumps(m.findings_by_priority, ensure_ascii=False),
                 utcnow(), run_id))
        except Exception as exc:
            self.db.execute(
                "UPDATE runs SET status='error', error=?, finished_at=? "
                "WHERE id=? AND status IN ('running','queued')",
                (f"{type(exc).__name__}: {exc}"[:500], utcnow(), run_id))

    # --------------------------------------------------- watchdog
    def _watchdog(self) -> None:
        """Takılan koşumları kurtarır: uzun süredir 'running' olan bir koşum
        (motor çağrısı askıda) işçiyi meşgul tutar; watchdog bunu error'a
        çevirir. İşçi koşumu bitirirse koşullu yazım yüzünden çakışmaz.

        Not: started_at ISO-8601 metindir; eşik de aynı formatta üretilir
        (SQLite'da metin < sayı hiçbir zaman true olmaz — tip tuzağı)."""
        while True:
            if self._stop.wait(self.watchdog_interval_s):
                return
            try:
                cutoff = (datetime.now(timezone.utc)
                          - timedelta(seconds=self.run_timeout_s)
                          ).isoformat(timespec="seconds")
                self.db.execute(
                    "UPDATE runs SET status='error', error=?, finished_at=? "
                    "WHERE status='running' AND started_at < ?",
                    ("koşum zaman aşımı (takılan denetim otomatik "
                     "kurtarıldı — yeniden başlatabilirsiniz)",
                     utcnow(), cutoff))
            except Exception as exc:
                print(f"[kanitizi-watchdog] hata: "
                      f"{type(exc).__name__}: {exc}", flush=True)

    def retry(self, run_id: str) -> None:
        """Hatalı koşumu aynı paket/ön ayarla yeniden kuyruğa alır."""
        self.db.execute(
            "UPDATE runs SET status='queued', error=NULL, verdict=NULL, "
            "findings_total=NULL, started_at=NULL, finished_at=NULL, "
            "queued_at=? WHERE id=? AND status='error'",
            (utcnow(), run_id))
        self._queue.put(run_id)
