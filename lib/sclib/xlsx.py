"""A small .xlsx writer: frozen bold header row, filters, wrapped text, real hyperlinks.

Standard library only. Workbooks are written so a screen reader user can work with them: every
data sheet has one header row, sheet names say what the sheet holds, and a link's text is the
thing it points to.
"""

import re
import urllib.parse
import zipfile
from xml.sax.saxutils import escape

# Cell styles (indexes into cellXfs below).
PLAIN, HEADER, WRAP, LINK, TITLE, BOLD = 0, 1, 2, 3, 4, 5


class Link(object):
    def __init__(self, url, text=None):
        self.url, self.text = url, text or url


class Styled(object):
    def __init__(self, text, style):
        self.text, self.style = text, style


def col_letter(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


# Characters XML 1.0 does not allow: C0 controls other than tab, line feed and carriage return,
# and U+FFFE and U+FFFF. A lone surrogate cannot be written as UTF-8, so it becomes U+FFFD.
_ILLEGAL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")
_SURROGATE = re.compile("[\ud800-\udfff]")


def _clean(value):
    return _SURROGATE.sub("\ufffd", _ILLEGAL.sub("", str(value)))


def _text(value):
    return escape(_clean(value)[:32000])


def quote_url(url):
    p = urllib.parse.urlsplit(_clean(url))
    return urllib.parse.urlunsplit((p.scheme, p.netloc, urllib.parse.quote(p.path, safe="/%:@!$&'()*+,;=~"),
                                    urllib.parse.quote(p.query, safe="=&%/:?+,;@!$'()*~"),
                                    urllib.parse.quote(p.fragment, safe="/:#?=&%")))


def sheet_name(name):
    """Excel's limits: 31 characters, none of : \\ / ? * [ ]."""
    return re.sub(r"[:\\/?*\[\]]", "-", _clean(name))[:31]


def cell_xml(ref, value, style):
    if isinstance(value, Styled):
        value, style = value.text, value.style
    if isinstance(value, Link):
        value, style = value.text, LINK
    if isinstance(value, bool):
        value = "yes" if value else "no"
    if isinstance(value, (int, float)):
        return '<c r="%s" s="%d"><v>%s</v></c>' % (ref, style, value)
    return '<c r="%s" t="inlineStr" s="%d"><is><t xml:space="preserve">%s</t></is></c>' % (ref, style, _text(value))


def sheet_xml(header, rows, widths):
    """Returns (sheet XML, [url, ...]); the hyperlinks need a relationships part."""
    links, hyper = [], []
    out = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
           '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
           'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">',
           '<sheetViews><sheetView workbookViewId="0">']
    if header:
        out.append('<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>')
    out.append("</sheetView></sheetViews><cols>")
    for i, w in enumerate(widths):
        out.append('<col min="%d" max="%d" width="%d" customWidth="1"/>' % (i + 1, i + 1, w))
    out.append("</cols><sheetData>")
    for r, row in enumerate(([header] if header else []) + rows, start=1):
        style = HEADER if (header and r == 1) else WRAP
        cells = []
        for c, v in enumerate(row):
            ref = "%s%d" % (col_letter(c), r)
            if isinstance(v, Link) and v.url.startswith("http"):
                links.append(quote_url(v.url))
                hyper.append('<hyperlink ref="%s" r:id="rId%d"/>' % (ref, len(links)))
            cells.append(cell_xml(ref, v, style))
        out.append('<row r="%d">%s</row>' % (r, "".join(cells)))
    out.append("</sheetData>")
    if header:
        out.append('<autoFilter ref="A1:%s%d"/>' % (col_letter(len(header) - 1), len(rows) + 1))
    if hyper:
        out.append("<hyperlinks>%s</hyperlinks>" % "".join(hyper))
    out.append("</worksheet>")
    return "".join(out), links


def write_xlsx(path, sheets, title=None):
    """sheets: list of (name, header or None, rows, column widths). `title` is the document
    title a screen reader announces when the file opens."""
    ns = "http://schemas.openxmlformats.org"
    ct = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
          '<Types xmlns="%s/package/2006/content-types">' % ns,
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
          '<Default Extension="xml" ContentType="application/xml"/>',
          '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-'
          'officedocument.spreadsheetml.sheet.main+xml"/>',
          '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-'
          'officedocument.spreadsheetml.styles+xml"/>']
    if title:
        ct.append('<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-'
                  'package.core-properties+xml"/>')
    wb = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
          '<workbook xmlns="%s/spreadsheetml/2006/main" xmlns:r="%s/officeDocument/2006/relationships">'
          '<sheets>' % (ns, ns)]
    rels = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
            '<Relationships xmlns="%s/package/2006/relationships">' % ns]
    filters = []
    names = [sheet_name(s[0]) for s in sheets]
    for i, (_n, header, rows, _w) in enumerate(sheets, start=1):
        name = names[i - 1]
        ct.append('<Override PartName="/xl/worksheets/sheet%d.xml" ContentType="application/'
                  'vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' % i)
        wb.append('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (escape(name, {'"': "&quot;"}), i, i))
        rels.append('<Relationship Id="rId%d" Type="%s/officeDocument/2006/relationships/worksheet" '
                    'Target="worksheets/sheet%d.xml"/>' % (i, ns, i))
        if header:
            filters.append('<definedName name="_xlnm._FilterDatabase" localSheetId="%d" hidden="1">'
                           "'%s'!$A$1:$%s$%d</definedName>" % (i - 1, escape(name.replace("'", "''")),
                                                               col_letter(len(header) - 1), len(rows) + 1))
    wb.append("</sheets>")
    if filters:
        wb.append("<definedNames>%s</definedNames>" % "".join(filters))
    wb.append("</workbook>")
    rels.append('<Relationship Id="rId%d" Type="%s/officeDocument/2006/relationships/styles" '
                'Target="styles.xml"/></Relationships>' % (len(sheets) + 1, ns))
    ct.append("</Types>")
    styles = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<styleSheet xmlns="%s/spreadsheetml/2006/main">'
              '<fonts count="4"><font><sz val="11"/><name val="Calibri"/></font>'
              '<font><b/><sz val="11"/><name val="Calibri"/></font>'
              '<font><u/><sz val="11"/><color rgb="FF0563C1"/><name val="Calibri"/></font>'
              '<font><b/><sz val="16"/><name val="Calibri"/></font></fonts>'
              '<fills count="3"><fill><patternFill patternType="none"/></fill>'
              '<fill><patternFill patternType="gray125"/></fill>'
              '<fill><patternFill patternType="solid"><fgColor rgb="FFDDEBF7"/><bgColor indexed="64"/>'
              '</patternFill></fill></fills>'
              '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
              '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
              '<cellXfs count="6">'
              '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
              '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1" '
              'applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>'
              '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1">'
              '<alignment vertical="top" wrapText="1"/></xf>'
              '<xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1" applyAlignment="1">'
              '<alignment vertical="top" wrapText="1"/></xf>'
              '<xf numFmtId="0" fontId="3" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
              '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
              '</cellXfs>'
              '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
              '</styleSheet>' % ns)
    root_rels = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                 '<Relationships xmlns="%s/package/2006/relationships"><Relationship Id="rId1" '
                 'Type="%s/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>' % (ns, ns)]
    if title:
        root_rels.append('<Relationship Id="rId2" Type="%s/package/2006/relationships/metadata/'
                         'core-properties" Target="docProps/core.xml"/>' % ns)
    root_rels.append("</Relationships>")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", "".join(ct))
        z.writestr("_rels/.rels", "".join(root_rels))
        if title:
            z.writestr("docProps/core.xml",
                       '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                       '<cp:coreProperties xmlns:cp="%s/package/2006/metadata/core-properties" '
                       'xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>%s</dc:title>'
                       '</cp:coreProperties>' % (ns, _text(title)))
        z.writestr("xl/workbook.xml", "".join(wb))
        z.writestr("xl/_rels/workbook.xml.rels", "".join(rels))
        z.writestr("xl/styles.xml", styles)
        for i, (_name, header, rows, widths) in enumerate(sheets, start=1):
            xml, links = sheet_xml(header, rows, widths)
            z.writestr("xl/worksheets/sheet%d.xml" % i, xml)
            if links:
                z.writestr("xl/worksheets/_rels/sheet%d.xml.rels" % i,
                           '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                           '<Relationships xmlns="%s/package/2006/relationships">%s</Relationships>' % (
                               ns, "".join('<Relationship Id="rId%d" Type="%s/officeDocument/2006/'
                                           'relationships/hyperlink" Target="%s" TargetMode="External"/>'
                                           % (n, ns, escape(u, {'"': "&quot;"}))
                                           for n, u in enumerate(links, start=1))))
