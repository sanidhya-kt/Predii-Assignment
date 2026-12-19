"""Read the manual in page order, keeping specification rows intact."""

import re

import pymupdf

from vehicle_specs.models import Passage


def clean(text):
    return " ".join((text or "").split())


def prose_chunks(text):
    lines = []
    for line in text.splitlines():
        line = clean(line)
        if not line or any(marker in line for marker in (
            "Workshop Manual", "Procedure revision date:", "file://", "repair4less"
        )):
            continue
        if sum(map(len, lines)) + len(line) > 650 and lines:
            yield "\n".join(lines)
            lines = lines[-1:]  # Keep the preceding instruction at a chunk boundary.
        lines.append(line)
    if lines:
        yield "\n".join(lines)


def table_rows(table):
    rows = table.extract()
    headers = [clean(cell) for cell in rows[0]]
    if headers[0] not in {"Description", "Item"} or len(headers) < 2:
        return
    kind = "Torque" if "Nm" in headers else "Specification"
    for row in rows[1:]:
        fields = [f"{key}: {clean(value)}" for key, value in zip(headers, row)
                  if key and clean(value) not in {"", "—", "-"}]
        if len(fields) >= 2:
            yield kind + " | " + " | ".join(fields)


def read_manual(path):
    with pymupdf.open(path) as doc:
        section = "Workshop manual"
        for page in doc:
            body = page.rect + (0, 27, 0, -36)  # Exclude printed page numbers and file URLs.
            text = page.get_text(clip=body, sort=True)
            match = re.search(r"SECTION [\w-]+:.*", text)
            if match:
                section = clean(match[0].split("2014 F-150")[0])
            # Some adjacent grids are merged by the PDF table detector. Recover
            # complete torque rows from the aligned text and its actual unit header.
            recovered = set()
            units = []
            for line in text.splitlines():
                cells = line.split()
                if cells[:2] == ["Description", "Nm"]:
                    units = cells[1:]
                    continue
                if not units or not cells:
                    continue
                values = cells[-len(units):]
                if len(cells) <= len(units) or not all(re.fullmatch(r"[0-9.]+|—", v) for v in values):
                    units = []
                    continue
                name = " ".join(cells[:-len(units)])
                fields = [f"{u}: {v}" for u, v in zip(units, values) if v != "—"]
                if fields:
                    row = " | ".join(["Torque", f"Description: {name}", *fields])
                    recovered.add(row)
                    yield Passage(page.number + 1, section, row)
            # Only inspect grids on pages with specification or parts table headings.
            tables = page.find_tables().tables if re.search(
                r"Description|Fill\s+Capacity|Item\s+Specification", text
            ) else []
            top = body.y0
            for table in sorted(tables, key=lambda t: t.bbox[1]):
                rows = list(table_rows(table))
                if not rows:
                    continue
                before = pymupdf.Rect(body.x0, top, body.x1, table.bbox[1])
                for chunk in prose_chunks(page.get_text(clip=before, sort=True)):
                    yield Passage(page.number + 1, section, chunk)
                for row in rows:
                    if row in recovered:
                        continue
                    yield Passage(page.number + 1, section, row)
                top = max(top, table.bbox[3])
            after = pymupdf.Rect(body.x0, top, body.x1, body.y1)
            for chunk in prose_chunks(page.get_text(clip=after, sort=True)):
                yield Passage(page.number + 1, section, chunk)
