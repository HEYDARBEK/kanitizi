"""multipart/form-data ayrıştırıcı — stdlib (cgi modülü 3.13+'ta kaldırıldı).

Protokol: gövde, b'--<boundary>' ayraçlarıyla bölünmüş parçalar;
her parça başlıklar (CRLF CRLF ile ayrılır) + içerikten oluşur.
Parça içeriğinin SONUNDAKI CRLF ayraca aittir, içeriğe değil — ikili
dosya içeriğinde (zip'te CRLF geçebilir) bu ayrım kritiktir.
"""

from __future__ import annotations

import re


class MultipartError(ValueError):
    pass


def _boundary(content_type: str) -> bytes:
    m = re.search(r'boundary="?([^";,]+)"?', content_type or "")
    if not m:
        raise MultipartError("multipart sınırı (boundary) bulunamadı")
    return ("--" + m.group(1)).encode("latin-1")


def parse_multipart(content_type: str, body: bytes
                    ) -> tuple[dict[str, str], list[tuple[str, str, bytes]]]:
    """(alanlar, dosyalar) döner.

    alanlar  : name → değer (metin)
    dosyalar : (alan_adı, dosya_adı, içerik) demetleri
    """
    bnd = _boundary(content_type)
    fields: dict[str, str] = {}
    files: list[tuple[str, str, bytes]] = []
    for seg in body.split(bnd)[1:]:          # ilk dilim preamble'dır
        if seg.startswith(b"--"):            # kapanış ayracı
            break
        if seg.startswith(b"\r\n"):
            seg = seg[2:]
        if seg.endswith(b"\r\n"):
            seg = seg[:-2]
        if not seg:
            continue
        if b"\r\n\r\n" in seg:
            head, content = seg.split(b"\r\n\r\n", 1)
        else:
            head, content = seg, b""
        headers = head.decode("utf-8", "replace")
        nm = re.search(r'name="([^"]*)"', headers)
        if not nm:
            continue
        fn = re.search(r'filename="([^"]*)"', headers)
        if fn and fn.group(1).strip():
            files.append((nm.group(1), fn.group(1), content))
        else:
            fields[nm.group(1)] = content.decode("utf-8", "replace")
    return fields, files
