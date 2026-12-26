"""Writes the method help as a Word (.docx) file that follows the layout of the sample help document.

Pure: the file is built in memory from the model made by help_rules.build_document. The package is written with the
standard library only, so no document library is needed in the packaged program.
"""

from __future__ import annotations

import io
import zipfile
from datetime import datetime, timezone
from typing import Any
from xml.sax.saxutils import escape

PAGE_WIDTH = 12240  # US Letter, as in the sample
PAGE_HEIGHT = 15840
MARGIN_LEFT_RIGHT = 1134
TEXT_WIDTH = PAGE_WIDTH - 2 * MARGIN_LEFT_RIGHT

GREEN = "196B24"  # the sample's accent colour for table headers
BAND = "E2EFDA"  # light green for every other row
BORDER = "A6A6A6"
RED = "EE0000"  # the sample marks required fields in red

FONT_BODY = "B Yekan"
FONT_LATIN = "Calibri"
FONT_CODE = "Consolas"

_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def build_docx(model: dict[str, Any]) -> bytes:
    body = _Body()
    body.centered(_run("باسمه تعالی", bold=True), space_after=60)
    body.heading1(model["heading"])
    body.labelled("آدرس سرویس :", model["endpoint"], latin=True)
    body.labelled("نام متد:", model["operation"], latin=True, bold_value=True)
    body.labelled("شرح سرویس :", model["service_description"])

    body.heading2("ورودی‌ها")
    if model["inputs"]:
        body.table(
            ["نام فیلد لاتین", "نام فیلد فارسی", "نوع فیلد", "شرح فیلد"],
            [2300, 2700, 1400, 3572],
            [
                [
                    _cell_runs(row["name"], latin=True),
                    _cell_runs(row["label"], required=row["required"]),
                    _cell_runs(row["type"]),
                    _cell_runs(row["description"]),
                ]
                for row in model["inputs"]
            ],
        )
    else:
        body.plain("این متد ورودی ندارد.")

    body.heading2("خروجی‌ها")
    body.subheading("ساختار خروجی")
    if model["tree_missing"]:
        body.plain("ساختار خروجی هنوز خوانده نشده است. یک بار «دریافت متدها» را بزنید و راهنما را دوباره ذخیره کنید.")
    else:
        for line in model["structure"]:
            body.tree_line(line)
        for section in model["sections"]:
            body.subheading(section["title"])
            body.table(
                ["نام فیلد", "نوع فیلد", "شرح فیلد"],
                [3300, 2100, 4572],
                [
                    [_cell_runs(row["name"], latin=True), _cell_runs(row["type"]), _cell_runs(row["description"])]
                    for row in section["rows"]
                ],
            )

    body.heading2("کدهای نتیجه (ResultCode و ResultMessage)")
    if model["codes"]:
        body.table(
            ["ResultCode", "ResultMessage"],
            [3000, TEXT_WIDTH - 3000],
            [[_cell_runs(item["code"], latin=True), _cell_runs(item["message"])] for item in model["codes"]],
        )
    else:
        body.plain("کدی برای این متد ثبت نشده است.")

    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:document xmlns:w="{_W}" xmlns:r="{_R}"><w:body>{body.xml()}'
        f'<w:sectPr><w:pgSz w:w="{PAGE_WIDTH}" w:h="{PAGE_HEIGHT}"/>'
        f'<w:pgMar w:top="1134" w:right="{MARGIN_LEFT_RIGHT}" w:bottom="709" w:left="{MARGIN_LEFT_RIGHT}" '
        'w:header="720" w:footer="720" w:gutter="0"/></w:sectPr>'
        "</w:body></w:document>"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as package:
        package.writestr("[Content_Types].xml", _CONTENT_TYPES)
        package.writestr("_rels/.rels", _ROOT_RELS)
        package.writestr("docProps/core.xml", _core_properties(model["heading"]))
        package.writestr("word/document.xml", document)
        package.writestr("word/styles.xml", _STYLES)
        package.writestr("word/_rels/document.xml.rels", _DOCUMENT_RELS)
    return buffer.getvalue()


# ----- runs and paragraphs -----

def _is_persian(text: str) -> bool:
    return any("\u0600" <= char <= "\u06FF" for char in text)


def _run(
    text: str,
    *,
    bold: bool = False,
    color: str | None = None,
    size: int = 22,
    latin: bool = False,
    code: bool = False,
) -> str:
    if code:
        fonts = f'<w:rFonts w:ascii="{FONT_CODE}" w:hAnsi="{FONT_CODE}" w:cs="{FONT_CODE}"/>'
    elif latin or not _is_persian(text):
        fonts = f'<w:rFonts w:ascii="{FONT_LATIN}" w:hAnsi="{FONT_LATIN}" w:cs="{FONT_BODY}"/>'
    else:
        fonts = f'<w:rFonts w:cs="{FONT_BODY}"/>'
    props = [fonts]
    if bold:
        props.append("<w:b/><w:bCs/>")
    if color:
        props.append(f'<w:color w:val="{color}"/>')
    props.append(f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>')
    if _is_persian(text) and not latin and not code:
        props.append("<w:rtl/>")
    return f'<w:r><w:rPr>{"".join(props)}</w:rPr><w:t xml:space="preserve">{escape(text)}</w:t></w:r>'


def _paragraph(runs: str, *, style: str | None = None, bidi: bool = True, jc: str | None = None,
               before: int = 0, after: int = 100, keep_next: bool = False) -> str:
    props = []
    if style:
        props.append(f'<w:pStyle w:val="{style}"/>')
    if keep_next:
        props.append("<w:keepNext/>")
    if bidi:
        props.append("<w:bidi/>")
    props.append(f'<w:spacing w:before="{before}" w:after="{after}"/>')
    if jc:
        props.append(f'<w:jc w:val="{jc}"/>')
    return f'<w:p><w:pPr>{"".join(props)}</w:pPr>{runs}</w:p>'


class _Body:
    def __init__(self) -> None:
        self._parts: list[str] = []

    def xml(self) -> str:
        return "".join(self._parts)

    def centered(self, runs: str, space_after: int = 100) -> None:
        self._parts.append(_paragraph(runs, jc="center", after=space_after))

    def heading1(self, text: str) -> None:
        self._parts.append(_paragraph(_run(text, bold=True, size=28), style="Heading1", jc="center", before=120, after=200))

    def heading2(self, text: str) -> None:
        self._parts.append(_paragraph(_run(text, bold=True, size=24, color=GREEN), style="Heading2",
                                      before=240, after=120, keep_next=True))

    def subheading(self, text: str) -> None:
        self._parts.append(_paragraph(_run(text, bold=True, size=22), before=160, after=80, keep_next=True))

    def plain(self, text: str) -> None:
        self._parts.append(_paragraph(_run(text)))

    def labelled(self, label: str, value: str, *, latin: bool = False, bold_value: bool = False,
                 ) -> None:
        runs = _run(label + " ", bold=True) + _run(value, latin=latin or not _is_persian(value), bold=bold_value)
        self._parts.append(_paragraph(runs, after=80))

    def tree_line(self, line: str) -> None:
        self._parts.append(_paragraph(_run(line, size=20, code=True), bidi=False, after=0))

    def table(self, headers: list[str], widths: list[int], rows: list[list[str]]) -> None:
        grid = "".join(f'<w:gridCol w:w="{width}"/>' for width in widths)
        border = f'w:val="single" w:sz="4" w:space="0" w:color="{BORDER}"'
        borders = "".join(f"<w:{side} {border}/>" for side in ("top", "left", "bottom", "right", "insideH", "insideV"))
        xml = [
            # bidiVisual: the table runs right to left, so the first column (the Latin name) is the rightmost one
            "<w:tbl><w:tblPr><w:bidiVisual/>"
            f'<w:tblW w:w="{sum(widths)}" w:type="dxa"/>'
            f"<w:tblBorders>{borders}</w:tblBorders>"
            '<w:tblLayout w:type="fixed"/>'
            '<w:tblLook w:val="04A0" w:firstRow="1" w:lastRow="0" w:firstColumn="0" w:lastColumn="0" w:noHBand="0" w:noVBand="1"/>'
            f"</w:tblPr><w:tblGrid>{grid}</w:tblGrid>"
        ]
        xml.append(self._row(headers, widths, header=True, cells_runs=None))
        for index, cells in enumerate(rows):
            band = BAND if index % 2 == 1 else None
            xml.append(self._row(None, widths, header=False, cells_runs=cells, fill=band))
        xml.append("</w:tbl>")
        self._parts.append("".join(xml))
        self._parts.append(_paragraph("", after=60))  # a table must be followed by a paragraph

    def _row(self, headers, widths, *, header: bool, cells_runs, fill: str | None = None) -> str:
        cells = []
        for index, width in enumerate(widths):
            if header:
                runs = _run(headers[index], bold=True, color="FFFFFF", size=22)
                shade = GREEN
            else:
                runs = cells_runs[index]
                shade = fill
            shading = f'<w:shd w:val="clear" w:color="auto" w:fill="{shade}"/>' if shade else ""
            cells.append(
                f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/>{shading}<w:vAlign w:val="center"/></w:tcPr>'
                f"{_paragraph(runs, after=40)}</w:tc>"
            )
        head = "<w:trPr><w:cantSplit/><w:tblHeader/></w:trPr>" if header else "<w:trPr><w:cantSplit/></w:trPr>"
        return f"<w:tr>{head}{''.join(cells)}</w:tr>"


def _cell_runs(text: str, *, latin: bool = False, required: bool = False) -> str:
    runs = _run(text, latin=latin) if text else ""
    if required:
        runs += _run("*", color=RED, latin=True)
    return runs


# ----- package parts -----

_CONTENT_TYPES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
    '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
    '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
    "</Types>"
)

_ROOT_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
    '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
    "</Relationships>"
)

_DOCUMENT_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
    "</Relationships>"
)

_STYLES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    f'<w:styles xmlns:w="{_W}">'
    '<w:docDefaults><w:rPrDefault><w:rPr>'
    f'<w:rFonts w:ascii="{FONT_LATIN}" w:hAnsi="{FONT_LATIN}" w:cs="{FONT_BODY}"/>'
    '<w:sz w:val="22"/><w:szCs w:val="22"/><w:lang w:val="en-US" w:bidi="fa-IR"/>'
    "</w:rPr></w:rPrDefault></w:docDefaults>"
    '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>'
    '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/>'
    '<w:next w:val="Normal"/><w:qFormat/><w:pPr><w:keepNext/><w:outlineLvl w:val="0"/></w:pPr></w:style>'
    '<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/>'
    '<w:next w:val="Normal"/><w:qFormat/><w:pPr><w:keepNext/><w:outlineLvl w:val="1"/></w:pPr></w:style>'
    "</w:styles>"
)


def _core_properties(title: str) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        f"<dc:title>{escape(title)}</dc:title>"
        f'<dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created>'
        "</cp:coreProperties>"
    )
