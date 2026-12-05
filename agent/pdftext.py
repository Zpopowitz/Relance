"""A small PDF writer for the one-page School Committee memo.

The text is stored uncompressed so the file can be checked without a PDF library.
"""

from __future__ import annotations


def _escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
        .encode("latin-1", errors="replace")
        .decode("latin-1")
    )


def _wrap(text: str, width: int = 92) -> list[str]:
    lines: list[str] = []
    for raw in text.splitlines():
        if not raw.strip():
            lines.append("")
            continue
        words = raw.split()
        current = ""
        for word in words:
            piece = word if not current else f"{current} {word}"
            if len(piece) <= width:
                current = piece
            else:
                if current:
                    lines.append(current)
                current = word
        if current:
            lines.append(current)
    return lines


def text_to_pdf(text: str) -> bytes:
    """Letter-size PDF. Extra lines flow onto another page instead of being cut."""
    wrapped = _wrap(text)
    per_page = 48
    chunks = [wrapped[index : index + per_page] for index in range(0, len(wrapped), per_page)] or [[]]
    font_id = 3
    objects: list[bytes] = [b""]  # 1-based
    page_ids = []
    content_ids = []
    next_id = 4
    for _ in chunks:
        page_ids.append(next_id)
        content_ids.append(next_id + 1)
        next_id += 2
    objects = [b""] * (next_id)
    objects[font_id] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
    kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
    objects[2] = f"<< /Type /Pages /Count {len(page_ids)} /Kids [{kids}] >>".encode()
    objects[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
    for chunk, page_id, content_id in zip(chunks, page_ids, content_ids):
        commands = ["BT", "/F1 11 Tf", "54 750 Td", "14 TL"]
        first = True
        for line in chunk:
            if first:
                commands.append(f"({_escape(line)}) Tj")
                first = False
            else:
                commands.append("T*")
                commands.append(f"({_escape(line)}) Tj")
        commands.append("ET")
        stream = "\n".join(commands).encode("latin-1", errors="replace")
        objects[content_id] = (
            f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream"
        )
        objects[page_id] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Contents {content_id} 0 R /Resources << /Font << /F1 {font_id} 0 R >> >> >>"
        ).encode()
    binary = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, body in enumerate(objects[1:], start=1):
        offsets.append(len(binary))
        binary.extend(f"{index} 0 obj\n".encode())
        binary.extend(body)
        binary.extend(b"\nendobj\n")
    xref = len(binary)
    binary.extend(f"xref\n0 {len(objects)}\n".encode())
    binary.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        binary.extend(f"{offset:010d} 00000 n \n".encode())
    binary.extend(
        f"trailer << /Size {len(objects)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return bytes(binary)
