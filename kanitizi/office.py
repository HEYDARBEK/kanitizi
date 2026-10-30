"""Office/CSV okuma adaptörleri — yalnızca stdlib (zipfile + ElementTree).

Ticari gerekçe: gerçek SRS'ler Word'de, izlenebilirlik matrisleri Excel'de
yaşar; ürün sıfır pip bağımlılığıyla bunları okuyabilmelidir.
Bulgu satır numaraları için docx'te paragraf/satır indeksi kullanılır.
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path


class OfficeParseError(Exception):
    pass


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


# ---------------------------------------------------------------- docx
def extract_docx_text(path) -> list[str]:
    """Paragraf ve tablo satırlarını satır listesine döker (belge sırasıyla)."""
    try:
        with zipfile.ZipFile(path) as zf:
            xml_bytes = zf.read("word/document.xml")
    except (zipfile.BadZipFile, KeyError) as exc:
        raise OfficeParseError(f"docx okunamadı: {exc}") from exc
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise OfficeParseError(f"docx XML bozuk: {exc}") from exc

    def para_text(p) -> str:
        return "".join(t.text or "" for t in p.iter() if _local(t.tag) == "t").strip()

    lines: list[str] = []
    body = None
    for el in root.iter():
        if _local(el.tag) == "body":
            body = el
            break
    if body is None:
        return lines
    for child in body:
        name = _local(child.tag)
        if name == "p":
            txt = para_text(child)
            if txt:
                lines.append(txt)
        elif name == "tbl":
            for tr in child:
                if _local(tr.tag) != "tr":
                    continue
                cells = []
                for tc in tr:
                    if _local(tc.tag) != "tc":
                        continue
                    cells.append(" ".join(
                        para_text(p) for p in tc if _local(p.tag) == "p").strip())
                row = " | ".join(c for c in cells if c)
                if row:
                    lines.append(row)
    return lines


# ---------------------------------------------------------------- xlsx
def _xlsx_sheets(zf: zipfile.ZipFile) -> list[tuple[str, str]]:
    """(sayfa adı, xml yolu) listesi; rels üzerinden çözümler."""
    ns_r = "{http://schemas.openxmlformats.org/package/2006/relationships}"
    rid_to_target: dict[str, str] = {}
    if "xl/_rels/workbook.xml.rels" in zf.namelist():
        rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        for rel in rels:
            rid_to_target[rel.get("Id")] = rel.get("Target", "")
    out: list[tuple[str, str]] = []
    wb = ET.fromstring(zf.read("xl/workbook.xml"))
    for sheet in wb.iter():
        if _local(sheet.tag) != "sheet":
            continue
        rid = sheet.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
        target = rid_to_target.get(rid or "", "")
        if target:
            part = target if target.startswith("xl/") else "xl/" + target.lstrip("/")
            out.append((sheet.get("name", "Sheet"), part))
    return out


def _xlsx_shared(zf: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in zf.namelist():
        return []
    try:
        root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
    except ET.ParseError:
        return []
    out: list[str] = []
    for si in root:
        if _local(si.tag) != "si":
            continue
        out.append("".join(t.text or "" for t in si.iter() if _local(t.tag) == "t"))
    return out


def _col_index(letters: str) -> int:
    """'BC' → 1 (0 tabanlı sütun indeksi)."""
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def extract_xlsx_rows(path) -> list[list[str]]:
    """İlk sayfayı hücre matrisine döker (satır → hücre değerleri).

    Sütun konumu hücrenin 'r' referansından (ör. 'C7') çözülür; seyrek
    satırlarda (boş hücre dosyaya yazılmamışsa) kayma olmaz.
    """
    try:
        with zipfile.ZipFile(path) as zf:
            sheets = _xlsx_sheets(zf)
            if not sheets:
                raise OfficeParseError("xlsx içinde sayfa bulunamadı")
            shared = _xlsx_shared(zf)
            _, part = sheets[0]
            if part not in zf.namelist():
                raise OfficeParseError(f"sayfa parçası yok: {part}")
            sheet = ET.fromstring(zf.read(part))
    except (zipfile.BadZipFile, ET.ParseError) as exc:
        raise OfficeParseError(f"xlsx okunamadı: {exc}") from exc

    rows: list[list[str]] = []
    for row in sheet.iter():
        if _local(row.tag) != "row":
            continue
        cells: dict[int, str] = {}
        for c in row:
            if _local(c.tag) != "c":
                continue
            ref = c.get("r") or ""
            m = re.match(r"([A-Z]+)", ref)
            idx = _col_index(m.group(1)) if m else len(cells)
            ctype = c.get("t")
            if ctype == "s":
                v = next((v.text for v in c if _local(v.tag) == "v"), None)
                try:
                    val = shared[int(v)] if v is not None else ""
                except (ValueError, IndexError):
                    val = ""
            elif ctype == "inlineStr":
                val = "".join(t.text or "" for t in c.iter()
                              if _local(t.tag) == "t")
            else:
                v = next((v.text for v in c if _local(v.tag) == "v"), "")
                val = v or ""
            cells[idx] = (val or "").strip()
        if cells:
            width = max(cells) + 1
            rows.append([cells.get(i, "") for i in range(width)])
        else:
            rows.append([])
    return rows


def extract_xlsx_text(path) -> list[str]:
    return [" | ".join(c for c in row if c) for row in extract_xlsx_rows(path)
            if any(c for c in row)]


# ---------------------------------------------------------------- csv
def extract_csv_rows(path) -> list[list[str]]:
    try:
        with open(path, encoding="utf-8-sig", newline="") as fh:
            return [row for row in csv.reader(fh)]
    except (OSError, UnicodeDecodeError) as exc:
        raise OfficeParseError(f"csv okunamadı: {exc}") from exc


def extract_csv_text(path) -> list[str]:
    return [" | ".join(c for c in row if c) for row in extract_csv_rows(path)
            if any(c for c in row)]


# ---------------------------------------------------------------- reqif
def reqif_lines(path) -> list[str]:
    """.reqif (OMG ReqIF XML) → SPEC-OBJECT başına bir satır.

    DOORS/Jama dünyasına köprü: dışa aktarılan .reqif dosyalarındaki
    gereksinim nesneleri (tanımlayıcı + metin değerleri) satıra dökülür;
    id taraması (ids.ID_TOKEN) gerisini halleder. SPEC-OBJECT yoksa
    ham satırlara düşer.
    """
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as exc:
        raise OfficeParseError(f"reqif XML bozuk: {exc}") from exc
    lines: list[str] = []
    for el in root.iter():
        if _local(el.tag) == "SPEC-OBJECT":
            text = " ".join(t.strip() for t in el.itertext() if t.strip())
            if text:
                lines.append(text[:2000])
    if not lines:
        try:
            raw = Path(path).read_bytes().decode("utf-8", errors="replace")
        except OSError as exc:
            raise OfficeParseError(f"reqif okunamadı: {exc}") from exc
        lines = [l.strip() for l in raw.splitlines() if l.strip()]
    return lines


def text_lines_for(path) -> list[str]:
    """Uzantıya göre metin satırları döker (dispatcher)."""
    p = str(path).lower()
    if p.endswith(".docx"):
        return extract_docx_text(path)
    if p.endswith(".xlsx"):
        return extract_xlsx_text(path)
    if p.endswith(".csv"):
        return extract_csv_text(path)
    if p.endswith(".reqif"):
        return reqif_lines(path)
    return []
