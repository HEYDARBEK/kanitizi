"""Office/CSV okuma adaptörleri — yalnızca stdlib (zipfile + ElementTree).

Ticari gerekçe: gerçek SRS'ler Word'de, izlenebilirlik matrisleri Excel'de
yaşar; ofis ayrıştırma sıfır pip bağımlılığıyla çalışır (aracın tamamı için
bkz. requirements.txt). Bulgu satır numaraları için docx'te paragraf/satır
indeksi kullanılır.

Güvenlik (girdi güvensiz kabul edilir):
  - dosya boyutu sınırı (100 MB) ve zip üyesi açılmış boyut sınırı (200 MB)
    → zip bombası / aşırı bellek tüketimi koruması
  - DTD/ENTITY içeren XML reddedilir → XML varlık genişletme (billion
    laughs) saldırısı koruması
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

_MAX_FILE_BYTES = 100 * 1024 * 1024     # disk boyutu sınırı
_MAX_MEMBER_BYTES = 200 * 1024 * 1024   # zip üyesi açılmış boyut sınırı


class OfficeParseError(Exception):
    pass


def _size_guard(path) -> None:
    try:
        size = Path(path).stat().st_size
    except OSError as exc:
        raise OfficeParseError(f"dosya erişilemedi: {exc}") from exc
    if size > _MAX_FILE_BYTES:
        raise OfficeParseError(
            f"dosya çok büyük ({size / 1e6:.0f} MB > 100 MB sınırı)")


def _xml_guard(xml_bytes: bytes) -> None:
    """DTD/varlık tanımı reddi — XML bombası (billion laughs) koruması.

    UTF-8/ASCII yanında UTF-16 LE/BE kodlu XML başlıklarını da tarar.
    """
    head = xml_bytes[:262144]
    if b"<!DOCTYPE" in head or b"<!ENTITY" in head:
        raise OfficeParseError(
            "DTD/varlık tanımı içeren XML reddedildi (güvenlik)")
    # UTF-16 (null baytlı) kaçış koruması
    if b"\x00" in head[:64]:
        ascii_folded = head.replace(b"\x00", b"").upper()
        if b"<!DOCTYPE" in ascii_folded or b"<!ENTITY" in ascii_folded:
            raise OfficeParseError(
                "DTD/varlık tanımı içeren XML reddedildi (güvenlik)")


def _read_member(zf: zipfile.ZipFile, name: str) -> bytes:
    """Akış sınırlı okuma: sahte file_size beyanlı zip bombasına karşı."""
    info = zf.getinfo(name)
    if info.file_size > _MAX_MEMBER_BYTES:
        raise OfficeParseError(
            f"zip üyesi çok büyük: {name} "
            f"({info.file_size / 1e6:.0f} MB > 200 MB sınırı)")
    chunks: list[bytes] = []
    total = 0
    with zf.open(info, "r") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            total += len(chunk)
            if total > _MAX_MEMBER_BYTES:
                raise OfficeParseError(
                    f"zip üyesi açılmış boyut sınırını aşıyor: {name}")
            chunks.append(chunk)
    return b"".join(chunks)


def _xml_member(zf: zipfile.ZipFile, name: str):
    """Boyut + DTD korumalı zip üyesi XML'i ayrıştırır."""
    data = _read_member(zf, name)
    _xml_guard(data)
    try:
        return ET.fromstring(data)
    except ET.ParseError as exc:
        raise OfficeParseError(f"XML bozuk ({name}): {exc}") from exc


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


# ---------------------------------------------------------------- docx
def extract_docx_text(path) -> list[str]:
    """Paragraf ve tablo satırlarını satır listesine döker (belge sırasıyla)."""
    _size_guard(path)
    try:
        with zipfile.ZipFile(path) as zf:
            root = _xml_member(zf, "word/document.xml")
    except (zipfile.BadZipFile, KeyError, OfficeParseError) as exc:
        raise OfficeParseError(f"docx okunamadı: {exc}") from exc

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
        rels = _xml_member(zf, "xl/_rels/workbook.xml.rels")
        for rel in rels:
            rid_to_target[rel.get("Id")] = rel.get("Target", "")
    out: list[tuple[str, str]] = []
    wb = _xml_member(zf, "xl/workbook.xml")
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
        root = _xml_member(zf, "xl/sharedStrings.xml")
    except OfficeParseError:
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


def _parse_sheet_rows(sheet, shared: list[str]) -> list[list[str]]:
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


def extract_xlsx_rows(path) -> list[list[str]]:
    """İlk sayfayı hücre matrisine döker (satır → hücre değerleri).

    Sütun konumu hücrenin 'r' referansından (ör. 'C7') çözülür; seyrek
    satırlarda (boş hücre dosyaya yazılmamışsa) kayma olmaz.
    """
    _size_guard(path)
    try:
        with zipfile.ZipFile(path) as zf:
            sheets = _xlsx_sheets(zf)
            if not sheets:
                raise OfficeParseError("xlsx içinde sayfa bulunamadı")
            shared = _xlsx_shared(zf)
            _, part = sheets[0]
            if part not in zf.namelist():
                raise OfficeParseError(f"sayfa parçası yok: {part}")
            sheet = _xml_member(zf, part)
    except (zipfile.BadZipFile, KeyError, OfficeParseError) as exc:
        raise OfficeParseError(f"xlsx okunamadı: {exc}") from exc

    return _parse_sheet_rows(sheet, shared)


def extract_xlsx_text(path) -> list[str]:
    """Tüm çalışma sayfalarındaki metin satırlarını döker."""
    _size_guard(path)
    try:
        with zipfile.ZipFile(path) as zf:
            sheets = _xlsx_sheets(zf)
            if not sheets:
                raise OfficeParseError("xlsx içinde sayfa bulunamadı")
            shared = _xlsx_shared(zf)
            lines: list[str] = []
            for _sname, part in sheets:
                if part not in zf.namelist():
                    continue
                sheet = _xml_member(zf, part)
                for row in _parse_sheet_rows(sheet, shared):
                    if any(c for c in row):
                        lines.append(" | ".join(c for c in row if c))
            return lines
    except (zipfile.BadZipFile, KeyError, OfficeParseError) as exc:
        raise OfficeParseError(f"xlsx okunamadı: {exc}") from exc


# ---------------------------------------------------------------- csv
def extract_csv_rows(path) -> list[list[str]]:
    _size_guard(path)
    try:
        with open(path, encoding="utf-8-sig", newline="") as fh:
            return [row for row in csv.reader(fh)]
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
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
    _size_guard(path)
    try:
        raw = Path(path).read_bytes()
    except OSError as exc:
        raise OfficeParseError(f"reqif okunamadı: {exc}") from exc
    _xml_guard(raw)
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise OfficeParseError(f"reqif XML bozuk: {exc}") from exc
    lines: list[str] = []
    for el in root.iter():
        if _local(el.tag) == "SPEC-OBJECT":
            text = " ".join(t.strip() for t in el.itertext() if t.strip())
            if text:
                lines.append(text[:2000])
    if not lines:
        lines = [l.strip() for l in raw.decode("utf-8", errors="replace")
                 .splitlines() if l.strip()]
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
