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
from pathlib import Path

from kanitizi.cli import run_audit

from .db import Database, utcnow
from .storage import runs_dir

WORKER_COUNT = 2


class AuditRunner:
    def __init__(self, db: Database, data_root: Path):
        self.db = db
        self.data_root = Path(data_root)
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
        self._workers = [
            threading.Thread(target=self._worker, daemon=True,
                             name=f"kanitizi-worker-{i}")
            for i in range(WORKER_COUNT)]
        for w in self._workers:
            w.start()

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
            result = run_audit(
                pkg["storage_path"],
                out=str(out_root),
                no_llm=True,
                preset_name=run["preset"],
                compare=run["compare_to"] or None,
                brand=run["brand"],
                target_label=pkg["display_name"],
                quiet=True,
                draft_registry=True,
            )
            m = result["manifest"]
            self.db.execute(
                "UPDATE runs SET status='done', engine_run_id=?, verdict=?, "
                "findings_total=?, findings_by_priority=?, finished_at=? "
                "WHERE id=?",
                (result["run_id"], result["verdict"], len(result["findings"]),
                 json.dumps(m.findings_by_priority, ensure_ascii=False),
                 utcnow(), run_id))
        except Exception as exc:
            self.db.execute(
                "UPDATE runs SET status='error', error=?, finished_at=? "
                "WHERE id=?",
                (f"{type(exc).__name__}: {exc}"[:500], utcnow(), run_id))
