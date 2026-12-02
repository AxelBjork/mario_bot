"""Shared layout for the printable bench assembly guide."""
from pathlib import Path

import pymupdf as pdf

INK = (.09, .16, .24)
SECONDARY = (.25, .33, .42)
ACCENT = (.06, .37, .59)
LINE = (.85, .89, .93)
PANEL = (.95, .97, .99)
AMBER = (.50, .30, .055)
WARM = (.99, .95, .86)
WHITE = (1, 1, 1)
FONTS = Path("/usr/share/fonts/truetype/dejavu")


class Guide:
    width, height = pdf.paper_size("a4")
    margin = 38
    inner = width - 2 * margin

    def __init__(self):
        self.document = pdf.open()
        self.icons = {}
        self.regular = pdf.Font(fontfile=str(FONTS / "DejaVuSans.ttf"))
        self.bold = pdf.Font(fontfile=str(FONTS / "DejaVuSans-Bold.ttf"))
        self.outline = []
        self.links = []

    def page(self, name):
        p = self.document.new_page(width=self.width, height=self.height)
        p.insert_font(fontname="guide", fontbuffer=self.regular.buffer)
        p.insert_font(fontname="guideBold", fontbuffer=self.bold.buffer)
        self.outline.append([1, name, p.number + 1])
        self.rule(p, 802)
        self.text(p, self.margin, 820, "LEGO 72037  /  TECHNIC RC REVISION", 8, SECONDARY, True)
        label = f"{p.number + 1:02d}"
        self.text(p, self.width - self.margin - self.bold.text_length(label, 9), 820,
                  label, 9, SECONDARY, True)
        return p

    def text(self, page, x, y, value, size=11, color=INK, bold=False):
        font = self.bold if bold else self.regular
        if x + font.text_length(value, size) > self.width - self.margin + .1:
            raise ValueError(f"Text exceeds the page margin on page {page.number + 1}: {value!r}")
        page.insert_text((x, y), value, fontsize=size,
                         fontname="guideBold" if bold else "guide", color=color)

    def wrap(self, text, size, width, bold=False):
        font = self.bold if bold else self.regular
        word_lines = []
        current = ""
        for word in text.split():
            sentence = f"{current} {word}" if current else word
            if current and font.text_length(sentence, size) > width:
                word_lines.append(current)
                current = word
            else:
                current = sentence
        if current:
            word_lines.append(current)
        return word_lines

    def paragraph(self, page, x, y, value, width, size=11, leading=15,
                  color=INK, bold=False):
        for line in self.wrap(value, size, width, bold):
            self.text(page, x, y, line, size, color, bold)
            y += leading
        return y

    def rule(self, p, y):
        p.draw_line((self.margin, y), (self.width - self.margin, y), color=LINE, width=.7)

    def heading(self, p, section, label, title):
        self.text(p, self.margin, 54, section.upper(), 10, ACCENT, True)
        length = self.bold.text_length(label, 10)
        self.text(p, self.width - self.margin - length, 54, label, 10, SECONDARY, True)
        self.text(p, self.margin, 91, title, 26, INK, True)

    def box(self, p, top, value, warning=False):
        width = self.inner - 26
        lines = self.wrap(value, 10, width)
        height = 16 + 14 * len(lines)
        p.draw_rect(pdf.Rect(self.margin, top, self.width - self.margin, top + height),
                    color=None, fill=WARM if warning else PANEL)
        self.paragraph(p, self.margin + 12, top + 16, value, width, 10, 14,
                       AMBER if warning else SECONDARY)
        return top + height

    def images(self, p, images, top, height):
        gap = 12
        tile = (self.inner - gap * (len(images) - 1)) / len(images)
        for index, (image, caption) in enumerate(images):
            x = self.margin + index * (tile + gap)
            p.draw_rect(pdf.Rect(x, top, x + tile, top + height), color=LINE, fill=PANEL, width=.6)
            p.insert_image(pdf.Rect(x + 2, top + 2, x + tile - 2, top + height - 19), stream=image)
            self.text(p, x + 8, top + height - 5, caption, 8.6, SECONDARY)
        return top + height

    def contents(self, p, top, rows):
        col_width = (self.inner - 18) / 2
        for index, (section, steps, target) in enumerate(rows):
            col, row = index % 2, index // 2
            x, y = self.margin + col * (col_width + 18), top + row * 30
            self.text(p, x, y, section, 10.2, INK, True)
            self.text(p, x, y + 13, steps, 8.8, SECONDARY)
            self.links.append((p.number,
                               {"kind": pdf.LINK_GOTO,
                                "from": pdf.Rect(x, y - 11, x + col_width, y + 15),
                                "page": target}))

    def write(self, destination):
        for page, link in self.links:
            self.document[page].insert_link(link)
        self.document.set_toc(self.outline)
        self.document.set_metadata({"title": "LEGO 72037 RC chassis assembly",
                                    "subject": "Technic conversion assembly preview with two rear reductions",
                                    "author": "Mario Bot project",
                                    "keywords": "72037, LEGO, LDraw, Technic, assembly, BuWizz"})
        self.document.subset_fonts()
        self.document.save(destination, deflate=True, garbage=4)
