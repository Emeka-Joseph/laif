"""A small PDF writer, for lists the office prints or passes on.

Like xlsx.py, it saves the server from needing another package. It lays plain
text down an A4 page, wraps it, starts new pages and numbers them. The font
(DejaVu Sans, free to share: data/DejaVuSans-LICENSE.txt) travels inside the
file, so names and prayers in Yoruba, Igbo, French or Greek print as typed.
A character the font lacks, such as Hindi, prints as a question mark, and
emoji are left out.
"""

import io
import os
import struct
import unicodedata
import zlib
from functools import lru_cache

_FONT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "DejaVuSans.ttf")

PAGE_WIDTH, PAGE_HEIGHT = 595.28, 841.89
MARGIN = 54
BLACK, GREY, NAVY, CRIMSON = (0.13, 0.15, 0.18), (0.45, 0.45, 0.45), (0.06, 0.19, 0.31), (0.66, 0.12, 0.18)


class _Font:
    """The few measurements a PDF needs, read out of a TrueType file."""

    def __init__(self, path):
        with open(path, "rb") as handle:
            data = handle.read()
        tables = {}
        for index in range(struct.unpack(">H", data[4:6])[0]):
            tag, _sum, start, length = struct.unpack(">4sLLL", data[12 + index * 16:28 + index * 16])
            tables[tag.decode("ascii")] = data[start:start + length]

        self.scale = 1000 / struct.unpack(">H", tables["head"][18:20])[0]
        self.box = [round(v * self.scale) for v in struct.unpack(">4h", tables["head"][36:44])]
        self.ascent, self.descent = (round(v * self.scale) for v in struct.unpack(">2h", tables["hhea"][4:8]))
        measured = struct.unpack(">H", tables["hhea"][34:36])[0]
        self._advances = [struct.unpack(">H", tables["hmtx"][i * 4:i * 4 + 2])[0] for i in range(measured)]
        self.glyphs = self._read_cmap(tables["cmap"])
        self.length = len(data)
        self.packed = zlib.compress(data, 9)

    @staticmethod
    def _read_cmap(cmap):
        """{character code: glyph number}, from the fullest table there is."""
        found = {}
        for index in range(struct.unpack(">H", cmap[2:4])[0]):
            start = struct.unpack(">L", cmap[8 + index * 8:12 + index * 8])[0]
            table = cmap[start:]
            kind = struct.unpack(">H", table[:2])[0]
            if kind == 12:
                for group in range(struct.unpack(">L", table[12:16])[0]):
                    first, last, glyph = struct.unpack(">3L", table[16 + group * 12:28 + group * 12])
                    found.update({code: glyph + code - first for code in range(first, last + 1)})
            elif kind == 4:
                count = struct.unpack(">H", table[6:8])[0] // 2
                read = lambda at: struct.unpack(f">{count}H", table[at:at + count * 2])  # noqa: E731
                ends, starts = read(14), read(16 + count * 2)
                deltas, ranges = read(16 + count * 4), read(16 + count * 6)
                for segment in range(count):
                    for code in range(starts[segment], min(ends[segment], 0xFFFE) + 1):
                        if ranges[segment]:
                            at = (16 + count * 6 + segment * 2 + ranges[segment]
                                  + (code - starts[segment]) * 2)
                            glyph = struct.unpack(">H", table[at:at + 2])[0]
                            glyph = (glyph + deltas[segment]) & 0xFFFF if glyph else 0
                        else:
                            glyph = (code + deltas[segment]) & 0xFFFF
                        if glyph:
                            found.setdefault(code, glyph)
        return found

    def width(self, glyph):
        return self._advances[min(glyph, len(self._advances) - 1)] * self.scale


@lru_cache(maxsize=1)
def _font():
    return _Font(_FONT)


def _printable(text):
    """The text as the font can draw it."""
    glyphs, kept = _font().glyphs, []
    for char in unicodedata.normalize("NFC", str(text or "").replace("\t", "    ")):
        category = unicodedata.category(char)
        if category in ("Cc", "Cf", "Cs", "Co", "Cn") or "\ufe00" <= char <= "\ufe0f":
            continue
        if ord(char) in glyphs and not 0x1F000 <= ord(char) <= 0x1FFFF:
            kept.append(char)
        elif category not in ("So", "Sk", "Mn") and not 0x1F000 <= ord(char) <= 0x1FFFF:
            kept.append("?")
    return "".join(kept)


class Document:
    """Text laid down the page from the top, one block after another."""

    def __init__(self, title):
        self.title = title
        self._pages = [[]]
        self._y = PAGE_HEIGHT - MARGIN
        self._used = {}

    # ---- Laying out ----

    def _measure(self, text, size):
        font = _font()
        return sum(font.width(font.glyphs[ord(c)]) for c in text) * size / 1000

    def _wrap(self, text, size, room):
        """Break a passage into lines no wider than `room`."""
        lines = []
        for paragraph in str(text or "").replace("\r\n", "\n").split("\n"):
            line = ""
            for word in _printable(paragraph).split(" "):
                attempt = f"{line} {word}" if line else word
                if self._measure(attempt, size) <= room:
                    line = attempt
                    continue
                if line:
                    lines.append(line)
                # A word wider than the page is cut where it must be.
                while self._measure(word, size) > room:
                    cut = next(n for n in range(len(word), 0, -1)
                               if n == 1 or self._measure(word[:n], size) <= room)
                    lines.append(word[:cut])
                    word = word[cut:]
                line = word
            lines.append(line)
        return lines

    def keep_together(self, height):
        """Start a new page unless this much room is left on the present one."""
        if self._y - height < MARGIN + 14:
            self._pages.append([])
            self._y = PAGE_HEIGHT - MARGIN

    def space(self, height):
        self._y -= height

    def rule(self):
        self._pages[-1].append(f"0.85 0.83 0.78 RG 0.6 w {MARGIN} {self._y:.2f} m "
                               f"{PAGE_WIDTH - MARGIN:.2f} {self._y:.2f} l S")

    def text(self, text, size=10.5, colour=BLACK, bold=False, indent=0, leading=1.5):
        """A passage, wrapped, carrying on over the page when it must."""
        for line in self._wrap(text, size, PAGE_WIDTH - 2 * MARGIN - indent):
            self.keep_together(size * leading)
            self._y -= size * leading
            if line:
                self._draw(self._pages[-1], line, MARGIN + indent, self._y, size, colour, bold)

    def _draw(self, page, line, x, y, size, colour, bold=False):
        font, codes = _font(), []
        for char in line:
            glyph = font.glyphs[ord(char)]
            self._used[glyph] = char
            codes.append(f"{glyph:04X}")
        r, g, b = colour
        # Bold is the same letters with a hairline drawn round them.
        weight = f"2 Tr {size * 0.035:.2f} w {r} {g} {b} RG" if bold else "0 Tr"
        page.append(f"BT {r} {g} {b} rg {weight} /F1 {size} Tf {x:.2f} {y:.2f} Td <{''.join(codes)}> Tj ET")

    # ---- Writing the file ----

    def render(self):
        """The finished file's bytes."""
        for number, page in enumerate(self._pages, start=1):
            label = _printable(f"{self.title}  ·  Page {number} of {len(self._pages)}")
            self._draw(page, label, (PAGE_WIDTH - self._measure(label, 8)) / 2, MARGIN - 22, 8, GREY)

        font = _font()
        objects = []

        def add(body, stream=None):
            if stream is not None:
                body = body[:-2] + f" /Length {len(stream)} >>"
                objects.append(body.encode("ascii") + b"\nstream\n" + stream + b"\nendstream")
            else:
                objects.append(body.encode("ascii"))
            return len(objects)

        widths = " ".join(f"{glyph} [{font.width(glyph):.0f}]" for glyph in sorted(self._used))
        names = [f"<{glyph:04X}> <{char.encode('utf-16-be').hex().upper()}>"
                 for glyph, char in sorted(self._used.items())]
        # What each glyph means, so the text can be searched and copied.
        meaning = ("/CIDInit /ProcSet findresource begin 12 dict begin begincmap "
                   "/CMapName /Adobe-Identity-UCS def /CMapType 2 def "
                   "1 begincodespacerange <0000> <FFFF> endcodespacerange\n"
                   + "\n".join(f"{len(names[i:i + 100])} beginbfchar\n" + "\n".join(names[i:i + 100])
                               + "\nendbfchar" for i in range(0, len(names), 100))
                   + "\nendcmap CMapName currentdict /CMap defineresource pop end end")

        file_id = add(f"<< /Filter /FlateDecode /Length1 {font.length} >>", font.packed)
        described = add("<< /Type /FontDescriptor /FontName /DejaVuSans /Flags 32 "
                        f"/FontBBox [{' '.join(map(str, font.box))}] /ItalicAngle 0 /Ascent {font.ascent} "
                        f"/Descent {font.descent} /CapHeight 729 /StemV 80 /FontFile2 {file_id} 0 R >>")
        letters = add("<< /Type /Font /Subtype /CIDFontType2 /BaseFont /DejaVuSans "
                      "/CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> "
                      f"/FontDescriptor {described} 0 R /CIDToGIDMap /Identity /DW 600 /W [{widths}] >>")
        unicode_id = add("<< /Filter /FlateDecode >>", zlib.compress(meaning.encode("ascii")))
        font_id = add("<< /Type /Font /Subtype /Type0 /BaseFont /DejaVuSans /Encoding /Identity-H "
                      f"/DescendantFonts [{letters} 0 R] /ToUnicode {unicode_id} 0 R >>")

        tree = len(objects) + 2 * len(self._pages) + 1
        kids = []
        for page in self._pages:
            content = add("<< /Filter /FlateDecode >>", zlib.compress("\n".join(page).encode("ascii")))
            kids.append(add(f"<< /Type /Page /Parent {tree} 0 R /MediaBox [0 0 {PAGE_WIDTH} {PAGE_HEIGHT}] "
                            f"/Resources << /Font << /F1 {font_id} 0 R >> >> /Contents {content} 0 R >>"))
        add(f"<< /Type /Pages /Count {len(kids)} /Kids [{' '.join(f'{kid} 0 R' for kid in kids)}] >>")
        catalogue = add(f"<< /Type /Catalog /Pages {tree} 0 R /ViewerPreferences << /DisplayDocTitle true >> >>")
        info = add(f"<< /Title <FEFF{self.title.encode('utf-16-be').hex().upper()}> >>")

        out, places = io.BytesIO(), []
        out.write(b"%PDF-1.5\n%\xe2\xe3\xcf\xd3\n")
        for number, body in enumerate(objects, start=1):
            places.append(out.tell())
            out.write(f"{number} 0 obj\n".encode("ascii") + body + b"\nendobj\n")
        start = out.tell()
        out.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii"))
        out.write(b"".join(f"{place:010d} 00000 n \n".encode("ascii") for place in places))
        out.write(f"trailer\n<< /Size {len(objects) + 1} /Root {catalogue} 0 R /Info {info} 0 R >>\n"
                  f"startxref\n{start}\n%%EOF\n".encode("ascii"))
        return out.getvalue()
