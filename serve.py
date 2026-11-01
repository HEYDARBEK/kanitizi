"""Kanıtİzi yerel web arayüzü.

Kullanım:  python serve.py [--port 8765] [--out output]
Adres:     http://127.0.0.1:8765

Yalnızca 127.0.0.1'e bağlanır (dış erişim yok). Formdan verilen hedef
klasör salt-okunur denetlenir; rapor tarayıcıda gösterilir.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from kanitizi.checks import ALL_CHECKS
from kanitizi.cli import run_audit
from kanitizi.presets import available as available_presets

_SAFE_ID = re.compile(r"^[A-Za-z0-9:_-]+$")
_E = html.escape  # tüm dış kaynaklı dizeler HTML'e kaçışla girer

_CSS = """
body{font-family:'Segoe UI',system-ui,sans-serif;margin:0;padding:24px;color:#1a1a2e;background:#fafafa;}
h1{font-size:1.4rem;margin:0 0 4px;} h2{font-size:1.05rem;margin-top:24px;border-bottom:2px solid #4a6fa5;padding-bottom:4px;}
table{border-collapse:collapse;width:100%;margin:8px 0;font-size:.9rem;}
th,td{border:1px solid #ccc;padding:6px 10px;text-align:left;vertical-align:top;}
th{background:#4a6fa5;color:#fff;}
input[type=text]{width:420px;padding:6px;border:1px solid #ccc;border-radius:4px;}
select{padding:6px;border:1px solid #ccc;border-radius:4px;}
button{background:#4a6fa5;color:#fff;border:none;padding:8px 22px;border-radius:6px;font-size:1rem;cursor:pointer;}
button:hover{background:#3a5a90;}
.verdict-HOLD{background:#c0392b;color:#fff;padding:2px 8px;border-radius:10px;font-weight:700;}
.verdict-OK{background:#1e8449;color:#fff;padding:2px 8px;border-radius:10px;font-weight:700;}
.verdict-INCOMPLETE{background:#b9770e;color:#fff;padding:2px 8px;border-radius:10px;font-weight:700;}
code{background:#eef;padding:1px 4px;border-radius:3px;}
.msg{margin:10px 0;padding:8px 14px;border-left:4px solid #c0392b;background:#fff;}
"""


def _page(title: str, body: str) -> bytes:
    return (f"<!DOCTYPE html><html lang='tr'><head><meta charset='utf-8'>"
            f"<meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{title}</title><style>{_CSS}</style></head>"
            f"<body>{body}</body></html>").encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    out_root = Path("output")

    def log_message(self, fmt, *args):  # konsolu kirletme
        pass

    # ---------------------------------------------------------- GET
    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        if path in ("/", "/index.html"):
            self._send_html(self._home())
        elif path.startswith("/report/"):
            self._serve_run_file(path, "report.html", "text/html; charset=utf-8")
        elif path.startswith("/manifest/"):
            self._serve_run_file(path, "run_manifest.json", "application/json")
        elif path.startswith("/findings/"):
            self._serve_run_file(path, "findings.jsonl", "text/plain; charset=utf-8")
        elif path.startswith("/draft/"):
            self._serve_run_file(path, "registry-draft.yaml",
                                 "text/yaml; charset=utf-8")
        else:
            self._send_html(b"404", 404)

    def _serve_run_file(self, path: str, name: str, ctype: str):
        # '/report/<run_id>' → son parça run_id'dir
        run_id = path.rstrip("/").split("/")[-1]
        if not _SAFE_ID.match(run_id):
            self._send_html(b"404", 404)
            return
        f = self.out_root / run_id / name
        if not f.is_file():
            self._send_html(b"404", 404)
            return
        data = f.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    # ---------------------------------------------------------- POST
    def do_POST(self):
        if urllib.parse.urlparse(self.path).path != "/run":
            self._send_html(b"404", 404)
            return
        length = int(self.headers.get("Content-Length", 0))
        form = urllib.parse.parse_qs(
            self.rfile.read(length).decode("utf-8"), keep_blank_values=True)
        target = (form.get("target", [""])[0] or "").strip().strip('"')
        preset = form.get("preset", ["generic"])[0] or "generic"
        checks = form.get("checks", None)
        no_llm = form.get("llm", ["off"])[0] != "on"
        brand = (form.get("brand", [""])[0] or "").strip()[:80]
        if not target:
            self._send_html(_page("Kanıtİzi", 
                "<div class='msg'>Hedef klasör yolu gerekli.</div>"
                "<p><a href='/'>← geri</a></p>"), 400)
            return
        if not Path(target).is_dir():
            self._send_html(_page("Kanıtİzi",
                f"<div class='msg'>Klasör bulunamadı: "
                f"<code>{_E(target)}</code></div>"
                "<p><a href='/'>← geri</a></p>"), 400)
            return
        try:
            result = run_audit(target, str(self.out_root),
                               checks=checks, no_llm=no_llm,
                               preset_name=preset, quiet=True,
                               draft_registry=True, brand=brand)
        except Exception as exc:
            self._send_html(_page("Kanıtİzi",
                f"<div class='msg'>Koşum hatası: {type(exc).__name__}: {exc}</div>"
                "<p><a href='/'>← geri</a></p>"), 500)
            return
        self.send_response(302)
        self.send_header("Location", f"/report/{result['run_id']}")
        self.end_headers()

    # ---------------------------------------------------------- sayfalar
    def _home(self) -> bytes:
        preset_opts = "".join(
            f"<option value='{p}'{' selected' if p == 'generic' else ''}>{p}</option>"
            for p in available_presets())
        check_boxes = "".join(
            f"<label style='margin-right:14px'><input type='checkbox' "
            f"name='checks' value='{cid}' checked> {cid}</label>"
            for cid in ALL_CHECKS)
        runs = self._runs()
        e = html.escape
        by_target: dict = {}
        for r in runs:
            by_target.setdefault(r.get("target_path", "?"), []).append(r)
        trend_rows = "".join(
            f"<tr><td><code>{e(str(t))}</code></td><td>{len(rs)}</td>"
            f"<td><span class='verdict-{e(str(rs[0].get('verdict', '')))}'>"
            f"{e(str(rs[0].get('verdict', '')))}</span></td>"
            f"<td>{' → '.join(str(x.get('findings_by_priority', {}).get('P0', 0)) for x in reversed(rs[-8:]))}</td></tr>"
            for t, rs in sorted(by_target.items()))
        rows = "".join(
            f"<tr><td><a href='/report/{_E(r['run_id'])}'>{_E(r['run_id'])}</a></td>"
            f"<td>{_E(r.get('started_at', ''))}</td>"
            f"<td><code>{_E(r.get('target_path', ''))}</code></td>"
            f"<td><span class='verdict-{_E(r.get('verdict', ''))}'>"
            f"{_E(r.get('verdict', ''))}</span></td>"
            f"<td>{r.get('findings_total', 0)}</td>"
            f"<td>{_E(r.get('agent_mode', ''))}</td>"
            f"<td>{_E(r.get('preset', ''))}</td>"
            + (f"<td><a href='/draft/{_E(r['run_id'])}'>taslak</a></td>"
               if r.get("registry_draft") else "<td></td>")
            + "</tr>"
            for r in runs)
        body = f"""
<h1>Kanıtİzi <small style='color:#888;font-weight:400'>— kanıtlı izlenebilirlik denetçisi</small></h1>
<h2>Yeni denetim</h2>
<form method='post' action='/run'>
  <p><label>Hedef klasör:<br><input type='text' name='target'
     placeholder='C:\\\\Users\\\\...\\\\paket-klasoru' required></label></p>
  <p><label>Ön ayar: <select name='preset'>{preset_opts}</select></label>
     &nbsp; <label><input type='checkbox' name='llm' value='on'> LLM özeti (Observed)</label></p>
  <p><label>Hazırlayan (white-label):
     <input type='text' name='brand' maxlength='80'
     placeholder='ÖR: ACME Kalite Danışmanlık'></label></p>
  <p>Kontroller: {check_boxes}</p>
  <p><button type='submit'>Denetimi Çalıştır</button>
     <small style='color:#888'>&nbsp;hedef pakete yazılmaz (salt-okunur)</small></p>
</form>
<h2>Geçmiş koşumlar ({len(runs)})</h2>
<table><tr><th>Koşum</th><th>Başlangıç</th><th>Hedef</th>
<th>Karar</th><th>Bulgu</th><th>Ajan</th><th>Ön ayar</th><th>Taslak</th></tr>{rows}</table>
<h2>P0 seyri (hedef başına)</h2>
<table><tr><th>Hedef</th><th>Koşum</th><th>Son karar</th>
<th>P0: eski → yeni</th></tr>{trend_rows}</table>
<p style='color:#888;font-size:.85rem'>CLI eşdeğeri:
<code>python run.py --target &lt;paket&gt;</code></p>"""
        return _page("Kanıtİzi", body)

    def _runs(self) -> list[dict]:
        out = []
        if self.out_root.is_dir():
            for d in self.out_root.iterdir():
                mf = d / "run_manifest.json"
                if mf.is_file():
                    try:
                        out.append(json.loads(mf.read_text(encoding="utf-8")))
                    except (OSError, ValueError):
                        continue
        out.sort(key=lambda m: m.get("run_id", ""), reverse=True)
        return out

    def _send_html(self, data: bytes, code: int = 200):
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def create_server(out_root: str | Path = "output", port: int = 8765):
    Handler.out_root = Path(out_root)
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main() -> int:
    ap = argparse.ArgumentParser(prog="kanitizi-serve",
                                 description="Kanıtİzi yerel web arayüzü")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--out", default="output")
    args = ap.parse_args()
    server = create_server(args.out, args.port)
    print(f"Kanıtİzi arayüzü: http://127.0.0.1:{args.port} "
          f"(çıktı: {args.out}; durdurmak için Ctrl+C)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nKapatıldı.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
