# -*- coding: utf-8 -*-
"""KOVAN ofis donusturucu (ofis_donustur.py, space_ofis.py, metin_donustur ofis yolu) testleri.

Tum sentetik dosyalar (xlsx/pptx/csv/html/epub/ipynb) stdlib zip + XML ile uretilir;
B yolu (openpyxl, python-pptx, ...) ve A yolu (sys.modules'tan bloklanmis) ayni
temel icerigi vermelidir. GPU/LLM/ag yoktur; gecici space'ler kullanilir.

Kosu (runtime kokunden):
  python -m unittest tests.test_ofis -v
"""
import contextlib
import csv
import datetime
import importlib.util
import io
import json
import os
import re
import shutil
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock
from xml.sax.saxutils import escape as xml_esc, quoteattr

RUNTIME = Path(__file__).resolve().parent.parent
SCRIPTS = RUNTIME / "scripts"
OFIS = SCRIPTS / "ofis_donustur.py"
SPACE_OFIS = SCRIPTS / "space_ofis.py"
METIN = SCRIPTS / "metin_donustur.py"

_env_tmp = os.environ.get("KOVAN_TEST_TMP", "")
_temp_base = Path(_env_tmp) if (_env_tmp and Path(_env_tmp).is_dir()) else Path(tempfile.gettempdir())

B_KUTUPHANELER = ("openpyxl", "pptx", "docx", "mammoth", "calamine", "python_calamine")
_YOK = object()

NS_SS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS_PR = "http://schemas.openxmlformats.org/package/2006/relationships"
NS_CT = "http://schemas.openxmlformats.org/package/2006/content-types"
NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS_P = "http://schemas.openxmlformats.org/presentationml/2006/main"


def load_mod(ad, yol):
    spec = importlib.util.spec_from_file_location(ad, str(yol))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def make_temp_dir(prefix="ofis_test_"):
    return Path(tempfile.mkdtemp(prefix=prefix, dir=str(_temp_base)))


def make_space(root: Path) -> Path:
    for sub in ("sources/raw/rejected", "cleaned", "outputs/logs", "index"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    return root


@contextlib.contextmanager
def bloklu(adlar=B_KUTUPHANELER):
    """B yolu kutuphanelerini gecici olarak import edilemez yap (A yolu testi)."""
    kayit = {}
    for ad in adlar:
        kayit[ad] = sys.modules.get(ad, _YOK)
        sys.modules[ad] = None
    try:
        yield
    finally:
        for ad, eski in kayit.items():
            if eski is _YOK:
                sys.modules.pop(ad, None)
            else:
                sys.modules[ad] = eski


def page_markers(text: str) -> list:
    parts = re.split(r"<!--\s*s\.(\d+)\s*-->", text)
    return [(int(parts[i]), parts[i + 1].strip()) for i in range(1, len(parts) - 1, 2)]


def bloklar(text: str) -> list:
    return [b for _n, b in page_markers(text)]


def _cl(n: int) -> str:
    s = ""
    while n > 0:
        n, k = divmod(n - 1, 26)
        s = chr(65 + k) + s
    return s


# --------------------------------------------------------------------------- #
# Sentetik XLSX (ham OOXML; openpyxl ve stdlib A yolu okur)
# --------------------------------------------------------------------------- #
def _xdr_chart_anchor(n: int, rid: str) -> str:
    return ('<xdr:twoCellAnchor><xdr:from><xdr:col>8</xdr:col><xdr:colOff>0</xdr:colOff>'
            f'<xdr:row>{n}</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from>'
            '<xdr:to><xdr:col>14</xdr:col><xdr:colOff>0</xdr:colOff>'
            f'<xdr:row>{n + 15}</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to>'
            f'<xdr:graphicFrame macro=""><xdr:nvGraphicFramePr><xdr:cNvPr id="{100 + n}" name="Grafik {n}"/>'
            '<xdr:cNvGraphicFramePr/></xdr:nvGraphicFramePr>'
            '<xdr:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/></xdr:xfrm>'
            '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/chart">'
            f'<c:chart xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" r:id="{rid}"/>'
            '</a:graphicData></a:graphic></xdr:graphicFrame><xdr:clientData/></xdr:twoCellAnchor>')


def _xdr_pic_anchor(n: int, rid: str, descr: str = "", ad: str = "") -> str:
    def _attr(s):
        return xml_esc(str(s), {'"': "&quot;"})
    return ('<xdr:twoCellAnchor><xdr:from><xdr:col>8</xdr:col><xdr:colOff>0</xdr:colOff>'
            f'<xdr:row>{20 + n}</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from>'
            '<xdr:to><xdr:col>12</xdr:col><xdr:colOff>0</xdr:colOff>'
            f'<xdr:row>{30 + n}</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to>'
            f'<xdr:pic><xdr:nvPicPr><xdr:cNvPr id="{200 + n}" name="{_attr(ad or ("Resim %d" % n))}" descr="{_attr(descr)}"/>'
            '<xdr:cNvPicPr/></xdr:nvPicPr><xdr:blipFill>'
            f'<a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></xdr:blipFill>'
            '<xdr:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="952500" cy="952500"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></xdr:spPr></xdr:pic>'
            '<xdr:clientData/></xdr:twoCellAnchor>')


def _chart_xml_fixture(g: dict) -> str:
    """Test icin c:chartSpace XML (bar/line/pie; strCache + numCache onbellekli)."""
    tur = g.get("tur", "bar")
    tag = {"bar": "barChart", "line": "lineChart", "pie": "pieChart"}.get(tur, "barChart")
    kats = g.get("kats") or []
    seriler = g.get("seriler") or []
    kat_xml = ('<c:cat><c:strRef><c:f>Sayfa1!$A$2</c:f>'
               f'<c:strCache><c:ptCount val="{len(kats)}"/>'
               + "".join(f'<c:pt idx="{i}"><c:v>{xml_esc(str(k))}</c:v></c:pt>' for i, k in enumerate(kats))
               + "</c:strCache></c:strRef></c:cat>")
    ser_xml = []
    for si, (ad, degerler) in enumerate(seriler):
        ser_xml.append(
            f'<c:ser><c:idx val="{si}"/><c:order val="{si}"/>'
            f'<c:tx><c:strRef><c:f>Sayfa1!${_cl(si + 2)}$1</c:f><c:strCache><c:ptCount val="1"/>'
            f'<c:pt idx="0"><c:v>{xml_esc(str(ad))}</c:v></c:pt></c:strCache></c:strRef></c:tx>'
            + kat_xml
            + f'<c:val><c:numRef><c:f>Sayfa1!${_cl(si + 2)}$2</c:f><c:numCache><c:formatCode>General</c:formatCode>'
            f'<c:ptCount val="{len(degerler)}"/>'
            + "".join(f'<c:pt idx="{i}"><c:v>{xml_esc(str(v))}</c:v></c:pt>' for i, v in enumerate(degerler))
            + "</c:numCache></c:numRef></c:val></c:ser>")
    eksenler = ""
    if tur != "pie":
        kat_b = (f'<c:title><c:tx><c:rich><a:bodyPr/><a:lstStyle/><a:p><a:r><a:t>{xml_esc(g["kat_baslik"])}</a:t></a:r></a:p></c:rich></c:tx></c:title>'
                 if g.get("kat_baslik") else "")
        deg_b = (f'<c:title><c:tx><c:rich><a:bodyPr/><a:lstStyle/><a:p><a:r><a:t>{xml_esc(g["deger_baslik"])}</a:t></a:r></a:p></c:rich></c:tx></c:title>'
                 if g.get("deger_baslik") else "")
        eksenler = ('<c:catAx><c:axId val="1"/><c:scaling><c:orientation val="minMax"/></c:scaling>'
                    f'<c:delete val="0"/><c:axPos val="b"/>{kat_b}<c:crossAx val="2"/></c:catAx>'
                    '<c:valAx><c:axId val="2"/><c:scaling><c:orientation val="minMax"/></c:scaling>'
                    f'<c:delete val="0"/><c:axPos val="l"/>{deg_b}<c:crossAx val="1"/></c:valAx>')
    baslik = (f'<c:title><c:tx><c:rich><a:bodyPr/><a:lstStyle/><a:p><a:r><a:t>{xml_esc(g["title"])}</a:t></a:r></a:p></c:rich></c:tx>'
              '<c:overlay val="0"/></c:title><c:autoTitleDeleted val="0"/>') if g.get("title") else ""
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" '
            f'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="{NS_R}">'
            f'<c:chart>{baslik}<c:plotArea><c:layout/>'
            f'<c:{tag}><c:barDir val="col"/><c:grouping val="clustered"/>'
            + "".join(ser_xml) + f'<c:axId val="1"/><c:axId val="2"/></c:{tag}>'
            + eksenler + '</c:plotArea><c:plotVisOnly val="1"/></c:chart></c:chartSpace>')


def make_xlsx(path: Path, sheets: list) -> None:
    """sheets: [{"name","rows":[[hucre,...]],"hidden":bool,"merges":[...],
    "comments":{"B2":"metin"},"charts":[{"tur":"bar","title":"...","kats":[...],
    "seriler":[("Satış",[10,20])],"kat_baslik":"...","deger_baslik":"..."}],
    "images":[{"veri":bytes,"ext":"png","descr":"..."}]}]
    hucre: str (paylasilan metin) | int | float | bool | None |
           {"f": "A2*B2", "v": 12|None|"metin"} | {"date": datetime} | {"inline": "..."}"""
    ss, ss_idx = [], {}

    def hucre_xml(ref, spec):
        if spec is None or spec == "":
            return ""
        if isinstance(spec, bool):
            return f'<c r="{ref}" t="b"><v>{1 if spec else 0}</v></c>'
        if isinstance(spec, (int, float)):
            return f'<c r="{ref}"><v>{spec}</v></c>'
        if isinstance(spec, str):
            if spec not in ss_idx:
                ss_idx[spec] = len(ss)
                ss.append(spec)
            return f'<c r="{ref}" t="s"><v>{ss_idx[spec]}</v></c>'
        if "date" in spec:
            dt = spec["date"]
            seri = (dt - datetime.datetime(1899, 12, 30)).total_seconds() / 86400
            if float(seri).is_integer():
                seri = int(seri)
            return f'<c r="{ref}" s="1"><v>{seri}</v></c>'
        if "inline" in spec:
            return f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{xml_esc(spec["inline"])}</t></is></c>'
        if "f" in spec:
            v = spec.get("v")
            t = ' t="str"' if isinstance(v, str) else (' t="b"' if isinstance(v, bool) else "")
            if v is None:
                return f'<c r="{ref}"{t}><f>{xml_esc(spec["f"])}</f></c>'
            vv = 1 if v is True else 0 if v is False else v
            return f'<c r="{ref}"{t}><f>{xml_esc(spec["f"])}</f><v>{xml_esc(str(vv))}</v></c>'
        raise ValueError(spec)

    parts = {}
    ct_over = []
    ct_def = {}
    sheet_xmls, sheet_rels = [], {}
    sayac = {"cizim": 0, "grafik": 0, "medya": 0, "yorum": 0}
    for i, sy in enumerate(sheets, 1):
        rows_xml, max_c = [], 0
        for r_idx, row in enumerate(sy.get("rows") or [], 1):
            cells = []
            for c_idx, spec in enumerate(row, 1):
                if spec is None or spec == "":
                    continue
                max_c = max(max_c, c_idx)
                x = hucre_xml(f"{_cl(c_idx)}{r_idx}", spec)
                if x:
                    cells.append(x)
            if cells:
                rows_xml.append(f'<row r="{r_idx}">' + "".join(cells) + "</row>")
        dim = f"A1:{_cl(max(1, max_c))}{max(1, len(sy.get('rows') or []))}"
        merge_xml = ""
        if sy.get("merges"):
            merge_xml = (f'<mergeCells count="{len(sy["merges"])}">'
                         + "".join(f'<mergeCell ref="{m}"/>' for m in sy["merges"]) + "</mergeCells>")
        ek_xml, srels = [], []
        if sy.get("comments"):
            sayac["yorum"] += 1
            cno = sayac["yorum"]
            yorumlar = "".join(
                f'<comment ref="{ref}" authorId="0"><text><t xml:space="preserve">{xml_esc(str(metin))}</t></text></comment>'
                for ref, metin in sy["comments"].items())
            parts[f"xl/comments{cno}.xml"] = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                f'<comments xmlns="{NS_SS}"><authors><author>Denetci</author></authors>'
                f"<commentList>{yorumlar}</commentList></comments>")
            srels.append((f"rId{len(srels) + 1}", f"{NS_R}/comments", f"../comments{cno}.xml"))
            ct_over.append(f'<Override PartName="/xl/comments{cno}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.comments+xml"/>')
        if sy.get("charts") or sy.get("images"):
            sayac["cizim"] += 1
            dno = sayac["cizim"]
            d_rels, anchors = [], []
            for g in sy.get("charts") or []:
                sayac["grafik"] += 1
                gno = sayac["grafik"]
                parts[f"xl/charts/chart{gno}.xml"] = _chart_xml_fixture(g)
                rid = f"rId{len(d_rels) + 1}"
                d_rels.append((rid, f"{NS_R}/chart", f"../charts/chart{gno}.xml"))
                anchors.append(_xdr_chart_anchor(gno, rid))
                ct_over.append(f'<Override PartName="/xl/charts/chart{gno}.xml" ContentType="application/vnd.openxmlformats-officedocument.drawingml.chart+xml"/>')
            for im in sy.get("images") or []:
                sayac["medya"] += 1
                mno = sayac["medya"]
                ext = (im.get("ext") or "png").lower()
                parts[f"xl/media/image{mno}.{ext}"] = im.get("veri") or PNG_1X1
                rid = f"rId{len(d_rels) + 1}"
                d_rels.append((rid, f"{NS_R}/image", f"../media/image{mno}.{ext}"))
                anchors.append(_xdr_pic_anchor(mno, rid, im.get("descr") or "", im.get("ad") or ""))
                ct_def[ext] = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
                               "gif": "image/gif"}.get(ext, f"image/{ext}")
            parts[f"xl/drawings/drawing{dno}.xml"] = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<xdr:wsDr xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing" '
                f'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="{NS_R}">'
                + "".join(anchors) + "</xdr:wsDr>")
            parts[f"xl/drawings/_rels/drawing{dno}.xml.rels"] = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                f'<Relationships xmlns="{NS_PR}">'
                + "".join(f'<Relationship Id="{rid}" Type="{tip}" Target="{hedef}"/>'
                          for rid, tip, hedef in d_rels)
                + "</Relationships>")
            srels.append((f"rId{len(srels) + 1}", f"{NS_R}/drawing", f"../drawings/drawing{dno}.xml"))
            ek_xml.append(f'<drawing r:id="{srels[-1][0]}"/>')
            ct_over.append(f'<Override PartName="/xl/drawings/drawing{dno}.xml" ContentType="application/vnd.openxmlformats-officedocument.drawing+xml"/>')
        if srels:
            sheet_rels[i] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                             f'<Relationships xmlns="{NS_PR}">'
                             + "".join(f'<Relationship Id="{rid}" Type="{tip}" Target="{hedef}"/>'
                                       for rid, tip, hedef in srels)
                             + "</Relationships>")
        sheet_xmls.append(
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<worksheet xmlns="{NS_SS}" xmlns:r="{NS_R}"><dimension ref="{dim}"/><sheetData>'
            + "".join(rows_xml) + "</sheetData>" + merge_xml + "".join(ek_xml) + "</worksheet>")
    n = len(sheets)
    wb_sheets = "".join(
        f'<sheet name={quoteattr(sy["name"])} sheetId="{i}"'
        + (' state="hidden"' if sy.get("hidden") else "")
        + f' r:id="rId{i}"/>' for i, sy in enumerate(sheets, 1))
    workbook = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                f'<workbook xmlns="{NS_SS}" xmlns:r="{NS_R}"><sheets>{wb_sheets}</sheets>'
                + ('<definedNames><definedName name="ToplamAlan">Formuller!$C$2:$C$3</definedName>'
                   '</definedNames>' if n >= 2 else "")
                + "</workbook>")
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<Relationships xmlns="{NS_PR}">'
            + "".join(f'<Relationship Id="rId{i}" Type="{NS_R}/worksheet" Target="worksheets/sheet{i}.xml"/>'
                      for i in range(1, n + 1))
            + f'<Relationship Id="rId{n + 1}" Type="{NS_R}/styles" Target="styles.xml"/>'
            + f'<Relationship Id="rId{n + 2}" Type="{NS_R}/sharedStrings" Target="sharedStrings.xml"/>'
            + "</Relationships>")
    styles = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              f'<styleSheet xmlns="{NS_SS}">'
              '<numFmts count="1"><numFmt numFmtId="164" formatCode="dd.mm.yyyy"/></numFmts>'
              '<fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>'
              '<fills count="1"><fill><patternFill patternType="none"/></fill></fills>'
              '<borders count="1"><border/></borders>'
              '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
              '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
              '<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
              '</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
              '</styleSheet>')
    sst = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           f'<sst xmlns="{NS_SS}" count="{len(ss)}" uniqueCount="{len(ss)}">'
           + "".join(f'<si><t xml:space="preserve">{xml_esc(s)}</t></si>' for s in ss) + "</sst>")
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          f'<Types xmlns="{NS_CT}">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          + "".join(f'<Default Extension="{ext}" ContentType="{ctype}"/>' for ext, ctype in ct_def.items())
          + '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
          + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(1, n + 1))
          + '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
          '<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/>'
          + "".join(ct_over) + "</Types>")
    kok_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                f'<Relationships xmlns="{NS_PR}">'
                f'<Relationship Id="rId1" Type="{NS_R}/officeDocument" Target="xl/workbook.xml"/>'
                "</Relationships>")
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", kok_rels)
        z.writestr("xl/workbook.xml", workbook)
        z.writestr("xl/_rels/workbook.xml.rels", rels)
        z.writestr("xl/styles.xml", styles)
        z.writestr("xl/sharedStrings.xml", sst)
        for i, sx in enumerate(sheet_xmls, 1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", sx)
            if i in sheet_rels:
                z.writestr(f"xl/worksheets/_rels/sheet{i}.xml.rels", sheet_rels[i])
        for ad, icerik in parts.items():
            z.writestr(ad, icerik)


def ornek_xlsx_sayfalari() -> list:
    """3 sayfa: Özet (merge, tarih, inline), Formuller (formul + onbellek), Gizli."""
    return [
        {"name": "Özet", "merges": ["A1:C1"], "rows": [
            ["Başlık", None, None],
            [{"inline": "Kalem"}, 5, 10],
            ["Defter", 7, 8],
            [{"date": datetime.datetime(2024, 3, 5)}, "tarih", None],
            ["Bayrak", True, None],
        ]},
        {"name": "Formuller", "rows": [
            ["Ürün", "Adet", "Tutar", "Toplam"],
            ["Kalem", 5, {"f": "A2*B2", "v": 12}, {"f": "SUM(C2:C3)", "v": 42}],
            ["Defter", 6, {"f": "A3*B3", "v": 30}, {"f": "A3*B3", "v": None}],
        ]},
        {"name": "Gizli", "hidden": True, "rows": [["Gizli veri", 99]]},
    ]


# --------------------------------------------------------------------------- #
# Sentetik PPTX (ham OOXML; python-pptx ve stdlib A yolu okur)
# --------------------------------------------------------------------------- #
import base64

PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")


def _sp_tree(ic: str) -> str:
    return ('<p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            '<p:grpSpPr/>' + ic + "</p:spTree>")


def _pptx_sp(id_, ad, paragraflar, ph_type=None, ph_idx=None):
    ph = ""
    if ph_type:
        ph = f'<p:ph type="{ph_type}"' + (f' idx="{ph_idx}"' if ph_idx is not None else "") + "/>"
    elif ph_idx is not None:
        ph = f'<p:ph idx="{ph_idx}"/>'
    ps = []
    for item in paragraflar:
        lvl, text = item if isinstance(item, tuple) else (0, item)
        ps.append(f'<a:p><a:pPr lvl="{lvl}"/><a:r><a:rPr lang="tr-TR"/><a:t>{xml_esc(text)}</a:t></a:r></a:p>')
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{id_}" name={quoteattr(ad)}/><p:cNvSpPr/><p:nvPr>{ph}</p:nvPr></p:nvSpPr>'
            '<p:spPr><a:xfrm><a:off x="914400" y="914400"/><a:ext cx="6000000" cy="3000000"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
            '<p:txBody><a:bodyPr/><a:lstStyle/>' + "".join(ps) + "</p:txBody></p:sp>")


def _pptx_gorsel(id_: int, rid: str = "rId2", descr: str = "Kanat profili") -> str:
    d = xml_esc(str(descr or ""), {'"': "&quot;"})
    return (f'<p:pic><p:nvPicPr><p:cNvPr id="{id_}" name="Resim {id_}" descr="{d}"/>'
            '<p:cNvPicPr/><p:nvPr/></p:nvPicPr>'
            f'<p:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>'
            '<p:spPr><a:xfrm><a:off x="914400" y="914400"/><a:ext cx="914400" cy="914400"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>')


def _pptx_grafik(id_: int, rid: str) -> str:
    return (f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="{id_}" name="Grafik {id_}"/>'
            '<p:cNvGraphicFramePr><a:graphicFrameLocks noGrp="1"/></p:cNvGraphicFramePr><p:nvPr/>'
            '</p:nvGraphicFramePr>'
            '<p:xfrm><a:off x="914400" y="1600000"/><a:ext cx="4500000" cy="2700000"/></p:xfrm>'
            '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/chart">'
            '<c:chart xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" '
            f'r:id="{rid}"/></a:graphicData></a:graphic></p:graphicFrame>')


def _pptx_tablo(id_: int, satirlar: list) -> str:
    n_cols = max(len(r) for r in satirlar)
    grid = "".join('<a:gridCol w="1500000"/>' for _ in range(n_cols))
    trs = []
    for row in satirlar:
        tcs = []
        for c in range(n_cols):
            txt = row[c] if c < len(row) else ""
            tcs.append('<a:tc><a:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:t>'
                       + xml_esc(str(txt)) + "</a:t></a:r></a:p></a:txBody><a:tcPr/></a:tc>")
        trs.append('<a:tr h="370840">' + "".join(tcs) + "</a:tr>")
    return (f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="{id_}" name="Tablo {id_}"/>'
            '<p:cNvGraphicFramePr><a:graphicFrameLocks noGrp="1"/></p:cNvGraphicFramePr><p:nvPr/></p:nvGraphicFramePr>'
            '<p:xfrm><a:off x="914400" y="3500000"/><a:ext cx="4500000" cy="1000000"/></p:xfrm>'
            '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table">'
            '<a:tbl><a:tblPr firstRow="1"/><a:tblGrid>' + grid + "</a:tblGrid>"
            + "".join(trs) + "</a:tbl></a:graphicData></a:graphic></p:graphicFrame>")


def _notes_xml(notlar: list) -> str:
    ps = "".join(f'<a:p><a:r><a:t>{xml_esc(x)}</a:t></a:r></a:p>' for x in notlar)
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<p:notes xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}"><p:cSld>'
            + _sp_tree(
                '<p:sp><p:nvSpPr><p:cNvPr id="2" name="Notes Placeholder"/><p:cNvSpPr/><p:nvPr>'
                '<p:ph type="body" idx="1"/></p:nvPr></p:nvSpPr><p:spPr/>'
                f'<p:txBody><a:bodyPr/><a:lstStyle/>{ps}</p:txBody></p:sp>'
                '<p:sp><p:nvSpPr><p:cNvPr id="3" name="Slide Number"/><p:cNvSpPr/><p:nvPr>'
                '<p:ph type="sldNum" sz="quarter" idx="10"/></p:nvPr></p:nvSpPr><p:spPr/>'
                '<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:fld type="slidenum"><a:t>1</a:t></a:fld>'
                "</a:p></p:txBody></p:sp>")
            + '</p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:notes>')


def make_pptx(path: Path, slides: list) -> None:
    """slides: [{"title" (yoksa/None: baslik placeholder'i yok),"bullets":[(lvl,metin)|metin],
    "notes":[satir]|str|None,"table":[[...]]|None,"image":bool|dict|list (veri/ext/descr),
    "chart":dict|list (tur/title/kats/seriler/kat_baslik/deger_baslik)}]"""
    n = len(slides)
    sayac = {"grafik": 0, "medya": 0}
    ct_over = [
        '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>',
        '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>',
        '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>',
        '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>',
        '<Override PartName="/ppt/presProps.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presProps+xml"/>',
        '<Override PartName="/ppt/viewProps.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.viewProps+xml"/>',
        '<Override PartName="/ppt/tableStyles.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.tableStyles+xml"/>',
    ]
    parts = {}
    parts["_rels/.rels"] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                            f'<Relationships xmlns="{NS_PR}">'
                            f'<Relationship Id="rId1" Type="{NS_R}/officeDocument" Target="ppt/presentation.xml"/>'
                            "</Relationships>")
    sld_ids, pres_rels = [], [
        f'<Relationship Id="rId1" Type="{NS_R}/slideMaster" Target="slideMasters/slideMaster1.xml"/>']
    for i, sl in enumerate(slides, 1):
        sld_ids.append(f'<p:sldId id="{255 + i}" r:id="rId{i + 1}"/>')
        pres_rels.append(f'<Relationship Id="rId{i + 1}" Type="{NS_R}/slide" Target="slides/slide{i}.xml"/>')
        ct_over.append(f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>')
        ic = []
        if sl.get("title") is not None:
            ic.append(_pptx_sp(2, "Title 1", [sl["title"]], ph_type="title"))
        if sl.get("bullets"):
            ic.append(_pptx_sp(3, "Content 2", sl["bullets"], ph_idx=1))
        if sl.get("table"):
            ic.append(_pptx_tablo(4, sl["table"]))
        srels = ['<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>']

        def _srel(tip: str, hedef: str) -> str:
            rid = f"rId{len(srels) + 1}"
            srels.append(f'<Relationship Id="{rid}" Type="{NS_R}/{tip}" Target="{hedef}"/>')
            return rid

        ham_g = sl.get("image")
        if ham_g is True:
            ham_g = [{"veri": PNG_1X1, "ext": "png", "descr": "Kanat profili"}]
        elif isinstance(ham_g, dict):
            ham_g = [ham_g]
        for k, g in enumerate(ham_g or [], 1):
            sayac["medya"] += 1
            mno = sayac["medya"]
            ext = (g.get("ext") or "png").lower()
            parts[f"ppt/media/image{mno}.{ext}"] = g.get("veri") or PNG_1X1
            rid = _srel("image", f"../media/image{mno}.{ext}")
            ic.append(_pptx_gorsel(5 + k, rid, g.get("descr", "Kanat profili")))
        ham_c = sl.get("chart")
        if isinstance(ham_c, dict):
            ham_c = [ham_c]
        for k, g in enumerate(ham_c or [], 1):
            sayac["grafik"] += 1
            gno = sayac["grafik"]
            parts[f"ppt/charts/chart{gno}.xml"] = _chart_xml_fixture(g)
            ct_over.append(f'<Override PartName="/ppt/charts/chart{gno}.xml" ContentType="application/vnd.openxmlformats-officedocument.drawingml.chart+xml"/>')
            rid = _srel("chart", f"../charts/chart{gno}.xml")
            ic.append(_pptx_grafik(20 + k, rid))
        parts[f"ppt/slides/slide{i}.xml"] = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<p:sld xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}"><p:cSld>'
            + _sp_tree("".join(ic)) + "</p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>")
        notlar = sl.get("notes")
        if notlar:
            notlar = notlar.split("\n") if isinstance(notlar, str) else list(notlar)
            ct_over.append(f'<Override PartName="/ppt/notesSlides/notesSlide{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.notesSlide+xml"/>')
            parts[f"ppt/notesSlides/notesSlide{i}.xml"] = _notes_xml(notlar)
            parts[f"ppt/notesSlides/_rels/notesSlide{i}.xml.rels"] = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                f'<Relationships xmlns="{NS_PR}">'
                f'<Relationship Id="rId1" Type="{NS_R}/slide" Target="../slides/slide{i}.xml"/>'
                "</Relationships>")
            _srel("notesSlide", f"../notesSlides/notesSlide{i}.xml")
        parts[f"ppt/slides/_rels/slide{i}.xml.rels"] = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<Relationships xmlns="{NS_PR}">' + "".join(srels) + "</Relationships>")
    base_rid = n + 2
    pres_rels += [
        f'<Relationship Id="rId{base_rid}" Type="{NS_R}/presProps" Target="presProps.xml"/>',
        f'<Relationship Id="rId{base_rid + 1}" Type="{NS_R}/viewProps" Target="viewProps.xml"/>',
        f'<Relationship Id="rId{base_rid + 2}" Type="{NS_R}/theme" Target="theme/theme1.xml"/>',
        f'<Relationship Id="rId{base_rid + 3}" Type="{NS_R}/tableStyles" Target="tableStyles.xml"/>',
    ]
    parts["ppt/presentation.xml"] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<p:presentation xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}">'
        '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
        "<p:sldIdLst>" + "".join(sld_ids) + "</p:sldIdLst>"
        '<p:sldSz cx="9144000" cy="6858000"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>')
    parts["ppt/_rels/presentation.xml.rels"] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Relationships xmlns="{NS_PR}">' + "".join(pres_rels) + "</Relationships>")
    parts["ppt/slideMasters/slideMaster1.xml"] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<p:sldMaster xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}"><p:cSld>' + _sp_tree("")
        + '</p:cSld><p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" '
        'accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
        '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>')
    parts["ppt/slideMasters/_rels/slideMaster1.xml.rels"] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Relationships xmlns="{NS_PR}">'
        f'<Relationship Id="rId1" Type="{NS_R}/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
        f'<Relationship Id="rId2" Type="{NS_R}/theme" Target="../theme/theme1.xml"/>'
        "</Relationships>")
    parts["ppt/slideLayouts/slideLayout1.xml"] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<p:sldLayout xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}" type="blank">'
        '<p:cSld name="Blank">' + _sp_tree("") + '</p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>')
    parts["ppt/slideLayouts/_rels/slideLayout1.xml.rels"] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Relationships xmlns="{NS_PR}">'
        f'<Relationship Id="rId1" Type="{NS_R}/slideMaster" Target="../slideMasters/slideMaster1.xml"/>'
        "</Relationships>")
    parts["ppt/theme/theme1.xml"] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<a:theme xmlns:a="{NS_A}" name="Office"><a:themeElements><a:clrScheme name="Office">'
        '<a:dk1><a:sysClr val="windowText" lastClr="000000"/></a:dk1><a:lt1><a:sysClr val="window" lastClr="FFFFFF"/></a:lt1>'
        '<a:dk2><a:srgbClr val="44546A"/></a:dk2><a:lt2><a:srgbClr val="E7E6E6"/></a:lt2>'
        '<a:accent1><a:srgbClr val="4472C4"/></a:accent1><a:accent2><a:srgbClr val="ED7D31"/></a:accent2>'
        '<a:accent3><a:srgbClr val="A5A5A5"/></a:accent3><a:accent4><a:srgbClr val="FFC000"/></a:accent4>'
        '<a:accent5><a:srgbClr val="5B9BD5"/></a:accent5><a:accent6><a:srgbClr val="70AD47"/></a:accent6>'
        '<a:hlink><a:srgbClr val="0563C1"/></a:hlink><a:folHlink><a:srgbClr val="954F72"/></a:folHlink></a:clrScheme>'
        '<a:fontScheme name="Office"><a:majorFont><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/></a:majorFont>'
        '<a:minorFont><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/></a:minorFont></a:fontScheme>'
        '<a:fmtScheme name="Office"><a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
        '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst>'
        '<a:lnStyleLst><a:ln w="6350"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>'
        '<a:ln w="12700"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>'
        '<a:ln w="19050"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst>'
        '<a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle>'
        '<a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>'
        '<a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
        '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst></a:fmtScheme>'
        "</a:themeElements></a:theme>")
    parts["ppt/presProps.xml"] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                                  f'<p:presentationPr xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}"/>')
    parts["ppt/viewProps.xml"] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                                  f'<p:viewPr xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}"/>')
    parts["ppt/tableStyles.xml"] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                                    f'<a:tblStyleLst xmlns:a="{NS_A}" def="{{5C22544A-7EE6-4342-B048-85BDC9FD1C3A}}"/>')
    parts["[Content_Types].xml"] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Types xmlns="{NS_CT}">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Default Extension="png" ContentType="image/png"/>' + "".join(ct_over) + "</Types>")
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for ad, icerik in parts.items():
            z.writestr(ad, icerik)


def ornek_pptx_slaytlari() -> list:
    """10 slayt, 2 not (2 ve 3), 1 tablo (4), 1 gorsel (5)."""
    slaytlar = []
    for i in range(1, 11):
        sl = {"title": f"Başlık {i}", "bullets": [(0, f"Madde {i}.1"), (1, f"Alt madde {i}.1.1"), (0, f"Madde {i}.2")]}
        if i == 2:
            sl["notes"] = "Konuşmacı notu: ikinci slaytta önemli bir uyarı var."
        if i == 3:
            sl["notes"] = "Not satırı 1\nNot satırı 2: vortex ring koruması"
        if i == 4:
            sl["table"] = [["Parametre", "Değer"], ["İtki", "12 N"], ["Kütle", "3 kg"]]
        if i == 5:
            sl["image"] = True
        slaytlar.append(sl)
    return slaytlar


# --------------------------------------------------------------------------- #
# Diger sentetik ornekler: html, epub, ipynb, zengin docx
# --------------------------------------------------------------------------- #
HTML_ORNEK = """<!DOCTYPE html>
<html lang="tr"><head><meta charset="utf-8"><title>Deneme Sayfası</title>
<style>body { color: red; }</style>
<script>alert('GIZLI_SCRIPT_KODU');</script></head>
<body>
<h1>Deneme Başlığı</h1>
<p>Bu bir <strong>kalın</strong> paragraf ve <a href="javascript:alert('x')">tehlikeli baglanti</a>.</p>
<div onclick="evil()">Tıklanabilir kutu metni.</div>
<h2>Tablo Bölümü</h2>
<table><tr><th>Parametre</th><th>Değer</th></tr><tr><td>İtki</td><td>12 N</td></tr><tr><td>Kütle</td><td>3 kg</td></tr></table>
<ul><li>Birinci madde</li><li>İkinci madde</li></ul>
</body></html>
"""


def make_epub(path: Path, chapters: list, title: str = "Örnek E-Kitap") -> None:
    """chapters: [(baslik, [paragraf, ...]), ...] -> 3 bolumlu minimal EPUB."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml",
                   '<?xml version="1.0"?><container version="1.0" '
                   'xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
                   '<rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
                   "</rootfiles></container>")
        items = "".join(f'<item id="c{i}" href="bolum{i}.xhtml" media-type="application/xhtml+xml"/>'
                        for i in range(1, len(chapters) + 1))
        spine = "".join(f'<itemref idref="c{i}"/>' for i in range(1, len(chapters) + 1))
        opf = ('<?xml version="1.0" encoding="utf-8"?>'
               '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id">'
               '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
               f"<dc:title>{xml_esc(title)}</dc:title><dc:identifier id=\"id\">urn:uuid:test</dc:identifier>"
               f"<dc:language>tr</dc:language></metadata><manifest>{items}</manifest><spine>{spine}</spine></package>")
        z.writestr("OEBPS/content.opf", opf)
        for i, (baslik, paragraflar) in enumerate(chapters, 1):
            ps = "".join(f"<p>{xml_esc(p)}</p>" for p in paragraflar)
            xhtml = ('<?xml version="1.0" encoding="utf-8"?>'
                     '<html xmlns="http://www.w3.org/1999/xhtml"><head>'
                     f"<title>{xml_esc(baslik)}</title></head><body>"
                     f"<h1>{xml_esc(baslik)}</h1>{ps}</body></html>")
            z.writestr(f"OEBPS/bolum{i}.xhtml", xhtml)


def make_ipynb(path: Path) -> None:
    nb = {
        "nbformat": 4, "nbformat_minor": 5,
        "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}},
        "cells": [
            {"cell_type": "markdown", "metadata": {}, "source": ["# Deney Notu\n", "\n", "Açıklama metni burada."]},
            {"cell_type": "code", "metadata": {}, "execution_count": 1,
             "source": ["print('merhaba')\n", "sonuc = 2 + 2\n", "sonuc"],
             "outputs": [
                 {"output_type": "stream", "name": "stdout", "text": ["merhaba\n"]},
                 {"output_type": "execute_result", "execution_count": 1, "metadata": {},
                  "data": {"text/plain": ["4"]}},
             ]},
        ],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(nb, ensure_ascii=False, indent=1), encoding="utf-8")


def make_zengin_docx(path: Path) -> None:
    """Ustbilgi/altbilgi/dipnot/yorum iceren ham OOXML docx (mammoth + python-docx okur)."""
    w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    r_ns = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

    def p(t, style=None):
        ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
        return f'<w:p>{ppr}<w:r><w:t xml:space="preserve">{xml_esc(t)}</w:t></w:r></w:p>'

    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           f'<w:document xmlns:w="{w}" xmlns:r="{r_ns}"><w:body>'
           + p("Giriş", "Heading1") + p("Gövde paragrafı burada.")
           + '<w:p><w:r><w:t xml:space="preserve">Dipnotlu cümle</w:t></w:r>'
             '<w:r><w:footnoteReference w:id="2"/></w:r></w:p>'
           + '<w:sectPr><w:headerReference w:type="default" r:id="rId2"/>'
             '<w:footerReference w:type="default" r:id="rId3"/></w:sectPr></w:body></w:document>')
    header = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:hdr xmlns:w="{w}">{p("USTBILGI-GIZLI-BASLIK")}</w:hdr>'
    footer = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:ftr xmlns:w="{w}">{p("ALTBILGI-SAYFA-NUMARASI")}</w:ftr>'
    footnotes = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:footnotes xmlns:w="{w}">'
                 '<w:footnote w:type="separator" w:id="-1"><w:p><w:r><w:separator/></w:r></w:p></w:footnote>'
                 '<w:footnote w:type="continuationSeparator" w:id="0"><w:p><w:r><w:continuationSeparator/></w:r></w:p></w:footnote>'
                 f'<w:footnote w:id="2">{p("DIPNOT-ONEMLI-ACIKLAMA")}</w:footnote></w:footnotes>')
    comments = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:comments xmlns:w="{w}">'
                f'<w:comment w:id="0" w:author="A">{p("YORUM-GOZDEN-GECIRME")}</w:comment></w:comments>')
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
          '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
          '<Override PartName="/word/header1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/>'
          '<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>'
          '<Override PartName="/word/footnotes.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml"/>'
          '<Override PartName="/word/comments.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"/>'
          "</Types>")
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'<Relationship Id="rId1" Type="{r_ns}/officeDocument" Target="word/document.xml"/></Relationships>')
    drels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
             f'<Relationship Id="rId1" Type="{r_ns}/styles" Target="styles.xml"/>'
             f'<Relationship Id="rId2" Type="{r_ns}/header" Target="header1.xml"/>'
             f'<Relationship Id="rId3" Type="{r_ns}/footer" Target="footer1.xml"/>'
             f'<Relationship Id="rId4" Type="{r_ns}/footnotes" Target="footnotes.xml"/>'
             f'<Relationship Id="rId5" Type="{r_ns}/comments" Target="comments.xml"/></Relationships>')
    styles = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles xmlns:w="{w}">'
              '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/></w:style>'
              '<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/></w:style></w:styles>')
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", doc)
        z.writestr("word/_rels/document.xml.rels", drels)
        z.writestr("word/styles.xml", styles)
        z.writestr("word/header1.xml", header)
        z.writestr("word/footer1.xml", footer)
        z.writestr("word/footnotes.xml", footnotes)
        z.writestr("word/comments.xml", comments)


def _ods_hucre_xml(deger) -> str:
    if deger is None or deger == "":
        return "<table:table-cell/>"
    if isinstance(deger, bool):
        b = "true" if deger else "false"
        return ('<table:table-cell office:value-type="boolean" office:boolean-value="' + b
                + '"><text:p>' + ("TRUE" if deger else "FALSE") + "</text:p></table:table-cell>")
    if isinstance(deger, dict) and "f" in deger:
        v = str(deger["f"]).replace(",", ".")
        return ('<table:table-cell table:formula="of:=SUM([.B2:.B3])" office:value-type="float" '
                f'office:value="{v}"><text:p>{v}</text:p></table:table-cell>')
    if isinstance(deger, (int, float)):
        v = str(deger).replace(",", ".")
        return (f'<table:table-cell office:value-type="float" office:value="{v}">'
                f"<text:p>{v}</text:p></table:table-cell>")
    if isinstance(deger, datetime.date):
        iso = deger.isoformat()
        return (f'<table:table-cell office:value-type="date" office:date-value="{iso}">'
                f"<text:p>{iso}</text:p></table:table-cell>")
    return (f'<table:table-cell office:value-type="string"><text:p>{xml_esc(str(deger))}</text:p>'
            "</table:table-cell>")


def make_ods(path: Path, sheets: list) -> None:
    """Minimal gecerli ODS (mimetype + META-INF/manifest.xml + content.xml).
    sheets: [{"name": "...", "rows": [[hucre, ...], ...]}] (deger: str/num/bool/date/{"f": n})."""
    tablolar = []
    for sy in sheets:
        rows = "".join("<table:table-row>" + "".join(_ods_hucre_xml(h) for h in row) + "</table:table-row>"
                       for row in (sy.get("rows") or []))
        tablolar.append(f"<table:table table:name={quoteattr(sy['name'])}>" + rows + "</table:table>")
    content = ('<?xml version="1.0" encoding="UTF-8"?>'
               '<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
               'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
               'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" office:version="1.2">'
               "<office:body><office:spreadsheet>" + "".join(tablolar)
               + "</office:spreadsheet></office:body></office:document-content>")
    manifest = ('<?xml version="1.0" encoding="UTF-8"?>'
                '<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" '
                'manifest:version="1.2">'
                '<manifest:file-entry manifest:full-path="/" '
                'manifest:media-type="application/vnd.oasis.opendocument.spreadsheet"/>'
                '<manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/>'
                "</manifest:manifest>")
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        zi = zipfile.ZipInfo("mimetype")
        zi.compress_type = zipfile.ZIP_STORED
        z.writestr(zi, "application/vnd.oasis.opendocument.spreadsheet")
        z.writestr("META-INF/manifest.xml", manifest, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("content.xml", content, compress_type=zipfile.ZIP_DEFLATED)


def ornek_ods_sayfalari() -> list:
    return [
        {"name": "Özet", "rows": [
            ["Ürün", "Adet", "Tarih"],
            ["Kalem", 5, datetime.date(2024, 3, 5)],
            ["Defter", 7.5, {"f": 12.5}],
        ]},
        {"name": "İkinci Sayfa", "rows": [["Not", True]]},
    ]


def ornek_seti(raw: Path) -> None:
    """Gecerli ornek dosyalar: xlsx, pptx, cp1254 ';' csv, html, epub, ipynb, txt, docx."""
    raw.mkdir(parents=True, exist_ok=True)
    make_xlsx(raw / "deneme.xlsx", ornek_xlsx_sayfalari())
    make_pptx(raw / "Sunum.pptx", ornek_pptx_slaytlari())
    satirlar = ["Ürün;Adet;Birim"] + [f"ürün-{i};{i};adet" for i in range(1, 1001)]
    (raw / "veri.csv").write_bytes("\r\n".join(satirlar).encode("cp1254"))
    (raw / "sayfa.html").write_text(HTML_ORNEK, encoding="utf-8")
    make_epub(raw / "kitap.epub", [("Birinci Bölüm", ["Giriş paragrafı burada.", "İkinci paragraf."]),
                                   ("İkinci Bölüm", ["Kesit analizi anlatılır."]),
                                   ("Üçüncü Bölüm", ["Sonuç ve değerlendirme."])], title="Örnek E-Kitap")
    make_ipynb(raw / "defter.ipynb")
    (raw / "notlar.txt").write_text("Düz metin notu.\nİkinci satır.", encoding="utf-8")
    make_zengin_docx(raw / "rapor.docx")


def _b_kutuphaneleri_var() -> bool:
    try:
        import openpyxl  # noqa: F401
        import pptx  # noqa: F401
        return True
    except Exception:
        return False


# --------------------------------------------------------------------------- #
# Birim: donusturuculer (A/B modu)
# --------------------------------------------------------------------------- #
class DonusumTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ofis = load_mod("ofis_donustur_ut", OFIS)

    def setUp(self):
        self.tmp = make_temp_dir()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def _xlsx_ornek(self, ad="deneme.xlsx"):
        p = self.tmp / ad
        make_xlsx(p, ornek_xlsx_sayfalari())
        return p

    def _pptx_ornek(self, ad="sunum.pptx"):
        p = self.tmp / ad
        make_pptx(p, ornek_pptx_slaytlari())
        return p

    def test_blok_yazici_limit_ve_tekil_marker(self):
        yz = self.ofis.BlokYazici()
        bs = yz.kayit_baslat("## Sayfa 1: Uzun", tekrar=["| satır | A |", "| --- | --- |"])
        for i in range(1, 200):
            yz.ekle(f"| {i} | " + ("x" * 40) + f" {i} |")
        yz.sayfalar(bs)
        md = yz.md("uzun")
        bloklar_ = bloklar(md)
        self.assertGreater(len(bloklar_), 3)
        self.assertEqual(page_markers(md)[0][0], 1)
        self.assertEqual([n for n, _b in page_markers(md)], list(range(1, len(bloklar_) + 1)))
        for b in bloklar_:
            self.assertLessEqual(len(b), self.ofis.MAKS_BLOK)
            self.assertTrue(b.startswith("## Sayfa 1: Uzun"))
            self.assertIn("| satır | A |", b)
        # tek satir 2400'u asarsa bolunur
        yz2 = self.ofis.BlokYazici()
        yz2.kayit_baslat("## Baslik")
        yz2.ekle("a" * 5000)
        md2 = yz2.md("x")
        blok2 = bloklar(md2)
        self.assertGreaterEqual(len(blok2), 3)
        self.assertTrue(all(len(b) <= 2400 for b in blok2))
        self.assertEqual("".join(b.replace("## Baslik\n", "") for b in blok2).replace("\n", ""), "a" * 5000)

    def test_xlsx_icerik_meta_tablolar_a_ve_b(self):
        p = self._xlsx_ornek()
        b = self.ofis.donustur_eser(p, "deneme")
        mod_a = load_mod("ofis_donustur_ut_a", OFIS)
        with bloklu():
            a = mod_a.donustur_eser(p, "deneme")
        for etiket, r in (("B", b), ("A", a)):
            md, meta = r["md"], r["meta"]
            with self.subTest(mod=etiket):
                self.assertEqual(meta["kind"], "xlsx")
                self.assertEqual(meta["redacted"], 0)
                self.assertEqual(len(meta["sheets"]), 3)
                self.assertEqual([n for n, _ in page_markers(md)], [1, 2, 3])
                for blok in bloklar(md):
                    self.assertLessEqual(len(blok), 2400)
                self.assertIn("## Sayfa 1: Özet", md)
                self.assertIn("## Sayfa 2: Formuller", md)
                self.assertIn("## Sayfa 3: Gizli", md)
                self.assertIn("_(gizli sayfa)_", md)
                self.assertIn("| satır | A | B | C |", md)
                self.assertIn("Birleşik hücre: A1:C1 = Başlık", md)
                self.assertIn("| 4 | 2024-03-05 | tarih |  |", md)
                self.assertIn("| 5 | Bayrak | TRUE |  |", md)
                self.assertIn("| 2 | Kalem | 5 | =A2*B2 (önbellek: 12) | =SUM(C2:C3) (önbellek: 42) |", md)
                self.assertIn("=A3*B3 (önbellek: 30)", md)
                self.assertIn("=A3*B3 (önbellek yok)", md)
                self.assertIn("Adlandırılmış aralık: ToplamAlan = Formuller!$C$2:$C$3", md)
                s0, s1, s2 = meta["sheets"]
                self.assertEqual(s0["no"], 1)
                self.assertEqual(s0["name"], "Özet")
                self.assertEqual(s0["pages"], [1])
                self.assertEqual(s0["range"], "A1:C5")
                self.assertEqual((s0["rows"], s0["cols"]), (5, 3))
                self.assertEqual(s0["formulas"], 0)
                self.assertFalse(s0["hidden"])
                self.assertEqual(s0["merges"], 1)
                self.assertEqual((s1["name"], s1["pages"], s1["range"]), ("Formuller", [2], "A1:D3"))
                self.assertEqual((s1["rows"], s1["cols"], s1["formulas"]), (3, 4, 4))
                self.assertTrue(s2["hidden"])
                self.assertEqual(s2["range"], "A1:B1")
                # tables
                self.assertEqual(len(r["tables"]), 3)
                t1 = r["tables"][1]
                self.assertEqual(t1["table_id"], "deneme:xlsx:2")
                self.assertEqual(t1["kind"], "xlsx")
                self.assertEqual(t1["sheet"], "Formuller")
                self.assertEqual(t1["pages"], [2])
                self.assertEqual(t1["range"], "A1:D3")
                self.assertEqual(t1["headers"], ["Ürün", "Adet", "Tutar", "Toplam"])
                self.assertEqual((t1["n_rows"], t1["n_cols"], t1["formulas"]), (2, 4, 4))
                self.assertNotIn("book", t1)
                self.assertTrue(md[t1["md_offset"]:].startswith("| satır | A | B | C | D |"))
                self.assertIn("md_offset", t1)
                self.assertNotIn("_anchor", t1)
                self.assertEqual(r["slides"], [])
        # A ve B ayni temel md'yi uretir (motor adi disinda)
        self.assertEqual(b["md"], a["md"])
        self.assertEqual([{k: v for k, v in s.items()} for s in b["meta"]["sheets"]],
                         [{k: v for k, v in s.items()} for s in a["meta"]["sheets"]])
        # B motoru kutuphaneler varsa openpyxl, A daima stdlib
        if _b_kutuphaneleri_var():
            self.assertEqual(b["meta"].get("engine"), "openpyxl")
        self.assertEqual(a["meta"].get("engine"), "stdlib")

    def test_xlsx_uzun_sayfa_bloklara_bolunur(self):
        p = self.tmp / "uzun.xlsx"
        rows = [["Başlık A", "Başlık B"]] + [
            [f"satır {i} metni " + ("kelime " * 5), i * 3] for i in range(1, 90)]
        make_xlsx(p, [{"name": "Uzun", "rows": rows}])
        r = self.ofis.donustur_eser(p, "uzun")
        md, meta = r["md"], r["meta"]
        sy = meta["sheets"][0]
        self.assertGreater(len(sy["pages"]), 2)
        self.assertEqual(sy["pages"], list(range(1, len(sy["pages"]) + 1)))
        self.assertEqual(r["tables"][0]["pages"], sy["pages"])
        self.assertEqual(sy["range"], "A1:B90")
        self.assertEqual((sy["rows"], sy["cols"]), (90, 2))
        for b in bloklar(md):
            self.assertLessEqual(len(b), 2400)
            self.assertTrue(b.startswith("## Sayfa 1: Uzun"))
            self.assertIn("| satır | A | B |", b)  # baslik her blokta
        self.assertEqual(len([n for n, _ in page_markers(md)]), len(sy["pages"]))
        self.assertIn("| 89 |", md)
        # space_ofis: bolunmus sayfada yinelenen tablo basliklari satir sayilmaz, ilk 40 + kesit
        sp = make_space(self.tmp / "sp_uzun")
        d = sp / "cleaned" / "uzun"
        d.mkdir(parents=True, exist_ok=True)
        (d / "uzun.md").write_text(md, encoding="utf-8")
        (d / "_meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        so = load_mod("space_ofis_ut", SPACE_OFIS)
        out = so.cmd_table(sp, "uzun", "Uzun")
        self.assertIn("sayfa 1/1: Uzun", out)
        self.assertEqual(out.count("| satır | A | B |"), 1)
        self.assertIn("| 1 | Başlık A | Başlık B |", out)
        self.assertIn("| 40 |", out)
        self.assertNotIn("| 41 |", out)
        self.assertIn("satır daha", out)
        kes = so.cmd_table(sp, "uzun", "Uzun", range_="A85:B90")
        self.assertIn("A85=satır 84 metni", kes)
        self.assertIn("B90=267", kes)
        self.assertNotIn("A84=", kes)

    def test_pptx_slaytlar_notlar_tablo_gorsel_a_ve_b(self):
        p = self._pptx_ornek()
        b = self.ofis.donustur_eser(p, "sunum")
        mod_a = load_mod("ofis_donustur_ut_a", OFIS)
        with bloklu():
            a = mod_a.donustur_eser(p, "sunum")
        for etiket, r in (("B", b), ("A", a)):
            md, meta = r["md"], r["meta"]
            with self.subTest(mod=etiket):
                self.assertEqual(meta["kind"], "pptx")
                self.assertEqual(meta["redacted"], 0)
                sl = meta["slides"]
                self.assertEqual(len(sl), 10)
                self.assertEqual([s["no"] for s in sl], list(range(1, 11)))
                self.assertEqual([s["pages"] for s in sl], [[i] for i in range(1, 11)])
                self.assertEqual([n for n, _ in page_markers(md)], list(range(1, 11)))
                self.assertEqual(sl[0]["title"], "Başlık 1")
                self.assertEqual(sl[0]["bullets"], 3)
                self.assertFalse(sl[0]["has_notes"])
                self.assertEqual(sl[0]["notes_chars"], 0)
                self.assertTrue(sl[1]["has_notes"])
                self.assertEqual(sl[1]["notes_chars"], len("Konuşmacı notu: ikinci slaytta önemli bir uyarı var."))
                self.assertEqual(sl[2]["notes_chars"], len("Not satırı 1\nNot satırı 2: vortex ring koruması"))
                self.assertEqual(sl[3]["tables"], 1)
                self.assertEqual(sl[3]["images"], 0)
                self.assertEqual(sl[4]["images"], 1)
                self.assertEqual(sl[4]["tables"], 0)
                self.assertIn("## Slayt 1: Başlık 1", md)
                self.assertIn("- Madde 1.1", md)
                self.assertIn("  - Alt madde 1.1.1", md)
                self.assertIn("## Slayt 3: Başlık 3", md)
                self.assertIn("**Notlar:** Not satırı 1\nNot satırı 2: vortex ring koruması", md)
                self.assertIn("**Tablo 1:**", md)
                self.assertIn("| Parametre | Değer |", md)
                self.assertIn("| İtki | 12 N |", md)
                self.assertIn("_(1 görsel)_", md)
                self.assertEqual(len(r["slides"]), 10)
                s3 = r["slides"][2]
                self.assertEqual(s3, {"slide_no": 3, "pages": [3], "title": "Başlık 3", "bullets": 3,
                                      "notes_chars": sl[2]["notes_chars"], "images": 0, "tables": 0})
                self.assertNotIn("book", s3)
                self.assertEqual(len(r["tables"]), 1)
                t = r["tables"][0]
                self.assertEqual(t["kind"], "pptx")
                self.assertEqual(t["sheet"], "Slayt 4")
                self.assertEqual(t["pages"], [4])
                self.assertEqual(t["headers"], ["Parametre", "Değer"])
                self.assertEqual((t["n_rows"], t["n_cols"], t["formulas"]), (2, 2, 0))
                self.assertEqual(t["range"], "A1:B3")
                self.assertTrue(md[t["md_offset"]:].startswith("**Tablo 1:**"))
        self.assertEqual(b["md"], a["md"])
        self.assertEqual(b["meta"]["slides"], a["meta"]["slides"])
        if _b_kutuphaneleri_var():
            self.assertEqual(b["meta"].get("engine"), "python-pptx")
        self.assertEqual(a["meta"].get("engine"), "stdlib")

    def test_ods_calamine_donustur_intake_ve_meta(self):
        p = self.tmp / "tablo.ods"
        make_ods(p, ornek_ods_sayfalari())
        self.assertEqual(self.ofis.intake_dogrula(p), (True, "ok"))
        r = self.ofis.donustur_eser(p, "tablo")
        md, meta = r["md"], r["meta"]
        self.assertEqual(meta["kind"], "xlsx")
        self.assertEqual(meta["engine"], "calamine")
        self.assertEqual(meta.get("ext"), ".ods")
        self.assertEqual(meta["redacted"], 0)
        self.assertEqual([n for n, _ in page_markers(md)], [1, 2])
        self.assertIn("<!-- s.1 -->\n## Sayfa 1: Özet", md)
        self.assertIn("<!-- s.2 -->\n## Sayfa 2: İkinci Sayfa", md)
        self.assertIn("| 1 | Ürün | Adet | Tarih |", md)
        self.assertIn("| 2 | Kalem | 5 | 2024-03-05 |", md)
        self.assertIn("| 3 | Defter | 7.5 | =SUM(B2:B3) (önbellek: 12.5) |", md)  # ODS -> Excel sozdizimi
        self.assertIn("| 1 | Not | TRUE |", md)
        s0, s1 = meta["sheets"]
        self.assertEqual((s0["no"], s0["name"], s0["pages"], s0["range"]), (1, "Özet", [1], "A1:C3"))
        # .ods formulleri content.xml'den (table:formula) xlsx bicimiyle: '=FORMUL (önbellek: DEGER)'
        self.assertEqual((s0["rows"], s0["cols"], s0["formulas"], s0["hidden"]), (3, 3, 1, False))
        self.assertEqual((s1["no"], s1["name"], s1["pages"], s1["range"]), (2, "İkinci Sayfa", [2], "A1:B1"))
        self.assertEqual(len(r["tables"]), 2)
        t0 = r["tables"][0]
        self.assertEqual(t0["kind"], "xlsx")
        self.assertEqual(t0["sheet"], "Özet")
        self.assertEqual(t0["headers"], ["Ürün", "Adet", "Tarih"])
        self.assertEqual((t0["n_rows"], t0["n_cols"], t0["formulas"]), (2, 3, 1))
        self.assertTrue(md[t0["md_offset"]:].startswith("| satır | A | B | C |"))
        self.assertEqual(r["slides"], [])
        self.assertEqual(self.ofis.ods_donustur(p, "tablo")["meta"]["ext"], ".ods")
        self.assertTrue(callable(self.ofis.xls_donustur))
        self.assertEqual(self.ofis.kind_algila(Path("a.xls")), "xlsx")
        self.assertEqual(self.ofis.kind_algila(Path("a.ods")), "xlsx")
        # bozuk / eksik / yanlis ODS -> red
        bozuk = self.tmp / "bozuk.ods"
        bozuk.write_bytes(b"PK\x03\x04 bozuk")
        k, n = self.ofis.intake_dogrula(bozuk)
        self.assertFalse(k)
        self.assertIn("zip", n.lower())
        eksik = self.tmp / "eksik.ods"
        with zipfile.ZipFile(eksik, "w") as z:
            z.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet")
        k, n = self.ofis.intake_dogrula(eksik)
        self.assertFalse(k)
        self.assertIn("content.xml", n)
        xbozuk = self.tmp / "xbozuk.ods"
        with zipfile.ZipFile(xbozuk, "w") as z:
            z.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet")
            z.writestr("content.xml", "<office:document-content><bozuk")
        k, n = self.ofis.intake_dogrula(xbozuk)
        self.assertFalse(k)
        self.assertIn("bozuk XML", n)
        yanlis = self.tmp / "yanlis.ods"
        with zipfile.ZipFile(yanlis, "w") as z:
            z.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet")
            z.writestr("content.xml", "<x/>")
        k, n = self.ofis.intake_dogrula(yanlis)
        self.assertFalse(k)
        self.assertIn("bozuk ods", n)
        ole_ods = self.tmp / "ole.ods"
        ole_ods.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 32)
        k, n = self.ofis.intake_dogrula(ole_ods)
        self.assertFalse(k)
        self.assertIn("OLE", n)
        # .xls: OLE basligi gecerli bicim; calamine acamazsa bozuk/şifreli red
        sahte_xls = self.tmp / "sahte.xls"
        sahte_xls.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 400)
        k, n = self.ofis.intake_dogrula(sahte_xls)
        self.assertFalse(k)
        self.assertTrue(("bozuk xls" in n) or ("sifreli xls" in n), n)
        metin_xls = self.tmp / "metin.xls"
        metin_xls.write_text("bu xls degil", encoding="utf-8")
        k, n = self.ofis.intake_dogrula(metin_xls)
        self.assertFalse(k)
        self.assertIn("bozuk xls", n)
        (self.tmp / "bos.xls").write_bytes(b"")
        self.assertFalse(self.ofis.intake_dogrula(self.tmp / "bos.xls")[0])
        with self.assertRaises(ValueError):
            self.ofis.calamine_donustur(sahte_xls, "sahte", ".xls")

    def test_csv_cp1254_noktali_ayirici_ve_tsv(self):
        p = self.tmp / "veri.csv"
        satirlar = ["Ürün;Adet;Birim"] + [f"ürün-{i};{i};adet" for i in range(1, 1001)]
        p.write_bytes("\r\n".join(satirlar).encode("cp1254"))
        r = self.ofis.donustur_eser(p, "veri")
        md, meta = r["md"], r["meta"]
        self.assertEqual(meta["kind"], "csv")
        self.assertEqual(meta["encoding"], "cp1254")
        self.assertEqual(meta["delimiter"], ";")
        self.assertEqual((meta["rows"], meta["cols"]), (1000, 3))
        self.assertEqual(meta["redacted"], 0)
        self.assertGreater(meta["pages"][-1], 1)
        self.assertEqual(meta["pages"], list(range(1, meta["pages"][-1] + 1)))
        bloklar_ = bloklar(md)
        self.assertEqual(len(bloklar_), meta["pages"][-1])
        for b in bloklar_:
            self.assertLessEqual(len(b), 2400)
            self.assertIn("| Ürün | Adet | Birim |", b)  # baslik her blokta
            self.assertIn("| --- | --- | --- |", b)
            self.assertTrue(b.startswith("## Satırlar "))
        self.assertIn("| ürün-1 | 1 | adet |", md)
        self.assertIn("| ürün-1000 | 1000 | adet |", md)
        t = r["tables"][0]
        self.assertEqual(t["kind"], "csv")
        self.assertIsNone(t["sheet"])
        self.assertEqual(t["range"], "A1:C1001")
        self.assertEqual(t["headers"], ["Ürün", "Adet", "Birim"])
        self.assertEqual((t["n_rows"], t["n_cols"], t["formulas"]), (1000, 3, 0))
        self.assertEqual(t["pages"], meta["pages"])
        self.assertTrue(md[t["md_offset"]:].startswith("| Ürün | Adet | Birim |"))
        # TSV
        q = self.tmp / "tablo.tsv"
        q.write_text("ad\tdeger\nalfa\t1\nbeta\t2\n", encoding="utf-8")
        r2 = self.ofis.donustur_eser(q, "tablo")
        self.assertEqual(r2["meta"]["kind"], "csv")
        self.assertEqual(r2["meta"]["delimiter"], "\t")
        self.assertEqual(r2["meta"].get("format"), "tsv")
        self.assertIn("| alfa | 1 |", r2["md"])

    def test_html_temizlik_ve_markdown(self):
        p = self.tmp / "sayfa.html"
        p.write_text(HTML_ORNEK, encoding="utf-8")
        r = self.ofis.donustur_eser(p, "sayfa")
        md, meta = r["md"], r["meta"]
        self.assertEqual(meta["kind"], "html")
        self.assertEqual(meta["title"], "Deneme Sayfası")
        self.assertEqual(meta["redacted"], 0)
        self.assertIn("# Deneme Sayfası", md)
        self.assertIn("Deneme Başlığı", md)
        self.assertIn("**kalın**", md)
        self.assertIn("| İtki | 12 N |", md)
        self.assertIn("- Birinci madde", md)
        for yasak in ("alert", "GIZLI_SCRIPT_KODU", "onclick", "javascript:", "color: red"):
            self.assertNotIn(yasak, md)
        self.assertGreaterEqual(page_markers(md)[0][0], 1)
        for b in bloklar(md):
            self.assertLessEqual(len(b), 2400)
        self.assertEqual(r["tables"], [])
        self.assertEqual(r["slides"], [])

    def test_epub_bolumler_spine_sirasi(self):
        p = self.tmp / "kitap.epub"
        make_epub(p, [("Birinci Bölüm", ["Giriş paragrafı burada.", "İkinci paragraf."]),
                      ("İkinci Bölüm", ["Kesit analizi anlatılır."]),
                      ("Üçüncü Bölüm", ["Sonuç ve değerlendirme."])], title="Örnek E-Kitap")
        r = self.ofis.donustur_eser(p, "kitap")
        md, meta = r["md"], r["meta"]
        self.assertEqual(meta["kind"], "epub")
        self.assertEqual(meta["chapters"], 3)
        self.assertEqual(meta["title"], "Örnek E-Kitap")
        self.assertEqual(meta["redacted"], 0)
        self.assertEqual([n for n, _ in page_markers(md)], [1, 2, 3])
        self.assertIn("<!-- s.1 -->\n# Birinci Bölüm", md)
        self.assertIn("<!-- s.2 -->\n# İkinci Bölüm", md)
        self.assertIn("<!-- s.3 -->\n# Üçüncü Bölüm", md)
        self.assertIn("Giriş paragrafı burada.", md)
        self.assertIn("Kesit analizi anlatılır.", md)
        self.assertEqual(meta["chapter_titles"], ["Birinci Bölüm", "İkinci Bölüm", "Üçüncü Bölüm"])

    def test_ipynb_hucre_markdown_kod_cikti(self):
        p = self.tmp / "defter.ipynb"
        make_ipynb(p)
        r = self.ofis.donustur_eser(p, "defter")
        md, meta = r["md"], r["meta"]
        self.assertEqual(meta["kind"], "ipynb")
        self.assertEqual(meta["cells"], 2)
        self.assertEqual((meta["code_cells"], meta["markdown_cells"]), (1, 1))
        self.assertEqual(meta["kernel"], "python")
        self.assertEqual(meta["redacted"], 0)
        self.assertEqual([n for n, _ in page_markers(md)], [1, 2])
        self.assertIn("# Deney Notu", md)
        self.assertIn("```python\nprint('merhaba')\nsonuc = 2 + 2\nsonuc\n```", md)
        self.assertIn("**Çıktı:**", md)
        self.assertIn("merhaba", md)
        self.assertIn("```text\nmerhaba\n4\n```", md)
        for b in bloklar(md):
            self.assertLessEqual(len(b), 2400)


class IntakeVeGizlilikTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ofis = load_mod("ofis_donustur_ut", OFIS)

    def setUp(self):
        self.tmp = make_temp_dir()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_intake_gecerli_dosyalar(self):
        raw = self.tmp / "raw"
        ornek_seti(raw)
        for ad in ("deneme.xlsx", "Sunum.pptx", "veri.csv", "sayfa.html", "kitap.epub",
                   "defter.ipynb"):
            with self.subTest(ad=ad):
                self.assertEqual(self.ofis.intake_dogrula(raw / ad), (True, "ok"))
        metin = load_mod("metin_donustur_ut", METIN)
        for ad in ("notlar.txt", "rapor.docx"):
            with self.subTest(ad=ad):
                self.assertEqual(metin.intake_dogrula(raw / ad), (True, "ok"))

    def test_intake_bozuk_zip_ve_ole_reddedilir(self):
        raw = self.tmp / "raw"
        raw.mkdir()
        (raw / "bozuk.xlsx").write_bytes(b"PK\x03\x04 bu bozuk bir zip")
        k, n = self.ofis.intake_dogrula(raw / "bozuk.xlsx")
        self.assertFalse(k)
        self.assertIn("zip", n.lower())
        (raw / "sifreli.xlsx").write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 32)
        k, n = self.ofis.intake_dogrula(raw / "sifreli.xlsx")
        self.assertFalse(k)
        self.assertIn("OLE", n)
        (raw / "eski.pptx").write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 32)
        k, n = self.ofis.intake_dogrula(raw / "eski.pptx")
        self.assertFalse(k)
        self.assertIn("OLE", n)
        (raw / "bos.csv").write_bytes(b"")
        self.assertFalse(self.ofis.intake_dogrula(raw / "bos.csv")[0])
        (raw / "dokunma.pdf").write_bytes(b"%PDF-1.4")
        k, n = self.ofis.intake_dogrula(raw / "dokunma.pdf")
        self.assertFalse(k)
        self.assertIn("desteklenmeyen", n)

    def test_intake_makro_zip_bomb_eksik_ic_dosya(self):
        raw = self.tmp / "raw"
        raw.mkdir()
        gecerli = raw / "gecerli.xlsx"
        make_xlsx(gecerli, ornek_xlsx_sayfalari())
        makro = raw / "makro.xlsx"
        shutil.copyfile(gecerli, makro)
        with zipfile.ZipFile(makro, "a") as z:
            z.writestr("xl/vbaProject.bin", b"sahte makro")
        k, n = self.ofis.intake_dogrula(makro)
        self.assertFalse(k)
        self.assertIn("makro", n.lower())
        # zip-bomb: oran > 100x (400 KB sifir ~ 400 bayta sikisir)
        bomb = raw / "bomb.xlsx"
        with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("xl/workbook.xml", b"0" * 400000)
        k, n = self.ofis.intake_dogrula(bomb)
        self.assertFalse(k)
        self.assertIn("zip bomb", n)
        # zip-bomb: cok fazla uye (esik gecici dusurulur)
        cok = raw / "cok.xlsx"
        with zipfile.ZipFile(cok, "w", zipfile.ZIP_DEFLATED) as z:
            for i in range(4):
                z.writestr(f"xl/p{i}.xml", "<x/>")
        eski = self.ofis.ZIP_MAKS_UYE
        self.ofis.ZIP_MAKS_UYE = 3
        try:
            k, n = self.ofis.intake_dogrula(cok)
        finally:
            self.ofis.ZIP_MAKS_UYE = eski
        self.assertFalse(k)
        self.assertIn("zip bomb", n)
        # beklenen ic dosya yok
        eksik = raw / "eksik.pptx"
        with zipfile.ZipFile(eksik, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("ppt/baska.xml", "<x/>")
        k, n = self.ofis.intake_dogrula(eksik)
        self.assertFalse(k)
        self.assertIn("beklenen ic dosya yok: ppt/presentation.xml", n)
        # bozuk ana XML
        bozuk_xml = raw / "bozukxml.xlsx"
        with zipfile.ZipFile(bozuk_xml, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("xl/workbook.xml", "<workbook><bozuk")
        k, n = self.ofis.intake_dogrula(bozuk_xml)
        self.assertFalse(k)
        self.assertIn("bozuk XML", n)

    def test_intake_metin_turleri_ikili_bos_ve_ipynb(self):
        raw = self.tmp / "raw"
        raw.mkdir()
        (raw / "ikili.csv").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00IHDR")
        k, n = self.ofis.intake_dogrula(raw / "ikili.csv")
        self.assertFalse(k)
        self.assertIn("NUL", n)
        (raw / "ikili.html").write_bytes(b"<html>\x00</html>")
        self.assertFalse(self.ofis.intake_dogrula(raw / "ikili.html")[0])
        (raw / "bos.html").write_text("   \n\t ", encoding="utf-8")
        self.assertFalse(self.ofis.intake_dogrula(raw / "bos.html")[0])
        (raw / "bozuk.ipynb").write_text("{bu json degil", encoding="utf-8")
        k, n = self.ofis.intake_dogrula(raw / "bozuk.ipynb")
        self.assertFalse(k)
        self.assertIn("ipynb", n.lower())
        (raw / "cellsiz.ipynb").write_text('{"nbformat": 4}', encoding="utf-8")
        self.assertFalse(self.ofis.intake_dogrula(raw / "cellsiz.ipynb")[0])
        (raw / "ikili.ipynb").write_bytes(b"\x00\x01\x02")
        self.assertFalse(self.ofis.intake_dogrula(raw / "ikili.ipynb")[0])

    def test_redaksiyon_hooku_ve_dosya_denetle(self):
        import types
        raw = self.tmp / "raw"
        raw.mkdir()
        (raw / "gizli.csv").write_text("ad;deger\nalfa;GIZLI_ANAHTAR\nbeta;2\n", encoding="utf-8")
        sahte = types.ModuleType("gizlilik_tara")

        def redakte(metin):
            yeni = metin.replace("GIZLI_ANAHTAR", "[REDACTED:TEST]")
            adet = 1 if yeni != metin else 0
            return {"metin": yeni, "bulgular": [{"tur": "TEST", "adet": adet, "satir": 2}] if adet else [],
                    "toplam": adet}

        sahte.redakte = redakte
        sahte.dosya_denetle = lambda p: ({"karar": "red", "neden": "test: dosya adi yasak", "uyarilar": []}
                                         if "yasak" in Path(p).name.lower()
                                         else {"karar": "kabul", "neden": "ok", "uyarilar": []})
        eski = sys.modules.get("gizlilik_tara", _YOK)
        sys.modules["gizlilik_tara"] = sahte
        try:
            r = self.ofis.donustur_eser(raw / "gizli.csv", "gizli")
            self.assertEqual(r["meta"]["redacted"], 1)
            self.assertIn("[REDACTED:TEST]", r["md"])
            self.assertNotIn("GIZLI_ANAHTAR", r["md"])
            # dosya_denetle red -> intake red
            p = raw / "yasak.xlsx"
            make_xlsx(p, ornek_xlsx_sayfalari())
            k, n = self.ofis.intake_dogrula(p)
            self.assertFalse(k)
            self.assertEqual(n, "test: dosya adi yasak")
            ok = raw / "serbest.xlsx"
            make_xlsx(ok, ornek_xlsx_sayfalari())
            self.assertEqual(self.ofis.intake_dogrula(ok), (True, "ok"))
        finally:
            if eski is _YOK:
                sys.modules.pop("gizlilik_tara", None)
            else:
                sys.modules["gizlilik_tara"] = eski


# --------------------------------------------------------------------------- #
# Uctan uca: metin_donustur.isle -> cleaned + _meta.json + indeks + log -> space_ofis
# --------------------------------------------------------------------------- #
class UctanUcaTests(unittest.TestCase):
    GECERLI = ("defter", "deneme", "kitap", "notlar", "rapor", "sayfa", "sunum", "veri")
    HATALI = ("bomb", "bozuk", "makro", "sifreli")

    @classmethod
    def setUpClass(cls):
        cls.metin = load_mod("metin_donustur_ut", METIN)
        cls.ofis = load_mod("ofis_donustur_ut", OFIS)
        cls.space_ofis = load_mod("space_ofis_ut", SPACE_OFIS)

    @staticmethod
    def _bozuklari_ekle(raw: Path) -> None:
        (raw / "bozuk.xlsx").write_bytes(b"PK\x03\x04 bu bozuk bir zip")
        (raw / "sifreli.pptx").write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64)
        shutil.copyfile(raw / "deneme.xlsx", raw / "makro.xlsx")
        with zipfile.ZipFile(raw / "makro.xlsx", "a") as z:
            z.writestr("xl/vbaProject.bin", b"sahte makro")
        with zipfile.ZipFile(raw / "bomb.xlsx", "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("xl/workbook.xml", b"0" * 400000)

    def setUp(self):
        self.tmp = make_temp_dir()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.space = make_space(self.tmp / "space1")
        self.raw = self.space / "sources" / "raw"
        ornek_seti(self.raw)
        self._bozuklari_ekle(self.raw)
        self.cleaned = self.space / "cleaned"
        self.n = self.metin.isle(self.space, sessiz=True)

    def _md(self, slug):
        return (self.cleaned / slug / f"{slug}.md").read_text(encoding="utf-8")

    def _meta(self, slug):
        return json.loads((self.cleaned / slug / "_meta.json").read_text(encoding="utf-8"))

    def _md_kurallari(self, md):
        pm = page_markers(md)
        self.assertTrue(pm)
        self.assertEqual([n for n, _ in pm], list(range(1, len(pm) + 1)))
        for b in bloklar(md):
            self.assertLessEqual(len(b), 2400)

    def _jsonl(self, rel):
        p = self.space / rel
        if not p.is_file():
            return []
        return [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]

    def test_meta_cleaned_indeksler_ve_loglar(self):
        self.assertEqual(self.n, {"islenen": 8, "atlanan": 0, "hatali": 4})
        for slug in self.GECERLI:
            with self.subTest(slug=slug):
                self.assertTrue((self.cleaned / slug / f"{slug}.md").is_file())
                self.assertTrue((self.cleaned / slug / "_meta.json").is_file())
        for slug in self.HATALI:
            self.assertFalse((self.cleaned / slug / f"{slug}.md").exists())
        kinds = {s: self._meta(s)["kind"] for s in self.GECERLI}
        self.assertEqual(kinds, {"defter": "ipynb", "deneme": "xlsx", "kitap": "epub", "notlar": "book",
                                 "rapor": "docx", "sayfa": "html", "sunum": "pptx", "veri": "csv"})
        for slug in ("defter", "deneme", "kitap", "rapor", "sayfa", "sunum", "veri"):
            self.assertEqual(self._meta(slug)["redacted"], 0)
            self._md_kurallari(self._md(slug))
        # xlsx md icerigi
        md = self._md("deneme")
        self.assertIn("=A2*B2 (önbellek: 12)", md)
        self.assertIn("=SUM(C2:C3) (önbellek: 42)", md)
        self.assertIn("(önbellek yok)", md)
        self.assertIn("Birleşik hücre: A1:C1 = Başlık", md)
        self.assertIn("2024-03-05", md)
        self.assertIn("_(gizli sayfa)_", md)
        # tables.jsonl: 3 xlsx sayfa + 1 csv + 1 pptx tablo = 5
        tables = self._jsonl("index/tables/tables.jsonl")
        self.assertEqual(len(tables), 5)
        self.assertEqual(len({t["table_id"] for t in tables}), 5)
        deneme_t = [t for t in tables if t["book"] == "deneme"]
        self.assertEqual([t["sheet"] for t in deneme_t], ["Özet", "Formuller", "Gizli"])
        for t in tables:
            for alan in ("table_id", "book", "kind", "sheet", "pages", "range", "headers",
                         "n_rows", "n_cols", "formulas", "md_offset"):
                self.assertIn(alan, t)
            kitap_md = self._md(t["book"])
            self.assertGreaterEqual(t["md_offset"], 0)
            self.assertLess(t["md_offset"], len(kitap_md))
        t_f = deneme_t[1]
        self.assertEqual(t_f["headers"], ["Ürün", "Adet", "Tutar", "Toplam"])
        self.assertEqual((t_f["n_rows"], t_f["n_cols"], t_f["formulas"]), (2, 4, 4))
        self.assertTrue(self._md("deneme")[t_f["md_offset"]:].startswith("| satır | A | B | C | D |"))
        csv_t = [t for t in tables if t["book"] == "veri"]
        self.assertEqual(len(csv_t), 1)
        self.assertIsNone(csv_t[0]["sheet"])
        self.assertTrue(self._md("veri")[csv_t[0]["md_offset"]:].startswith("| Ürün | Adet | Birim |"))
        pptx_t = [t for t in tables if t["book"] == "sunum"]
        self.assertEqual(len(pptx_t), 1)
        self.assertEqual((pptx_t[0]["sheet"], pptx_t[0]["pages"]), ("Slayt 4", [4]))
        self.assertTrue(self._md("sunum")[pptx_t[0]["md_offset"]:].startswith("**Tablo 1:**"))
        # slides.jsonl: 10 slayt
        slides = self._jsonl("index/slides.jsonl")
        self.assertEqual(len(slides), 10)
        self.assertEqual([s["slide_no"] for s in slides], list(range(1, 11)))
        for s in slides:
            self.assertEqual(s["book"], "sunum")
            for alan in ("book", "slide_no", "pages", "title", "bullets", "notes_chars",
                         "images", "tables"):
                self.assertIn(alan, s)
        self.assertGreater(slides[1]["notes_chars"], 0)
        self.assertGreater(slides[2]["notes_chars"], 0)
        self.assertEqual(sum(1 for s in slides if s["notes_chars"] > 0), 2)
        self.assertEqual(slides[3]["tables"], 1)
        self.assertEqual(slides[4]["images"], 1)
        # loglar
        metin_csv = (self.space / "outputs" / "logs" / "metin_donustur.csv").read_text(encoding="utf-8")
        ofis_csv_yol = self.space / "outputs" / "logs" / "ofis_donustur.csv"
        self.assertTrue(ofis_csv_yol.is_file())
        with open(ofis_csv_yol, encoding="utf-8", newline="") as f:
            satirlar = list(csv.reader(f))
        self.assertEqual(satirlar[0], ["file", "slug", "kind", "status", "note", "at"])
        durum = {(r[0], r[3]) for r in satirlar[1:]}
        self.assertIn(("deneme.xlsx", "ok"), durum)
        self.assertIn(("bozuk.xlsx", "hata"), durum)
        self.assertIn(("makro.xlsx", "hata"), durum)
        self.assertIn(("bomb.xlsx", "hata"), durum)
        self.assertIn(("sifreli.pptx", "hata"), durum)
        hata_notlari = {r[0]: r[4] for r in satirlar[1:] if r[3] == "hata"}
        self.assertIn("OLE", hata_notlari["sifreli.pptx"])
        self.assertIn("makro", hata_notlari["makro.xlsx"].lower())
        self.assertIn("zip bomb", hata_notlari["bomb.xlsx"])
        with open(self.space / "outputs" / "logs" / "metin_donustur.csv", encoding="utf-8", newline="") as f:
            mrows = list(csv.reader(f))
        self.assertEqual(mrows[0], ["file", "slug", "status", "note", "at"])  # eski sema korunur
        m_durum = {(r[0], r[1], r[2]) for r in mrows[1:]}
        self.assertIn(("bozuk.xlsx", "bozuk", "hata"), m_durum)
        self.assertIn(("deneme.xlsx", "deneme", "ok"), m_durum)
        self.assertIn(("notlar.txt", "notlar", "ok"), m_durum)
        self.assertIn("bozuk.xlsx", metin_csv)

    def test_space_ofis_tablo(self):
        so = self.space_ofis
        out = so.cmd_table(self.space, "deneme", "Formuller", formula=True)
        self.assertFalse(out.startswith("hata:"), out)
        self.assertIn("=A2*B2", out)
        self.assertIn("12", out)
        self.assertIn("=SUM(C2:C3)", out)
        self.assertIn("42", out)
        self.assertIn("(önbellek yok)", out)
        self.assertIn("C2 =A2*B2 (önbellek: 12)", out)
        self.assertNotIn("Ürün", out)  # yalniz formul satirlari
        # kesit: A1:C3 -> A2=Kalem, C2 formulu, D kolonu yok
        kesit = so.cmd_table(self.space, "deneme", "Formuller", range_="A1:C3")
        self.assertFalse(kesit.startswith("hata:"), kesit)
        self.assertIn("A1=Ürün", kesit)
        self.assertIn("A2=Kalem", kesit)
        self.assertIn("C2 =A2*B2 (önbellek: 12)", kesit)
        self.assertIn("C3 =A3*B3 (önbellek: 30)", kesit)
        self.assertNotIn("Toplam", kesit)
        self.assertNotIn("D2", kesit)
        # tek hucre kesiti
        tek = so.cmd_table(self.space, "deneme", "2", range_="D2")
        self.assertIn("D2 =SUM(C2:C3) (önbellek: 42)", tek)
        # tam sayfa (fold + ilk 40 satir basligi)
        tam = so.cmd_table(self.space, "deneme", "ozet")
        self.assertFalse(tam.startswith("hata:"), tam)
        self.assertIn("sayfa 1/3: Özet", tam)
        self.assertIn("| satır | A | B | C |", tam)
        self.assertIn("Birleşik hücre: A1:C1 = Başlık", tam)
        self.assertIn("| 4 | 2024-03-05 | tarih |  |", tam)
        gizli = so.cmd_table(self.space, "den", "Gizli")
        self.assertIn("Gizli veri", gizli)
        self.assertIn("· gizli", gizli)
        self.assertIn("sayfa 3/3: Gizli", gizli)
        # ilk sayfa (bos sheet adi)
        ilk = so.cmd_table(self.space, "deneme", "")
        self.assertIn("Özet", ilk)
        # csv
        c = so.cmd_table(self.space, "veri", "")
        self.assertFalse(c.startswith("hata:"), c)
        self.assertIn("1000 satır × 3 sütun", c)
        self.assertIn("kodlama cp1254", c)
        self.assertIn("| Ürün | Adet | Birim |", c)
        self.assertIn("| ürün-1 | 1 | adet |", c)
        self.assertIn("satır daha", c)
        ckes = so.cmd_table(self.space, "veri", "x", range_="A1:C2")
        self.assertIn("A1=Ürün", ckes)
        self.assertIn("C2=adet", ckes)
        self.assertIn("A2=ürün-1", ckes)
        self.assertIn("formül yok", so.cmd_table(self.space, "veri", "", formula=True))
        # hatalar 'hata: ' ile baslar
        for args, kw in ((("yokboylekitap", "Formuller"), {}),
                         (("deneme", "OlmayanSayfa"), {}),
                         (("deneme", "Formuller"), {"range_": "ZZZ"}),
                         (("sayfa", "1"), {}),
                         (("sunum", "Slayt 4"), {})):
            with self.subTest(args=args):
                h = so.cmd_table(self.space, args[0], args[1], **kw)
                self.assertTrue(h.startswith("hata: "), h[:80])

    def test_space_ofis_slayt(self):
        so = self.space_ofis
        out = so.cmd_slide(self.space, "sunum", 3)
        self.assertFalse(out.startswith("hata:"), out)
        self.assertIn("slayt 3/10", out)
        self.assertIn("## Slayt 3: Başlık 3", out)
        self.assertIn("- Madde 3.1", out)
        self.assertIn("  - Alt madde 3.1.1", out)
        self.assertIn("**Notlar:** Not satırı 1", out)
        self.assertIn("Not satırı 2: vortex ring koruması", out)
        self.assertRegex(out, r"slayt 3/10 · 3 madde · not 47 kar · görsel 0 · tablo 0")
        n2 = so.cmd_slide(self.space, "sun", "2")
        self.assertIn("Konuşmacı notu", n2)
        n4 = so.cmd_slide(self.space, "sunum", 4)
        self.assertIn("**Tablo 1:**", n4)
        self.assertIn("| Parametre | Değer |", n4)
        self.assertIn("| İtki | 12 N |", n4)
        n5 = so.cmd_slide(self.space, "sunum", 5)
        self.assertIn("_(1 görsel)_", n5)
        self.assertIn("görsel 1", n5)
        for kitap, no in (("sunum", 11), ("sunum", "abc"), ("sunum", 0), ("deneme", 1),
                          ("yokboyle", 1), ("sayfa", 1)):
            with self.subTest(kitap=kitap, no=no):
                h = so.cmd_slide(self.space, kitap, no)
                self.assertTrue(h.startswith("hata: "), h[:80])
        # slayt ayirici coklu blok: meta'siz md'de '## Slayt N:' fallback
        yol = self.cleaned / "sunum" / "_meta.json"
        yedek = yol.read_text(encoding="utf-8")
        try:
            yol.write_text("{}", encoding="utf-8")
            fb = so.cmd_slide(self.space, "sunum", 4)
            self.assertIn("## Slayt 4: Başlık 4", fb)
        finally:
            yol.write_text(yedek, encoding="utf-8")

    def test_docx_zengin_ve_eski_davranis(self):
        md = self._md("rapor")
        self.assertIn("Giriş", md)
        self.assertIn("Gövde paragrafı burada.", md)
        if self.ofis.zengin_var():
            self.assertIn("DIPNOT-ONEMLI-ACIKLAMA", md)
            self.assertIn("USTBILGI-GIZLI-BASLIK", md)
            self.assertIn("ALTBILGI-SAYFA-NUMARASI", md)
            self.assertIn("YORUM-GOZDEN-GECIRME", md)
        # A yolu (kutuphaneler bloklu): eski docx_metin davranisi birebir
        s2 = make_space(self.tmp / "space_docx_a")
        make_zengin_docx(s2 / "sources" / "raw" / "rapor.docx")
        metin_a = load_mod("metin_donustur_ut_a", METIN)
        with bloklu():
            n = metin_a.isle(s2, sessiz=True)
        self.assertEqual(n, {"islenen": 1, "atlanan": 0, "hatali": 0})
        md_a = (s2 / "cleaned" / "rapor" / "rapor.md").read_text(encoding="utf-8")
        self.assertIn("# Giriş", md_a)
        self.assertIn("Gövde paragrafı burada.", md_a)
        self.assertIn("Dipnotlu cümle", md_a)
        self.assertNotIn("USTBILGI-GIZLI-BASLIK", md_a)
        self.assertNotIn("DIPNOT-ONEMLI-ACIKLAMA", md_a)
        self.assertEqual(json.loads((s2 / "cleaned" / "rapor" / "_meta.json").read_text(encoding="utf-8"))["kind"], "docx")

    def test_resume_ve_redo(self):
        t1 = self._jsonl("index/tables/tables.jsonl")
        s1 = self._jsonl("index/slides.jsonl")
        n2 = self.metin.isle(self.space, sessiz=True)
        self.assertEqual(n2, {"islenen": 0, "atlanan": 8, "hatali": 4})
        self.assertEqual(self._jsonl("index/tables/tables.jsonl"), t1)
        self.assertEqual(self._jsonl("index/slides.jsonl"), s1)
        n3 = self.metin.isle(self.space, redo=True, sessiz=True)
        self.assertEqual(n3, {"islenen": 8, "atlanan": 0, "hatali": 4})
        self.assertEqual(self._jsonl("index/tables/tables.jsonl"), t1)
        self.assertEqual(self._jsonl("index/slides.jsonl"), s1)

    def test_a_yolu_uctan_uca_b_ile_ayni_md(self):
        space2 = make_space(self.tmp / "space2")
        ornek_seti(space2 / "sources" / "raw")
        metin_a = load_mod("metin_donustur_ut_a", METIN)
        with bloklu():
            n = metin_a.isle(space2, sessiz=True)
        self.assertEqual(n, {"islenen": 8, "atlanan": 0, "hatali": 0})
        for slug in ("defter", "deneme", "kitap", "notlar", "sayfa", "sunum", "veri"):
            with self.subTest(slug=slug):
                md_b = (self.cleaned / slug / f"{slug}.md").read_text(encoding="utf-8")
                md_a = (space2 / "cleaned" / slug / f"{slug}.md").read_text(encoding="utf-8")
                self.assertEqual(md_b, md_a)
        meta_a = json.loads((space2 / "cleaned" / "deneme" / "_meta.json").read_text(encoding="utf-8"))
        meta_b = self._meta("deneme")
        self.assertEqual(meta_a["engine"], "stdlib")
        if _b_kutuphaneleri_var():
            self.assertEqual(meta_b["engine"], "openpyxl")
        self.assertEqual(meta_a["sheets"], meta_b["sheets"])
        self.assertEqual(json.loads((space2 / "cleaned" / "sunum" / "_meta.json").read_text(encoding="utf-8"))["slides"],
                         self._meta("sunum")["slides"])
        for rel in ("index/tables/tables.jsonl", "index/slides.jsonl"):
            with self.subTest(rel=rel):
                self.assertEqual(self._jsonl_b(space2, rel), self._jsonl(rel))
        # A yolunda da space_ofis calisir
        out = self.space_ofis.cmd_table(space2, "deneme", "Formuller", formula=True)
        self.assertIn("=A2*B2 (önbellek: 12)", out)
        self.assertIn("=SUM(C2:C3) (önbellek: 42)", out)
        self.assertIn("## Slayt 3: Başlık 3", self.space_ofis.cmd_slide(space2, "sunum", 3))

    def test_ods_xls_ve_ikili_katalog_metin_isle_uctan_uca(self):
        space = make_space(self.tmp / "space_k7")
        raw = space / "sources" / "raw"
        make_ods(raw / "tablo.ods", ornek_ods_sayfalari())
        (raw / "resim.png").write_bytes(PNG_1X1)
        (raw / "eski.doc").write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64)
        (raw / "bozuk.xls").write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 400)
        (raw / "notlar.json").write_text('{"konu": "kanat", "deger": 3}', encoding="utf-8")
        # gorsel_donustur yokmus gibi: PNG eski ikili katalog davranisina duser (LLM cagrilmaz);
        # ms-office-com KAPALI: eski .doc COM denenmeden ikili katalog yoluna gider (hizli, COM'suz).
        from unittest import mock
        with mock.patch.object(self.metin, "_gorsel", return_value=None), \
                mock.patch.dict(os.environ, {"KOVAN_MSOFFICE_COM": "0"}):
            n = self.metin.isle(space, sessiz=True)
        self.assertEqual(n, {"islenen": 4, "atlanan": 0, "hatali": 1})
        meta = json.loads((space / "cleaned" / "tablo" / "_meta.json").read_text(encoding="utf-8"))
        self.assertEqual((meta["kind"], meta["engine"], meta["ext"]), ("xlsx", "calamine", ".ods"))
        tables = self._jsonl_b(space, "index/tables/tables.jsonl")
        self.assertEqual([(t["book"], t["sheet"]) for t in tables],
                         [("tablo", "Özet"), ("tablo", "İkinci Sayfa")])
        out = self.space_ofis.cmd_table(space, "tablo", "Özet")
        self.assertFalse(out.startswith("hata:"), out)
        self.assertIn("sayfa 1/2: Özet", out)
        self.assertIn("| 2 | Kalem | 5 | 2024-03-05 |", out)
        self.assertIn("C3 =SUM(B2:B3) (önbellek: 12.5)",
                      self.space_ofis.cmd_table(space, "tablo", "Özet", formula=True))
        res_md = (space / "cleaned" / "resim" / "resim.md").read_text(encoding="utf-8")
        self.assertIn("# resim.png", res_md)
        self.assertIn("- tür: ikili dosya (içerik çıkarılamadı)", res_md)
        try:
            import PIL  # noqa: F401
            self.assertIn("- görsel: PNG 1×1", res_md)
        except ImportError:
            pass
        self.assertEqual(json.loads((space / "cleaned" / "resim" / "_meta.json").read_text(encoding="utf-8")),
                         {"kind": "binary", "ext": ".png", "redacted": 0})
        eski_md = (space / "cleaned" / "eski" / "eski.md").read_text(encoding="utf-8")
        self.assertIn("eski Office ikili biçimi (OLE)", eski_md)
        eski_meta = json.loads((space / "cleaned" / "eski" / "_meta.json").read_text(encoding="utf-8"))
        self.assertEqual((eski_meta["kind"], eski_meta["ext"], eski_meta["ceviri"]),
                         ("binary", ".doc", "yok"))
        self.assertEqual(eski_meta["kaynak_bicim"], ".doc")
        notlar_meta = json.loads((space / "cleaned" / "notlar" / "_meta.json").read_text(encoding="utf-8"))
        self.assertEqual((notlar_meta["kind"], notlar_meta["ext"], notlar_meta["redacted"]),
                         ("text", ".json", 0))
        csv_text = (space / "outputs" / "logs" / "metin_donustur.csv").read_text(encoding="utf-8")
        self.assertIn("bozuk.xls,bozuk,hata", csv_text)
        hata_satiri = [ln for ln in csv_text.splitlines() if ln.startswith("bozuk.xls,")][0]
        self.assertTrue(("bozuk xls" in hata_satiri) or ("sifreli xls" in hata_satiri), hata_satiri)
        self.assertIn("tablo.ods,tablo,ok", csv_text)
        self.assertFalse((space / "cleaned" / "bozuk").exists())

    @staticmethod
    def _jsonl_b(space, rel):
        p = space / rel
        if not p.is_file():
            return []
        return [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]

    def test_ofis_isle_standalone_ve_slug_uyumu(self):
        s_b = make_space(self.tmp / "space_b")
        raw_b = s_b / "sources" / "raw"
        raw_b.mkdir(parents=True, exist_ok=True)
        (raw_b / "not.txt").write_text("duz metin", encoding="utf-8")
        make_xlsx(raw_b / "not.xlsx", ornek_xlsx_sayfalari())
        make_pptx(raw_b / "Sunum.pptx", ornek_pptx_slaytlari())
        n = self.ofis.isle(s_b, sessiz=True)
        self.assertEqual(n, {"islenen": 2, "atlanan": 0, "hatali": 0})
        self.assertTrue((s_b / "cleaned" / "not-2" / "not-2.md").is_file())
        self.assertTrue((s_b / "cleaned" / "sunum" / "sunum.md").is_file())
        self.assertFalse((s_b / "cleaned" / "not" / "not.md").exists())
        # metin_donustur ayni raw'i islerse ayni slug'lari uretir
        s_m = make_space(self.tmp / "space_m")
        raw_m = s_m / "sources" / "raw"
        raw_m.mkdir(parents=True, exist_ok=True)
        for ad in ("not.txt", "not.xlsx", "Sunum.pptx"):
            shutil.copyfile(raw_b / ad, raw_m / ad)
        nm = self.metin.isle(s_m, sessiz=True)
        self.assertEqual(nm, {"islenen": 3, "atlanan": 0, "hatali": 0})
        self.assertTrue((s_m / "cleaned" / "not" / "not.md").is_file())
        self.assertTrue((s_m / "cleaned" / "not-2" / "not-2.md").is_file())
        self.assertTrue((s_m / "cleaned" / "sunum" / "sunum.md").is_file())
        with open(s_b / "outputs" / "logs" / "ofis_donustur.csv", encoding="utf-8", newline="") as f:
            rows = list(csv.reader(f))
        self.assertEqual(rows[0], ["file", "slug", "kind", "status", "note", "at"])
        self.assertEqual({(r[0], r[1], r[2], r[3]) for r in rows[1:]},
                         {("Sunum.pptx", "sunum", "pptx", "ok"), ("not.xlsx", "not-2", "xlsx", "ok")})
        self.assertEqual(len(self._jsonl_b(s_b, "index/tables/tables.jsonl")), 4)  # 3 xlsx + 1 pptx
        self.assertEqual(len(self._jsonl_b(s_b, "index/slides.jsonl")), 10)
        n2 = self.ofis.isle(s_b, sessiz=True)
        self.assertEqual(n2, {"islenen": 0, "atlanan": 2, "hatali": 0})

    def test_cli_metin_ve_ofis(self):
        s = make_space(self.tmp / "space_cli")
        make_xlsx(s / "sources" / "raw" / "tablo.xlsx", ornek_xlsx_sayfalari())
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = self.ofis.main([str(s)])
        self.assertEqual(rc, 0, buf.getvalue())
        self.assertIn("OFIS DONUSTUR: islenen=1 atlanan=0 hatali=0", buf.getvalue())
        self.assertTrue((s / "cleaned" / "tablo" / "tablo.md").is_file())
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            rc = self.ofis.main([str(self.tmp / "yok-boyle-space")])
        self.assertEqual(rc, 2)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = self.space_ofis.main([str(s), "table", "tablo", "Formuller", "--formula"])
        self.assertEqual(rc, 0, buf.getvalue())
        self.assertIn("=A2*B2", buf.getvalue())
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = self.space_ofis.main([str(self.space), "slide", "sunum", "3"])
        self.assertEqual(rc, 0, buf.getvalue())
        self.assertIn("## Slayt 3: Başlık 3", buf.getvalue())


def _png_uret(w=96, h=64, renk=(200, 30, 30)) -> bytes:
    from PIL import Image
    import io as _io
    buf = _io.BytesIO()
    Image.new("RGB", (w, h), renk).save(buf, "PNG")
    return buf.getvalue()


class IcerikButunluguTestleri(unittest.TestCase):
    """8. tur: ofis hatti icerik butunlugu (yorum, grafik, gorsel, kirpma raporu, satir siniri...)."""

    def setUp(self):
        self.ofis = load_mod("ofis_donustur_ib", OFIS)
        self.tmp = make_temp_dir()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def _bloklu_donustur(self, src, slug, figures_dir=None):
        mod = load_mod("ofis_donustur_ib_a", OFIS)
        with bloklu():
            return mod.donustur_eser(src, slug, figures_dir=figures_dir)

    def _tasvir_mock(self, metin="Kırmızı dikdörtgen biçimli bir grafik."):
        return mock.patch("gorsel_donustur.aciklama_uret",
                          return_value={"metin": metin, "hata": None, "meta": {}})

    @staticmethod
    def _pipe_hucreler(ln):
        return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", ln.strip()[1:-1])]

    def test_xlsx_yorumlari_commentlist_altindan_okunur(self):
        p = self.tmp / "yorum.xlsx"
        make_xlsx(p, [{"name": "Özet", "comments": {"A1": "Ay kolonu", "B2": "Bu hücre satış adedidir"},
                       "rows": [["Ay", "Satış"], ["Oca", 10], ["Şub", 20]]}])
        r = self.ofis.donustur_eser(p, "yorum")
        md = r["md"]
        self.assertIn("Yorum A1: Ay kolonu", md)
        self.assertIn("Yorum B2: Bu hücre satış adedidir", md)
        self.assertEqual(r["meta"]["sheets"][0]["comments"], 2)
        self.assertEqual(self._bloklu_donustur(p, "yorum")["md"], md)
        # gercek openpyxl Comment: xl/comments/comment1.xml + sheet rels (standart konum)
        try:
            import openpyxl
            from openpyxl.comments import Comment
        except ImportError:
            return
        q = self.tmp / "ox_yorum.xlsx"
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Sayfa"
        ws["A1"] = "Başlık"
        ws["B2"] = 42
        ws["B2"].comment = Comment("Bu hücre satış adedidir", "Denetci")
        wb.save(q)
        rq = self.ofis.donustur_eser(q, "ox-yorum")
        self.assertIn("Yorum B2: Bu hücre satış adedidir", rq["md"])
        self.assertEqual(rq["meta"]["sheets"][0]["comments"], 1)

    def test_xlsx_grafikleri_bar_line_ve_bagimsiz_grafik(self):
        p = self.tmp / "grafik.xlsx"
        rows = [["Ay", "Satış", "Hedef"], ["Oca", 10, 12], ["Şub", 20, 22], ["Mar", 30, 28]]
        make_xlsx(p, [{"name": "Satış", "rows": rows, "charts": [
            {"tur": "bar", "title": "Aylık Satış", "kats": ["Oca", "Şub", "Mar"],
             "seriler": [("Satış", [10, 20, 30])], "kat_baslik": "Ay", "deger_baslik": "Adet"},
            {"tur": "line", "title": "Hedef Çizgi", "kats": ["Oca", "Şub", "Mar"],
             "seriler": [("Hedef", [12, 22, 28])]},
        ]}])
        r = self.ofis.donustur_eser(p, "grafik")
        md = r["md"]
        self.assertIn("### Grafik: Aylık Satış", md)
        self.assertIn("- tür: bar", md)
        self.assertIn("- kategori ekseni: Ay", md)
        self.assertIn("- kategoriler: Oca, Şub, Mar", md)
        self.assertIn("- değer ekseni: Adet", md)
        self.assertIn("- seri Satış: 10, 20, 30", md)
        self.assertIn("### Grafik: Hedef Çizgi", md)
        self.assertIn("- tür: line", md)
        self.assertIn("- seri Hedef: 12, 22, 28", md)
        self.assertEqual(r["meta"].get("charts"), 2)
        self.assertEqual(r["meta"]["sheets"][0].get("charts"), 2)
        self.assertEqual(self._bloklu_donustur(p, "grafik")["md"], md)
        # sayfaya baglanmamis grafik parcasi -> '## Grafikler' blogu
        q = self.tmp / "serbest.xlsx"
        shutil.copyfile(p, q)
        with zipfile.ZipFile(q, "a") as z:
            z.writestr("xl/charts/chart99.xml", _chart_xml_fixture(
                {"tur": "pie", "title": "Serbest Pasta", "kats": ["A", "B"], "seriler": [("Pay", [40, 60])]}))
        rs = self.ofis.donustur_eser(q, "serbest")
        self.assertIn("## Grafikler", rs["md"])
        self.assertIn("### Grafik: Serbest Pasta", rs["md"])
        self.assertIn("- tür: pie", rs["md"])
        self.assertIn("- seri Pay: 40, 60", rs["md"])
        self.assertEqual(rs["meta"].get("charts"), 3)
        self.assertTrue(rs["meta"].get("free_chart_pages"))
        # gercek openpyxl grafigi: onbellek YOK; ref'ler sayfa izgarasindan cozulur
        try:
            import openpyxl
            from openpyxl.chart import BarChart, LineChart, Reference
        except ImportError:
            return
        oq = self.tmp / "ox_grafik.xlsx"
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Satış"
        ws.append(["Ay", "Satış", "Hedef"])
        for ay, s, h in [("Oca", 10, 12), ("Şub", 20, 22), ("Mar", 30, 28)]:
            ws.append([ay, s, h])
        ch = BarChart()
        ch.title = "Aylık Satış"
        ch.x_axis.title = "Ay"
        ch.y_axis.title = "Adet"
        ch.add_data(Reference(ws, min_col=2, min_row=1, max_row=4), titles_from_data=True)
        ch.set_categories(Reference(ws, min_col=1, min_row=2, max_row=4))
        ws.add_chart(ch, "E2")
        ch2 = LineChart()
        ch2.title = "Hedef Çizgi"
        ch2.add_data(Reference(ws, min_col=3, min_row=1, max_row=4), titles_from_data=True)
        ch2.set_categories(Reference(ws, min_col=1, min_row=2, max_row=4))
        ws.add_chart(ch2, "E20")
        wb.save(oq)
        ro = self.ofis.donustur_eser(oq, "ox-grafik")
        omd = ro["md"]
        self.assertIn("### Grafik: Aylık Satış", omd)
        self.assertIn("- tür: bar", omd)
        self.assertIn("- kategori ekseni: Ay", omd)
        self.assertIn("- kategoriler: Oca, Şub, Mar", omd)
        self.assertIn("- değer ekseni: Adet", omd)
        self.assertIn("- seri Satış: 10, 20, 30", omd)
        self.assertIn("### Grafik: Hedef Çizgi", omd)
        self.assertIn("- tür: line", omd)
        self.assertIn("- seri Hedef: 12, 22, 28", omd)
        self.assertEqual(ro["meta"].get("charts"), 2)

    def test_xlsx_gorselleri_figures_dir_tasvir_kurallari_ve_env(self):
        png_buyuk = _png_uret(96, 64)
        png_kucuk = _png_uret(32, 32)
        p = self.tmp / "gorsel.xlsx"
        make_xlsx(p, [{"name": "Görselli", "rows": [["A", "B"], [1, 2]], "images": [
            {"veri": png_buyuk, "ext": "png", "descr": "Kanat profili"},
            {"veri": png_kucuk, "ext": "png", "descr": "Küçük simge"},
        ]}])
        fig = self.tmp / "figs"
        with self._tasvir_mock("Kanat kesitini gösteren kırmızı dikdörtgen.") as m:
            r = self.ofis.donustur_eser(p, "gorsel", figures_dir=fig)
        self.assertEqual(m.call_count, 1)  # kucuk gorsel (<64 px) tasvir edilmez
        md = r["md"]
        self.assertIn("**Görsel sayfa1_gorsel1:** Kanat profili (96x64) — Kanat kesitini gösteren kırmızı dikdörtgen.", md)
        self.assertIn("**Görsel sayfa1_gorsel2:** Küçük simge (32x32) — [görsel: sayfa1_gorsel2 (32x32)]", md)
        self.assertEqual((fig / "sayfa1_gorsel1.png").read_bytes(), png_buyuk)
        self.assertEqual((fig / "sayfa1_gorsel2.png").read_bytes(), png_kucuk)
        self.assertEqual(m.call_args[0][0], fig / "sayfa1_gorsel1.png")
        self.assertEqual(r["meta"]["gorseller"], 2)
        self.assertEqual(r["meta"]["sheets"][0].get("images"), 2)
        # figures_dir yoksa: dosya yazilmaz, tasvir cagrilmaz, boyutlu yer tutucu
        with self._tasvir_mock() as m2:
            r2 = self.ofis.donustur_eser(p, "gorsel")
        self.assertEqual(m2.call_count, 0)
        self.assertIn("**Görsel sayfa1_gorsel1:** Kanat profili (96x64) — [görsel: sayfa1_gorsel1 (96x64)]", r2["md"])
        self.assertEqual(r2["meta"]["gorseller"], 2)
        # env TASVIR=0: tasvir yok, dosya yine yazilir
        fig2 = self.tmp / "figs2"
        with mock.patch.dict(os.environ, {"KOVAN_GOMULU_GORSEL_TASVIR": "0"}), self._tasvir_mock() as m3:
            r3 = self.ofis.donustur_eser(p, "gorsel", figures_dir=fig2)
        self.assertEqual(m3.call_count, 0)
        self.assertIn("[görsel: sayfa1_gorsel1 (96x64)]", r3["md"])
        self.assertTrue((fig2 / "sayfa1_gorsel1.png").is_file())
        # env MAX=1: iki buyuk gorselden yalniz 1 tasvir
        p2 = self.tmp / "gorsel2.xlsx"
        make_xlsx(p2, [{"name": "G", "rows": [["A"], [1]], "images": [
            {"veri": png_buyuk, "ext": "png"}, {"veri": _png_uret(80, 80), "ext": "png"}]}])
        fig3 = self.tmp / "figs3"
        with mock.patch.dict(os.environ, {"KOVAN_GOMULU_GORSEL_MAX": "1"}), self._tasvir_mock("Tasvir.") as m4:
            r4 = self.ofis.donustur_eser(p2, "g", figures_dir=fig3)
        self.assertEqual(m4.call_count, 1)
        self.assertIn("Tasvir.", r4["md"])
        self.assertIn("[görsel: sayfa1_gorsel2 (80x80)]", r4["md"])
        # API hatasi -> istisna yok, yer tutucu
        fig4 = self.tmp / "figs4"
        with mock.patch("gorsel_donustur.aciklama_uret", return_value={"metin": "", "hata": "API kapalı", "meta": {}}):
            r5 = self.ofis.donustur_eser(p, "gorsel", figures_dir=fig4)
        self.assertIn("[görsel: sayfa1_gorsel1 (96x64)]", r5["md"])
        # eser_yaz: <space>/sources/figures/<slug>/ altina yazar
        sp = make_space(self.tmp / "sp_fig")
        (sp / "sources" / "raw").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, sp / "sources" / "raw" / "gorsel.xlsx")
        with self._tasvir_mock("Uzay tasviri."):
            res = self.ofis.eser_yaz(sp, sp / "sources" / "raw" / "gorsel.xlsx", "gorsel")
        self.assertEqual(res["kind"], "xlsx")
        self.assertTrue((sp / "sources" / "figures" / "gorsel" / "sayfa1_gorsel1.png").is_file())
        self.assertIn("Uzay tasviri.", (sp / "cleaned" / "gorsel" / "gorsel.md").read_text(encoding="utf-8"))
        self.assertEqual(res["meta"]["gorseller"], 2)

    def test_xlsx_kirpma_raporu_satir_ve_sutun(self):
        p = self.tmp / "buyuk.xlsx"
        rows = [["Değer", "Sayı"]] + [[f"r{i}", i] for i in range(1, 50010)]
        make_xlsx(p, [{"name": "Buyuk", "rows": rows}])
        r = self.ofis.donustur_eser(p, "buyuk")
        md, s = r["md"], r["meta"]["sheets"][0]
        self.assertIn("_(KIRPILDI: 50.010 satırdan 50.000'i işlendi; 10 satır kırpıldı.)_", md)
        self.assertEqual((s["rows"], s["rows_total"], s["kayip_satir"], s["rows_truncated"]),
                         (50000, 50010, 10, 10))
        self.assertEqual(s["truncated"], {"rows": 10, "cols": 0})
        self.assertIn("| 50000 |", md)
        self.assertNotIn("| 50001 |", md)
        self.assertEqual(s["range"], "A1:B50000")
        self.assertEqual(r["tables"][0]["n_rows"], 49999)
        for b in bloklar(md):
            self.assertLessEqual(len(b), 2400)
        # 210 sutun -> 200 sutun islenir, 10 sutun kirpilir (gercek varsayilan MAKS_KOLON=200)
        q = self.tmp / "genis.xlsx"
        rows2 = [[f"K{i}" for i in range(1, 211)], list(range(1, 211))]
        make_xlsx(q, [{"name": "Genis", "rows": rows2}])
        r2 = self.ofis.donustur_eser(q, "genis")
        md2, s2 = r2["md"], r2["meta"]["sheets"][0]
        self.assertIn("_(KIRPILDI: 210 sütundan 200'ü işlendi; 10 sütun kırpıldı.)_", md2)
        self.assertEqual((s2["cols"], s2["cols_total"], s2["kayip_sutun"], s2["cols_truncated"]),
                         (200, 210, 10, 10))
        self.assertEqual(s2["truncated"], {"rows": 0, "cols": 10})
        self.assertEqual(s2["range"], "A1:GR2")
        self.assertIn("| K200 |", md2)
        self.assertNotIn("K201", md2)
        self.assertEqual(r2["tables"][0]["n_cols"], 200)
        self.assertEqual(r2["tables"][0]["headers"][199], "K200")

    def test_genis_sayfa_blogu_satir_sinirindan_bolunur(self):
        q = self.tmp / "genis3.xlsx"
        n_col, n_row = 30, 40
        rows = []
        for r_ in range(1, n_row + 1):
            if r_ == 1:
                rows.append([f"K{i}" for i in range(1, n_col + 1)])
            else:
                rows.append([f"{_cl(i)}{r_}-" + "x" * 20 for i in range(1, n_col + 1)])
        make_xlsx(q, [{"name": "Wide", "rows": rows}])
        md = self.ofis.donustur_eser(q, "genis3")["md"]
        bs = bloklar(md)
        self.assertGreater(len(bs), 5)
        gorulen = []
        for b in bs:
            self.assertLessEqual(len(b), 2400)
            self.assertTrue(b.startswith("## Sayfa 1: Wide"))
            for ln in b.splitlines():
                self.assertTrue(ln.startswith(("## ", "_(", "| ")), ln[:80])
            pipe = [ln for ln in b.splitlines() if ln.startswith("| ")]
            self.assertEqual(pipe[0], "| satır | " + " | ".join(_cl(i) for i in range(1, n_col + 1)) + " |")
            self.assertEqual(pipe[1], "| --- | " + " | ".join("---" for _ in range(n_col)) + " |")
            for ln in pipe[2:]:
                self.assertTrue(ln.endswith(" |"), ln[-40:])
                cells = self._pipe_hucreler(ln)
                self.assertEqual(len(cells), n_col + 1, ln[:60])  # hucre ortasindan bolunme yok
                rr = int(cells[0])
                gorulen.append(rr)
                for i in range(1, n_col + 1):
                    beklenen = f"K{i}" if rr == 1 else f"{_cl(i)}{rr}-" + "x" * 20
                    self.assertEqual(cells[i], beklenen)
        self.assertEqual(gorulen, list(range(1, n_row + 1)))

    def test_birlesik_baslik_satiri_tables_headers(self):
        p = self.tmp / "merged.xlsx"
        make_xlsx(p, [{"name": "Rapor", "merges": ["A1:C1"], "rows": [
            ["Satış Raporu", None, None], ["Ay", "Adet", "Tutar"], ["Oca", 10, 100], ["Şub", 20, 200]]}])
        r = self.ofis.donustur_eser(p, "rapor")
        t = r["tables"][0]
        self.assertEqual(t["headers"], ["Satış Raporu", "Satış Raporu", "Satış Raporu"])
        self.assertEqual((t["n_cols"], t["n_rows"], t["range"]), (3, 3, "A1:C4"))
        self.assertEqual(r["meta"]["sheets"][0]["range"], "A1:C4")
        self.assertIn("Birleşik hücre: A1:C1 = Satış Raporu", r["md"])
        self.assertEqual(self._bloklu_donustur(p, "rapor")["tables"][0]["headers"], t["headers"])
        q = self.tmp / "merged2.xlsx"
        make_xlsx(q, [{"name": "R2", "merges": ["A1:B1", "C1:D1"], "rows": [
            ["Bölge", None, "Satış", None], ["Doğu", "Batı", 10, 20]]}])
        r2 = self.ofis.donustur_eser(q, "r2")
        self.assertEqual(r2["tables"][0]["headers"], ["Bölge", "Bölge", "Satış", "Satış"])
        self.assertEqual(r2["tables"][0]["n_cols"], 4)

    def test_ods_formul_ve_birlesik_hucre_content_xml(self):
        p = self.tmp / "elle.ods"
        content = ('<?xml version="1.0" encoding="UTF-8"?>'
                   '<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
                   'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
                   'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" office:version="1.2">'
                   '<office:body><office:spreadsheet>'
                   '<table:table table:name="Özet">'
                   '<table:table-row><table:table-cell office:value-type="string" table:number-columns-spanned="2">'
                   '<text:p>Başlık</text:p></table:table-cell><table:covered-table-cell></table:covered-table-cell></table:table-row>'
                   '<table:table-row><table:table-cell office:value-type="float" office:value="3"><text:p>3</text:p></table:table-cell>'
                   '<table:table-cell office:value-type="float" office:value="4"><text:p>4</text:p></table:table-cell></table:table-row>'
                   '<table:table-row><table:table-cell table:formula="of:=SUM([.A2:.B2])" office:value-type="float" office:value="7"><text:p>7</text:p></table:table-cell>'
                   '<table:table-cell table:formula="of:=A2*B2"/></table:table-row>'
                   '</table:table>'
                   '<table:table table:name="İkinci"><table:table-row><table:table-cell office:value-type="string">'
                   '<text:p>Not</text:p></table:table-cell></table:table-row></table:table>'
                   '</office:spreadsheet></office:body></office:document-content>')
        with zipfile.ZipFile(p, "w") as z:
            zi = zipfile.ZipInfo("mimetype")
            zi.compress_type = zipfile.ZIP_STORED
            z.writestr(zi, "application/vnd.oasis.opendocument.spreadsheet")
            z.writestr("META-INF/manifest.xml", '<?xml version="1.0"?><manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0"/>')
            z.writestr("content.xml", content, compress_type=zipfile.ZIP_DEFLATED)
        self.assertEqual(self.ofis.intake_dogrula(p), (True, "ok"))
        r = self.ofis.donustur_eser(p, "elle")
        md, meta = r["md"], r["meta"]
        self.assertIn("=SUM(A2:B2) (önbellek: 7)", md)  # OpenFormula -> Excel benzeri sozdizimi
        self.assertIn("=A2*B2 (önbellek yok)", md)
        self.assertIn("Birleşik hücre: A1:B1 = Başlık", md)
        self.assertIn("| 3 | =SUM(A2:B2) (önbellek: 7) | =A2*B2 (önbellek yok) |", md)
        s0 = meta["sheets"][0]
        self.assertEqual((s0["formulas"], s0.get("merges")), (2, 1))
        self.assertEqual(s0["range"], "A1:B3")
        self.assertEqual(s0["formulas_raw"], {"A3": "of:=SUM([.A2:.B2])", "B3": "of:=A2*B2"})
        self.assertEqual(r["tables"][0]["formulas"], 2)

    def test_xls_notu_formul_metni_yok(self):
        yapi = {"sheets": [{"name": "S", "hidden": False, "merges": [], "comments": {}, "tables": []}],
                "defined_names": []}
        notu = "xls: formül metni yok (calamine yalnız değer/önbellek verir); stiller/biçim uygulanmaz"
        r = self.ofis._xlsx_render("x", yapi, [{"grid": {(1, 1): "5"}, "formulas": 0}], "calamine",
                                   motor_notu=notu)
        self.assertIn("_(not: xls: formül metni yok", r["md"])
        self.assertIn("formül metni yok", r["meta"]["not"])
        self.assertEqual(r["meta"]["gorseller"], 0)

    def test_pptx_grafik_gorsel_ve_basliksiz_slayt(self):
        p = self.tmp / "zengin.pptx"
        png_buyuk = _png_uret(96, 64, (30, 90, 200))
        slaytlar = [
            {"title": "Grafik Slaytı", "bullets": [], "chart": {
                "tur": "bar", "title": "Satış Grafiği", "kats": ["Oca", "Şub", "Mar"],
                "seriler": [("Satış", [10, 20, 30])], "kat_baslik": "Ay", "deger_baslik": "Adet"}},
            {"title": None, "bullets": [(0, "Birinci madde"), (1, "Alt madde")]},
            {"title": "Resim Slaytı", "image": {"veri": png_buyuk, "ext": "png",
                                                 "descr": "ALT-METIN-KANAT-PROFILI"}},
            {"title": "Kucuk Resim", "image": True},
        ]
        make_pptx(p, slaytlar)
        fig_b, fig_a = self.tmp / "fig_b", self.tmp / "fig_a"
        with self._tasvir_mock("Mavi bir kanat kesiti çizimi.") as m:
            rb = self.ofis.donustur_eser(p, "zengin", figures_dir=fig_b)
            ra = self._bloklu_donustur(p, "zengin", figures_dir=fig_a)
        self.assertEqual(m.call_count, 2)  # iki modda birer kez; 1x1 gorsel (<64 px) tasvir edilmez
        self.assertEqual(rb["md"], ra["md"])
        self.assertEqual(rb["meta"]["slides"], ra["meta"]["slides"])
        md = rb["md"]
        bs = bloklar(md)
        # 1) grafik slayti: '(boş slayt)' DEGIL; baslik/tur/eksen/kategori/seri
        b1 = bs[0]
        self.assertNotIn("_(boş slayt)_", b1)
        self.assertIn("## Slayt 1: Grafik Slaytı", b1)
        self.assertIn("### Grafik: Satış Grafiği", b1)
        self.assertIn("- tür: bar", b1)
        self.assertIn("- kategori ekseni: Ay", b1)
        self.assertIn("- kategoriler: Oca, Şub, Mar", b1)
        self.assertIn("- değer ekseni: Adet", b1)
        self.assertIn("- seri Satış: 10, 20, 30", b1)
        self.assertEqual(rb["meta"]["slides"][0].get("charts"), 1)
        # 2) basliksiz slayt: ilk madde basliga terfi etmez; tum paragraflar madde kalir
        b2 = bs[1]
        self.assertTrue(b2.startswith("## Slayt 2\n"), b2[:80])
        self.assertNotIn("## Slayt 2: Birinci madde", md)
        self.assertIn("- Birinci madde", b2)
        self.assertIn("  - Alt madde", b2)
        self.assertEqual(rb["meta"]["slides"][1]["title"], "")
        self.assertEqual(rb["meta"]["slides"][1]["bullets"], 2)
        # 3) gorsel: alt metin (descr) + boyut + tasvir; dosya figures_dir'de
        b3 = bs[2]
        self.assertIn("## Slayt 3: Resim Slaytı", b3)
        self.assertIn("**Görsel slayt3_gorsel1:** ALT-METIN-KANAT-PROFILI (96x64) — Mavi bir kanat kesiti çizimi.", b3)
        self.assertIn("_(1 görsel)_", b3)
        self.assertEqual((fig_b / "slayt3_gorsel1.png").read_bytes(), png_buyuk)
        self.assertEqual(rb["meta"]["slides"][2].get("gorseller"), 1)
        # 4) kucuk gorsel: yer tutucu, tasvir yok
        b4 = bs[3]
        self.assertIn("**Görsel slayt4_gorsel1:** Kanat profili (1x1) — [görsel: slayt4_gorsel1 (1x1)]", b4)
        self.assertEqual(rb["meta"]["gorseller"], 2)
        if _b_kutuphaneleri_var():
            self.assertEqual(rb["meta"].get("engine"), "python-pptx")
        self.assertEqual(ra["meta"].get("engine"), "stdlib")
        # gercek python-pptx dosyasi (grafik + resim) — kutuphane varsa
        try:
            from pptx import Presentation
            from pptx.chart.data import CategoryChartData
            from pptx.enum.chart import XL_CHART_TYPE
            from pptx.util import Inches
        except ImportError:
            return
        prs = Presentation()
        sl = prs.slides.add_slide(prs.slide_layouts[5])
        sl.shapes.title.text = "Grafik Slaytı"
        cd = CategoryChartData()
        cd.categories = ["Oca", "Şub", "Mar"]
        cd.add_series("Satış", (10, 20, 30))
        sl.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(2), Inches(5), Inches(3), cd)
        sl2 = prs.slides.add_slide(prs.slide_layouts[5])
        sl2.shapes.title.text = "Resim Slaytı"
        png_yol = self.tmp / "pp.png"
        png_yol.write_bytes(png_buyuk)
        sl2.shapes.add_picture(str(png_yol), Inches(1), Inches(2))
        q = self.tmp / "pptxlib.pptx"
        prs.save(q)
        fig_c = self.tmp / "fig_c"
        with self._tasvir_mock("Resimde mavi bir kanat var."):
            rq = self.ofis.donustur_eser(q, "pp", figures_dir=fig_c)
        qmd = rq["md"]
        self.assertIn("### Grafik: (başlıksız)", qmd)
        self.assertIn("- tür: bar", qmd)
        self.assertIn("- kategoriler: Oca, Şub, Mar", qmd)
        self.assertIn("- seri Satış: 10, 20, 30", qmd)
        self.assertIn("**Görsel slayt2_gorsel1:** pp.png (96x64) — Resimde mavi bir kanat var.", qmd)
        self.assertTrue((fig_c / "slayt2_gorsel1.png").is_file())

    def test_ipynb_gorsel_ciktilari_tasvir_ve_yer_tutucu(self):
        png_buyuk = _png_uret(96, 64, (0, 120, 0))
        png_kucuk = _png_uret(1, 1)
        nb = {
            "nbformat": 4, "nbformat_minor": 5,
            "metadata": {"kernelspec": {"language": "python", "name": "python3"}},
            "cells": [
                {"cell_type": "markdown", "metadata": {}, "source": "# Analiz\n\nGrafik asagida."},
                {"cell_type": "code", "metadata": {}, "execution_count": 1,
                 "source": ["import matplotlib.pyplot as plt\n", "plt.plot([1, 2, 3])"],
                 "outputs": [
                     {"output_type": "stream", "name": "stdout", "text": ["sonuc=4\n"]},
                     {"output_type": "display_data", "metadata": {},
                      "data": {"image/png": base64.b64encode(png_buyuk).decode("ascii")}},
                     {"output_type": "display_data", "metadata": {},
                      "data": {"image/png": base64.b64encode(png_kucuk).decode("ascii")}},
                 ]},
            ],
        }
        p = self.tmp / "gorselli.ipynb"
        p.write_text(json.dumps(nb), encoding="utf-8")
        fig = self.tmp / "figs_ipynb"
        with self._tasvir_mock("Artan mavi bir çizgi grafiği.") as m:
            r = self.ofis.donustur_eser(p, "gorselli", figures_dir=fig)
        self.assertEqual(m.call_count, 1)
        md = r["md"]
        self.assertEqual([n for n, _ in page_markers(md)], [1, 2])
        self.assertIn("```python\nimport matplotlib.pyplot as plt\nplt.plot([1, 2, 3])\n```", md)
        self.assertIn("**Çıktı:**", md)
        self.assertIn("sonuc=4", md)
        self.assertIn("**Görsel: hücre 2 çıktısı** — Artan mavi bir çizgi grafiği.", md)
        self.assertIn("**Görsel: hücre 2 çıktısı** — [görsel: 1x1]", md)
        self.assertNotIn("[görsel çıktı]", md)
        self.assertEqual((fig / "hucre2_gorsel1.png").read_bytes(), png_buyuk)
        self.assertEqual((fig / "hucre2_gorsel2.png").read_bytes(), png_kucuk)
        self.assertEqual(r["meta"]["gorseller"], 2)
        self.assertEqual(r["meta"]["cells"], 2)
        # figures_dir yoksa: dosya yazilmaz, tasvir yok, boyutlu yer tutucu
        with self._tasvir_mock() as m2:
            r2 = self.ofis.donustur_eser(p, "gorselli")
        self.assertEqual(m2.call_count, 0)
        self.assertIn("**Görsel: hücre 2 çıktısı** — [görsel: 96x64]", r2["md"])
        self.assertEqual(self._bloklu_donustur(p, "gorselli")["md"], r2["md"])

    def test_html_ve_epub_gorselleri_tasvir(self):
        png1 = _png_uret(96, 64, (200, 30, 30))
        png2 = _png_uret(80, 80, (30, 30, 200))
        # --- HTML: data URI + yerel dosya + uzak URL (indirilmez)
        hd = self.tmp / "html_klasor"
        hd.mkdir()
        (hd / "yerel.png").write_bytes(png2)
        b64 = base64.b64encode(png1).decode("ascii")
        html = ('<html><head><title>Görselli Sayfa</title></head><body>'
                '<h1>Görseller</h1><p>Metin.</p>'
                f'<img src="data:image/png;base64,{b64}" alt="Gömülü grafik">'
                '<img src="yerel.png" alt="Yerel resim">'
                '<img src="https://example.com/uzak.png" alt="Uzak resim">'
                '</body></html>')
        hp = hd / "sayfa.html"
        hp.write_text(html, encoding="utf-8")
        fig_h = self.tmp / "fig_html"
        with self._tasvir_mock("Kırmızı bir kutunun tasviri.") as m:
            rh = self.ofis.donustur_eser(hp, "sayfa", figures_dir=fig_h)
        self.assertEqual(m.call_count, 2)
        hmd = rh["md"]
        self.assertIn("**Görsel html_gorsel1:** Gömülü grafik (96x64) — Kırmızı bir kutunun tasviri.", hmd)
        self.assertIn("**Görsel html_gorsel2:** Yerel resim (80x80) — Kırmızı bir kutunun tasviri.", hmd)
        self.assertIn("![Uzak resim](https://example.com/uzak.png)", hmd)  # uzak URL indirilmez
        self.assertNotIn("data:image/png;base64", hmd)  # gomulu base64 md'ye girmez
        self.assertEqual((fig_h / "html_gorsel1.png").read_bytes(), png1)
        self.assertEqual((fig_h / "html_gorsel2.png").read_bytes(), png2)
        self.assertEqual(rh["meta"]["gorseller"], 2)
        # --- EPUB: manifest image/* (biri bolumde referansli, biri referanssiz) -> 2 tasvir
        ep = self.tmp / "resimli.epub"
        _resimli_epub_uret(ep, png1, png2)
        fig_e = self.tmp / "fig_epub"
        with self._tasvir_mock("Kitap içi grafik tasviri.") as m2:
            re_ = self.ofis.donustur_eser(ep, "resimli", figures_dir=fig_e)
        self.assertEqual(m2.call_count, 2)
        emd = re_["md"]
        self.assertIn("**Görsel epub_gorsel1:** Kanat kesiti (96x64) — Kitap içi grafik tasviri.", emd)
        self.assertIn("## Görseller", emd)
        self.assertIn("**Görsel epub_gorsel2:** (80x80) — Kitap içi grafik tasviri.", emd)
        self.assertEqual((fig_e / "epub_gorsel1.png").read_bytes(), png1)
        self.assertEqual((fig_e / "epub_gorsel2.png").read_bytes(), png2)
        self.assertEqual(re_["meta"]["chapters"], 2)
        self.assertEqual(re_["meta"]["gorseller"], 2)

    def test_xlsx_veri_dogrulama_kosullu_bicim_ve_genislikler(self):
        try:
            import openpyxl
            from openpyxl.styles import PatternFill
            from openpyxl.worksheet.datavalidation import DataValidation
            from openpyxl.formatting.rule import CellIsRule, ColorScaleRule, DataBarRule, FormulaRule
        except ImportError:
            self.skipTest("openpyxl yok (B yolu fixture uretimi)")
        p = self.tmp / "ozellik.xlsx"
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Özellik"
        ws["A1"] = "Değer"
        for r_, v in enumerate([5, 10, 15, 20, 25, 30, 35, 40, 45, 50], 2):
            ws.cell(row=r_, column=1, value=v)
        ws["A11"] = 60
        dv1 = DataValidation(type="list", formula1='"Evet,Hayır"', allow_blank=True, showDropDown=False)
        ws.add_data_validation(dv1)
        dv1.add("B2:B10")
        dv2 = DataValidation(type="list", formula1="Formuller!$A$2:$A$5")
        ws.add_data_validation(dv2)
        dv2.add("C2:C10")
        dv3 = DataValidation(type="whole", operator="between", formula1="1", formula2="100")
        ws.add_data_validation(dv3)
        dv3.add("D2:D10")
        dv4 = DataValidation(type="decimal", operator="greaterThan", formula1="0")
        ws.add_data_validation(dv4)
        dv4.add("E2:E10")
        ws.conditional_formatting.add("A1:A10", CellIsRule(operator="greaterThan", formula=["5"], fill=PatternFill(
            start_color="FFEE1111", end_color="FFEE1111", fill_type="solid")))
        ws.conditional_formatting.add("B1:B10", ColorScaleRule(start_type="min", start_color="FFF8696B",
                                                               end_type="max", end_color="FF63BE7B"))
        ws.conditional_formatting.add("C1:C10", DataBarRule(start_type="min", end_type="max", color="FF638EC6"))
        ws.conditional_formatting.add("D1:D10", FormulaRule(formula=["$A11>0"]))
        ws.column_dimensions["A"].width = 20
        ws.column_dimensions["B"].width = 12.5
        ws.row_dimensions[2].height = 30
        ws.row_dimensions[5].height = 18.5
        wb.save(p)
        rb = self.ofis.donustur_eser(p, "ozellik")
        ra = self._bloklu_donustur(p, "ozellik")
        self.assertEqual(rb["md"], ra["md"])
        self.assertEqual(rb["meta"]["sheets"], ra["meta"]["sheets"])
        md = rb["md"]
        self.assertIn("### Veri doğrulama", md)
        self.assertIn("- B2:B10: liste (Evet, Hayır)", md)
        self.assertIn("- C2:C10: liste (Formuller!$A$2:$A$5)", md)
        self.assertIn("- D2:D10: tam sayı (1–100)", md)
        self.assertIn("- E2:E10: ondalık (>0)", md)
        self.assertIn("### Koşullu biçimlendirme", md)
        self.assertIn("- A1:A10: cellIs greaterThan 5", md)
        self.assertIn("- B1:B10: colorScale", md)
        self.assertIn("- C1:C10: dataBar", md)
        self.assertIn("- D1:D10: expression $A11>0", md)
        s = rb["meta"]["sheets"][0]
        self.assertEqual(len(s["validations"]), 4)
        self.assertEqual(s["validations"][0], {"sqref": "B2:B10", "type": "list", "formula1": '"Evet,Hayır"'})
        self.assertEqual(s["validations"][2], {"sqref": "D2:D10", "type": "whole", "operator": "between",
                                               "formula1": "1", "formula2": "100"})
        self.assertEqual(s["validations"][3]["operator"], "greaterThan")
        self.assertEqual(len(s["conditional_formats"]), 4)
        self.assertEqual(s["conditional_formats"][0], {"sqref": "A1:A10", "type": "cellIs",
                                                       "operator": "greaterThan", "formula": ["5"]})
        self.assertEqual([c["type"] for c in s["conditional_formats"]],
                         ["cellIs", "colorScale", "dataBar", "expression"])
        self.assertEqual(s["conditional_formats"][3]["formula"], ["$A11>0"])
        self.assertEqual(s["column_widths"], [{"min": 1, "max": 1, "width": 20.0, "custom": True},
                                              {"min": 2, "max": 2, "width": 12.5, "custom": True}])
        self.assertEqual(s["row_heights"], [{"row": 2, "height": 30.0}, {"row": 5, "height": 18.5}])

    def test_xlsx_sayi_bicimleri_yuzde_para_binlik_ondalik_a_ve_b(self):
        try:
            import openpyxl
        except ImportError:
            self.skipTest("openpyxl yok (B yolu fixture uretimi)")
        p = self.tmp / "sayi.xlsx"
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Sayılar"
        ws["A1"] = "Ham"
        ws["B1"] = "Biçimli"
        degerler = [(0.125, "0.0%"), (1234, "#,##0"), (1234.5, "$#,##0.00"), (3.14159, "0.00"),
                    (1234.5, "₺#,##0.00"), (1234.5, '#,##0.00 " TL"'), (-0.5, "0%"),
                    (1234567.891, "#,##0.00"), (2.5, "0.##"), (0.125, "0.00%")]
        for r_, (v, kod) in enumerate(degerler, 2):
            ws.cell(row=r_, column=1, value=v)
            ws.cell(row=r_, column=1).number_format = kod
            ws.cell(row=r_, column=2, value=v)
            ws.cell(row=r_, column=2).number_format = kod
        ws["A12"] = 12.5  # General -> ham deger (eski davranis korunur)
        wb.save(p)
        rb = self.ofis.donustur_eser(p, "sayi")
        ra = self._bloklu_donustur(p, "sayi")
        self.assertEqual(rb["md"], ra["md"])
        md = rb["md"]
        for satir in ["| 2 | 12,5% | 12,5% |", "| 3 | 1.234 | 1.234 |", "| 4 | $1.234,50 | $1.234,50 |",
                      "| 5 | 3,14 | 3,14 |", "| 6 | ₺1.234,50 | ₺1.234,50 |",
                      "| 7 | 1.234,50 TL | 1.234,50 TL |", "| 8 | -50% | -50% |",
                      "| 9 | 1.234.567,89 | 1.234.567,89 |", "| 10 | 2,5 | 2,5 |",
                      "| 11 | 12,50% | 12,50% |", "| 12 | 12.5 |  |"]:
            self.assertIn(satir, md)
        if rb["meta"].get("engine") == "openpyxl":
            self.assertEqual(ra["meta"].get("engine"), "stdlib")

    def test_xlsx_pivot_tablosu_sentetik_xml(self):
        p = self.tmp / "pivot.xlsx"
        make_xlsx(p, [{"name": "Veri", "rows": [["Bölge", "Ürün", "Satış", "Ay"], ["Ege", "Kalem", 10, "Oca"],
                                                 ["İç", "Defter", 20, "Şub"]]}])
        _pivot_enjekte(p)
        r = self.ofis.donustur_eser(p, "pivot")
        md = r["md"]
        self.assertIn("### Pivot tablolar", md)
        self.assertIn("- PivotTable1 (kaynak Veri!A1:D20): satır Bölge; sütun Ay; filtre Ürün; "
                      "değer SUM(Satış), COUNT(Satış)", md)
        pv = r["meta"]["sheets"][0]["pivots"]
        self.assertEqual(pv, [{"ad": "PivotTable1", "kaynak": "Veri!A1:D20", "satirlar": ["Bölge"],
                               "sutunlar": ["Ay"],
                               "degerler": [{"alan": "Satış", "islev": "sum", "etiket": "Toplam Satış"},
                                            {"alan": "Satış", "islev": "count", "etiket": "Adet"}],
                               "filtreler": ["Ürün"]}])
        self.assertEqual(self._bloklu_donustur(p, "pivot")["md"], md)
        # pivotTable rels yoksa workbook.xml pivotCaches (cacheId -> r:id -> rels) uzerinden bulunur
        q = self.tmp / "pivot2.xlsx"
        shutil.copyfile(p, q)
        _zip_yeniden_yaz(q, sil=("xl/pivotTables/_rels/pivotTable1.xml.rels",))
        r2 = self.ofis.donustur_eser(q, "pivot2")
        self.assertIn("- PivotTable1 (kaynak Veri!A1:D20): satır Bölge; sütun Ay; filtre Ürün; "
                      "değer SUM(Satış), COUNT(Satış)", r2["md"])
        # sayfa rels'i olmayan (baglanmamis) pivot -> '## Pivot tablolar' blogu
        z = self.tmp / "pivot3.xlsx"
        make_xlsx(z, [{"name": "Veri", "rows": [["Bölge", "Satış"], ["Ege", 10]]}])
        _pivot_enjekte(z)
        _zip_yeniden_yaz(z, sil=("xl/worksheets/_rels/sheet1.xml.rels",))
        r3 = self.ofis.donustur_eser(z, "pivot3")
        self.assertIn("## Pivot tablolar", r3["md"])
        self.assertIn("- PivotTable1 (kaynak Veri!A1:D20)", r3["md"])
        self.assertTrue(r3["meta"].get("free_pivot_pages"))

    def test_xlsx_chartex_waterfall_linked_ve_fallback(self):
        p = self.tmp / "chartex.xlsx"
        make_xlsx(p, [{"name": "Satış", "rows": [["Ay", "Gelir"], ["Oca", 10], ["Şub", 20], ["Mar", 30]],
                       "charts": [{"tur": "bar", "title": "Normal Bar", "kats": ["Oca", "Şub", "Mar"],
                                   "seriler": [("Gelir", [10, 20, 30])]}]}])
        anchor = _xdr_chartex_anchor(2, "rId9")

        def _drawing_ekle(b):
            return b.decode("utf-8").replace("</xdr:wsDr>", anchor + "</xdr:wsDr>").encode("utf-8")

        def _drels_ekle(b):
            ek = ('<Relationship Id="rId9" Type="http://schemas.microsoft.com/office/2014/relationships/chartEx" '
                  'Target="../charts/chartEx1.xml"/>')
            return b.decode("utf-8").replace("</Relationships>", ek + "</Relationships>").encode("utf-8")

        _zip_yeniden_yaz(p, ekler={
            "xl/charts/chartEx1.xml": _chartex_xml(),
            "xl/charts/chartEx2.xml": ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                                       '<cx:chartSpace xmlns:cx="http://schemas.microsoft.com/office/drawing/2014/chartex"/>'),
        }, degistir={"xl/drawings/drawing1.xml": _drawing_ekle,
                     "xl/drawings/_rels/drawing1.xml.rels": _drels_ekle})
        r = self.ofis.donustur_eser(p, "chartex")
        md = r["md"]
        self.assertIn("### Grafik: Normal Bar", md)
        self.assertIn("### Grafik: Gelir Akışı", md)
        self.assertIn("- tür: waterfall", md)
        self.assertIn("- kategoriler: Oca, Şub, Mar", md)
        self.assertIn("- seri Gelir: 10, 20, 30", md)
        self.assertEqual(r["meta"]["sheets"][0].get("charts"), 2)  # bar + chartEx (drawing'e bagli)
        self.assertIn("## Grafikler", md)
        self.assertIn("### Grafik: xl/charts/chartEx2.xml", md)
        self.assertIn("- chartEx grafiği: xl/charts/chartEx2.xml", md)
        self.assertEqual(r["meta"].get("charts"), 3)
        self.assertEqual(self._bloklu_donustur(p, "chartex")["md"], md)

    def test_pptx_smartart_diyagram_metni(self):
        p = self.tmp / "smartart.pptx"
        make_pptx(p, [{"title": None, "bullets": []}])
        _diyagram_enjekte(p, 1, ("Kök Süreç", "Dal A", "Dal B", "Alt Dal B1"))
        r = self.ofis.donustur_eser(p, "smartart")
        md = r["md"]
        b1 = bloklar(md)[0]
        self.assertTrue(b1.startswith("## Slayt 1\n"), b1[:60])
        self.assertNotIn("_(boş slayt)_", b1)
        self.assertIn("### Diyagram (SmartArt)", b1)
        for m in ("- Kök Süreç", "- Dal A", "- Dal B", "- Alt Dal B1"):
            self.assertIn(m, b1)
        self.assertEqual(r["meta"]["slides"][0].get("diagrams"), 4)
        ra = self._bloklu_donustur(p, "smartart")
        self.assertEqual(ra["md"], md)
        q = self.tmp / "smartart2.pptx"
        make_pptx(q, [{"title": "Akış", "bullets": ["Giriş"]}])
        _diyagram_enjekte(q, 1, ("Planla", "Uygula", "Kontrol Et"))
        rq = self.ofis.donustur_eser(q, "akis")
        self.assertIn("## Slayt 1: Akış", rq["md"])
        self.assertIn("### Diyagram (SmartArt)", rq["md"])
        self.assertIn("- Planla", rq["md"])
        self.assertIn("- Kontrol Et", rq["md"])

    def test_ods_formul_excel_sozdizimi_cevirici(self):
        cevir = self.ofis._ods_formul_cevir
        self.assertEqual(cevir("of:=SUM([.A2:.B2])"), "SUM(A2:B2)")
        self.assertEqual(cevir("of:=[.A1]+[.B1]"), "A1+B1")
        self.assertEqual(cevir('of:=IF([.A1]>5;"büyük";"küçük")'), 'IF(A1>5,"büyük","küçük")')
        self.assertEqual(cevir("of:=SUM([$Sayfa2.A1:.A3])"), "SUM(Sayfa2!A1:A3)")
        self.assertEqual(cevir("oooc:=AVERAGE([.$A$1:.$A$10])"), "AVERAGE($A$1:$A$10)")
        self.assertEqual(cevir('of:=COUNTIF([.A1:.A10];">3")'), 'COUNTIF(A1:A10,">3")')
        self.assertEqual(cevir('of:="a;b"&[.A1]'), '"a;b"&A1')
        self.assertEqual(cevir("=A1+B1"), "A1+B1")
        self.assertEqual(cevir("of:=SUM([.A1:.A2])+SUM([.B1:.B2])"), "SUM(A1:A2)+SUM(B1:B2)")


# --------------------------------------------------------------------------- #
# 9. tur (C4): eski Office .xls/.ppt — ms-office-com entegrasyonu (mock'lu, COM'siz)
# --------------------------------------------------------------------------- #
class EskiOfficeComGeriDonusTestleri(unittest.TestCase):
    """ms_office_com cagrilmaz: COM kapali / hatali / basarili yollar mock'la dogrulanir.

    Gercek COM donusumleri (docx->doc, xlsx->xls, pptx->ppt ve geri) test_ms_office_com.py
    ::GercekComTestleri'ndedir; burada ofis_donustur yonlendirmesi ve meta alanlari test edilir.
    """

    def setUp(self):
        self.ofis = load_mod("ofis_donustur_c4", OFIS)
        self.metin = load_mod("metin_donustur_c4", METIN)
        self.tmp = make_temp_dir()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    @staticmethod
    def _sahte_mso(komut_acik=True, cevir_gecici=None):
        mso = mock.Mock()
        mso.komut_acik.return_value = komut_acik
        if cevir_gecici is not None:
            mso.cevir_gecici.side_effect = cevir_gecici
        return mso

    @staticmethod
    def _sahte_calamine(cagrilar):
        def _fn(src, slug, ext=None):
            cagrilar.append((Path(src), slug, ext))
            return {"md": f"# {slug}\n\n<!-- s.1 -->\n_(not: xls: formül metni yok (calamine))_\n"
                          "| satır | A |\n| --- | --- |\n| 1 | 5 |",
                    "meta": {"kind": "xlsx", "redacted": 0, "engine": "calamine", "sheets": [],
                             "gorseller": 0, "ext": ".xls",
                             "not": "xls: formül metni yok (calamine yalnız değer/önbellek verir); "
                                    "stiller/biçim uygulanmaz"},
                    "tables": [], "slides": []}
        return _fn

    def test_xls_liste_kind_algila(self):
        self.assertIn(".xls", self.ofis.DESTEKLENEN)
        self.assertEqual(self.ofis.kind_algila(Path("a.xls")), "xlsx")
        self.assertEqual(self.ofis.kind_algila(Path("a.ppt")), "pptx")
        self.assertIn(".ppt", self.ofis.DESTEKLENEN)
        self.assertEqual(self.ofis.intake_dogrula(self.tmp / "yok.ppt")[0], False)

    def test_xls_com_kapali_calamine_dali(self):
        cagri = []
        with mock.patch.object(self.ofis, "_ms_office", return_value=self._sahte_mso(komut_acik=False)), \
                mock.patch.object(self.ofis, "calamine_donustur", side_effect=self._sahte_calamine(cagri)):
            sonuc = self.ofis.xls_donustur(self.tmp / "a.xls", "a")
        self.assertEqual(cagri, [(self.tmp / "a.xls", "a", ".xls")])
        meta = sonuc["meta"]
        self.assertEqual((meta["engine"], meta["ext"], meta["ceviri"], meta["kaynak_bicim"]),
                         ("calamine", ".xls", "yok", ".xls"))
        self.assertIn("formül metni yok", meta["not"])
        self.assertNotIn("ceviri_hata", meta)

    def test_xls_com_hatasi_calamine_ve_ceviri_hata(self):
        mso_mod = self.ofis._ms_office()
        if mso_mod is None:
            self.skipTest("ms_office_com modülü yok")
        cagri = []
        sahte = self._sahte_mso(komut_acik=True, cevir_gecici=mso_mod.MsOfficeHata("COM patladi (test)"))
        with mock.patch.object(self.ofis, "_ms_office", return_value=sahte), \
                mock.patch.object(self.ofis, "calamine_donustur", side_effect=self._sahte_calamine(cagri)):
            sonuc = self.ofis.xls_donustur(self.tmp / "a.xls", "a")
        sahte.cevir_gecici.assert_called_once()
        self.assertEqual(cagri, [(self.tmp / "a.xls", "a", ".xls")])
        meta = sonuc["meta"]
        self.assertEqual((meta["ceviri"], meta["kaynak_bicim"]), ("yok", ".xls"))
        self.assertIn("MsOfficeHata: COM patladi (test)", meta["ceviri_hata"])
        self.assertIn("formül metni yok", meta["not"])
        self.assertIn("formül metni yok", sonuc["md"])

    def test_xls_com_basarili_xlsx_hatti_slug_formul_ve_temizlik(self):
        # gercek gecici xlsx (make_xlsx) + gercek _xlsx_donustur: formul + onbellek, meta alanlari
        td = tempfile.mkdtemp(prefix="kovan_com_", dir=str(self.tmp))
        cevrilen = Path(td) / "eski_tablo.xlsx"
        make_xlsx(cevrilen, [{"name": "Ozet", "rows": [[10, 20], [None, {"f": "A1+B1", "v": 30}]]}])
        sahte = self._sahte_mso(
            komut_acik=True,
            cevir_gecici=lambda src, uz, tur=None, timeout=None: (cevrilen, td))
        src = self.tmp / "eski_tablo.xls"
        src.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 32)
        with mock.patch.object(self.ofis, "_ms_office", return_value=sahte), \
                mock.patch.object(self.ofis, "calamine_donustur",
                                  side_effect=AssertionError("calamine cagrilmamali")):
            sonuc = self.ofis.donustur_eser(src, "eski-tablo")
        self.assertFalse(Path(td).exists())  # gecici dizin her durumda silindi
        args, kwargs = sahte.cevir_gecici.call_args
        self.assertEqual((Path(args[0]), args[1], args[2]), (src, ".xlsx", "excel"))
        meta, md = sonuc["meta"], sonuc["md"]
        self.assertEqual((meta["kind"], meta["ext"], meta["kaynak_bicim"], meta["ceviri"]),
                         ("xlsx", ".xls", ".xls", "ms-office-com"))
        self.assertNotIn("not", meta)
        self.assertEqual(meta["sheets"][0]["formulas"], 1)
        self.assertIn("=A1+B1 (önbellek: 30)", md)
        self.assertIn("1 formül", md)
        self.assertNotIn("formül metni yok", md)
        self.assertTrue(md.startswith("# eski-tablo\n"))
        self.assertEqual(sonuc["tables"][0]["table_id"], "eski-tablo:xlsx:1")
        self.assertEqual(sonuc["tables"][0]["formulas"], 1)
        self.assertNotIn("book", sonuc["tables"][0])  # book'u eser_yaz/indeks ekler
        self.assertGreaterEqual(sonuc["tables"][0]["md_offset"], 0)

    def test_xls_com_basarili_ama_xlsx_hatasi_calamine_duser(self):
        td = tempfile.mkdtemp(prefix="kovan_com_", dir=str(self.tmp))
        cevrilen = Path(td) / "bozuk.xlsx"
        cevrilen.write_bytes(b"PK\x03\x04 bozuk")  # gecersiz zip -> _xlsx_donustur hata verir
        sahte = self._sahte_mso(
            komut_acik=True,
            cevir_gecici=lambda src, uz, tur=None, timeout=None: (cevrilen, td))
        cagri = []
        with mock.patch.object(self.ofis, "_ms_office", return_value=sahte), \
                mock.patch.object(self.ofis, "calamine_donustur", side_effect=self._sahte_calamine(cagri)):
            sonuc = self.ofis.xls_donustur(self.tmp / "a.xls", "a")
        self.assertFalse(Path(td).exists())
        self.assertEqual(len(cagri), 1)
        meta = sonuc["meta"]
        self.assertEqual((meta["engine"], meta["ceviri"]), ("calamine", "yok"))
        self.assertIn("ceviri_hata", meta)
        self.assertIn("formül metni yok", meta["not"])

    def test_ppt_intake_ole_imzasi_ve_com_yok_hata(self):
        ole = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64
        iyi = self.tmp / "eski.ppt"
        iyi.write_bytes(ole)
        self.assertEqual(self.ofis.intake_dogrula(iyi), (True, "ok"))
        yarim = self.tmp / "yarim.ppt"
        yarim.write_bytes(b"\xd0\xcf\x11\xe0\x00\x00\x00\x00" + b"\x00" * 64)
        k, neden = self.ofis.intake_dogrula(yarim)
        self.assertFalse(k)
        self.assertIn("eksik OLE", neden)
        metin = self.tmp / "metin.ppt"
        metin.write_text("ppt degil", encoding="utf-8")
        k, neden = self.ofis.intake_dogrula(metin)
        self.assertFalse(k)
        self.assertIn("OLE imzasi yok", neden)
        bos = self.tmp / "bos.ppt"
        bos.write_bytes(b"")
        self.assertFalse(self.ofis.intake_dogrula(bos)[0])
        # COM yok -> ValueError("PPT: ms-office-com yok ...") (sessiz dusmez)
        with mock.patch.object(self.ofis, "_ms_office", return_value=self._sahte_mso(komut_acik=False)):
            with self.assertRaises(ValueError) as cm:
                self.ofis.donustur_eser(iyi, "eski")
            self.assertIn("PPT: ms-office-com yok", str(cm.exception))
            with self.assertRaises(ValueError) as cm:
                self.ofis.eser_yaz(make_space(self.tmp / "sp_ppt_yok"), iyi, "eski")
            self.assertIn("PPT: ms-office-com yok", str(cm.exception))
        self.assertFalse((self.tmp / "sp_ppt_yok" / "cleaned" / "eski" / "eski.md").exists())

    def test_ppt_com_hatasi_ve_basarisi(self):
        mso_mod = self.ofis._ms_office()
        if mso_mod is None:
            self.skipTest("ms_office_com modülü yok")
        ole = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64
        src = self.tmp / "eski_sunum.ppt"
        src.write_bytes(ole)
        # 1) COM hatasi -> ValueError("PPT: ms-office-com başarısız: ...")
        sahte_hata = self._sahte_mso(komut_acik=True,
                                     cevir_gecici=lambda *a, **k: (_ for _ in ()).throw(
                                         mso_mod.MsOfficeHata("PowerPoint patladi (test)")))
        with mock.patch.object(self.ofis, "_ms_office", return_value=sahte_hata):
            with self.assertRaises(ValueError) as cm:
                self.ofis.donustur_eser(src, "eski-sunum")
            self.assertIn("PPT: ms-office-com başarısız", str(cm.exception))
            self.assertIn("PowerPoint patladi", str(cm.exception))
        # 2) basarili: gecici pptx -> mevcut pptx hatti; eser_yaz index/slides.jsonl yazar
        td = tempfile.mkdtemp(prefix="kovan_com_", dir=str(self.tmp))
        pptx_yolu = Path(td) / "eski_sunum.pptx"
        make_pptx(pptx_yolu, ornek_pptx_slaytlari())
        sahte_ok = self._sahte_mso(
            komut_acik=True,
            cevir_gecici=lambda s, uz, tur=None, timeout=None: (pptx_yolu, td))
        space = make_space(self.tmp / "sp_ppt")
        shutil.copyfile(src, space / "sources" / "raw" / "eski_sunum.ppt")
        with mock.patch.object(self.ofis, "_ms_office", return_value=sahte_ok):
            n = self.ofis.isle(space, sessiz=True)
        self.assertEqual(n, {"islenen": 1, "atlanan": 0, "hatali": 0})
        self.assertFalse(Path(td).exists())
        args, _kw = sahte_ok.cevir_gecici.call_args
        self.assertEqual((Path(args[0]), args[1], args[2]),
                         (space / "sources" / "raw" / "eski_sunum.ppt", ".pptx", "powerpoint"))
        meta = json.loads((space / "cleaned" / "eski-sunum" / "_meta.json").read_text(encoding="utf-8"))
        self.assertEqual((meta["kind"], meta["ext"], meta["kaynak_bicim"], meta["ceviri"]),
                         ("pptx", ".ppt", ".ppt", "ms-office-com"))
        self.assertEqual(meta["engine"], "python-pptx" if _b_kutuphaneleri_var() else "stdlib")
        self.assertEqual(len(meta["slides"]), len(ornek_pptx_slaytlari()))
        self.assertEqual(meta["slides"][0]["title"], "Başlık 1")
        md = (space / "cleaned" / "eski-sunum" / "eski-sunum.md").read_text(encoding="utf-8")
        self.assertTrue(md.startswith("# eski-sunum\n"))
        self.assertIn("## Slayt 1: Başlık 1", md)
        slides = [json.loads(ln) for ln in
                  (space / "index" / "slides.jsonl").read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertTrue(slides)
        self.assertTrue(all(s["book"] == "eski-sunum" for s in slides))
        self.assertEqual(slides[0]["title"], "Başlık 1")
        log = (space / "outputs" / "logs" / "ofis_donustur.csv").read_text(encoding="utf-8")
        self.assertIn("eski_sunum.ppt,eski-sunum,pptx,ok", log)

    def test_ppt_metin_isle_com_yok_katalog_ve_hatali(self):
        # metin_donustur.isle: .ppt OFIS_UZANTILARI'nda -> eser_yaz hata -> ikili katalog + hata sayaci
        space = make_space(self.tmp / "sp_metin_ppt")
        raw = space / "sources" / "raw"
        (raw / "eski.ppt").write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64)
        with mock.patch.dict(os.environ, {"KOVAN_MSOFFICE_COM": "0"}):
            n = self.metin.isle(space, sessiz=True)
        self.assertEqual(n, {"islenen": 0, "atlanan": 0, "hatali": 1})
        md = (space / "cleaned" / "eski" / "eski.md").read_text(encoding="utf-8")
        self.assertIn("# eski.ppt", md)
        self.assertIn("eski Office ikili biçimi (OLE)", md)
        meta = json.loads((space / "cleaned" / "eski" / "_meta.json").read_text(encoding="utf-8"))
        self.assertEqual((meta["kind"], meta["ext"], meta["kaynak_bicim"], meta["ceviri"]),
                         ("binary", ".ppt", ".ppt", "yok"))
        self.assertIn("PPT: ms-office-com yok", meta["ceviri_hata"])


def _resimli_epub_uret(path: Path, png1: bytes, png2: bytes) -> None:
    """2 bolumlu, 2 gorselli (biri bolumde referansli 'Images/kanat.png', biri referanssiz
    'Images/logo.png') minimal EPUB."""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml",
                   '<?xml version="1.0"?><container version="1.0" '
                   'xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
                   '<rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
                   "</rootfiles></container>")
        opf = ('<?xml version="1.0" encoding="utf-8"?>'
               '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id">'
               '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Resimli Kitap</dc:title>'
               '<dc:identifier id="id">urn:uuid:test2</dc:identifier><dc:language>tr</dc:language></metadata>'
               '<manifest>'
               '<item id="c1" href="bolum1.xhtml" media-type="application/xhtml+xml"/>'
               '<item id="c2" href="bolum2.xhtml" media-type="application/xhtml+xml"/>'
               '<item id="g1" href="Images/kanat.png" media-type="image/png"/>'
               '<item id="g2" href="Images/logo.png" media-type="image/png"/>'
               '</manifest><spine><itemref idref="c1"/><itemref idref="c2"/></spine></package>')
        z.writestr("OEBPS/content.opf", opf)
        z.writestr("OEBPS/bolum1.xhtml",
                   '<?xml version="1.0" encoding="utf-8"?><html xmlns="http://www.w3.org/1999/xhtml">'
                   '<head><title>Birinci Bölüm</title></head><body><h1>Birinci Bölüm</h1>'
                   '<p>Kesit görseli aşağıdadır.</p><img src="Images/kanat.png" alt="Kanat kesiti"/></body></html>')
        z.writestr("OEBPS/bolum2.xhtml",
                   '<?xml version="1.0" encoding="utf-8"?><html xmlns="http://www.w3.org/1999/xhtml">'
                   '<head><title>İkinci Bölüm</title></head><body><h1>İkinci Bölüm</h1>'
                   '<p>Metin bitti.</p></body></html>')
        z.writestr("OEBPS/Images/kanat.png", png1)
        z.writestr("OEBPS/Images/logo.png", png2)


# --------------------------------------------------------------------------- #
# 9. tur (C1) sentetik XML enjeksiyon yardimcilari: pivot, chartEx, SmartArt
# --------------------------------------------------------------------------- #
def _zip_yeniden_yaz(path: Path, ekler: dict = None, degistir: dict = None, sil=()) -> None:
    """Zip'i yeniden yazar: ekler {ad: str|bytes}, degistir {ad: fn(bytes)->bytes}, sil ad kumesi."""
    ekler = ekler or {}
    degistir = degistir or {}
    sil = set(sil)
    gecici = path.with_name(path.name + ".tmpzip")
    with zipfile.ZipFile(path) as zin, zipfile.ZipFile(gecici, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            if item.filename in sil:
                continue
            veri = zin.read(item.filename)
            if item.filename in degistir:
                veri = degistir[item.filename](veri)
            zout.writestr(item, veri)
        for ad, veri in ekler.items():
            zout.writestr(ad, veri)
    os.replace(gecici, path)


def _pivot_enjekte(path: Path) -> None:
    """xlsx'e sentetik pivotTable1 + pivotCacheDefinition1 + sheet rels + workbook pivotCaches ekler."""
    ns = NS_SS
    cache = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             f'<pivotCacheDefinition xmlns="{ns}" xmlns:r="{NS_R}" recordCount="0" refreshOnLoad="1">'
             '<cacheSource type="worksheet"><worksheetSource ref="A1:D20" sheet="Veri"/></cacheSource>'
             '<cacheFields count="4">'
             '<cacheField name="Bölge" numFmtId="0"><sharedItems/></cacheField>'
             '<cacheField name="Ürün" numFmtId="0"><sharedItems/></cacheField>'
             '<cacheField name="Satış" numFmtId="0"><sharedItems/></cacheField>'
             '<cacheField name="Ay" numFmtId="0"><sharedItems/></cacheField>'
             '</cacheFields></pivotCacheDefinition>')
    pivot = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             f'<pivotTableDefinition xmlns="{ns}" name="PivotTable1" cacheId="1" dataOnRows="0" applyNumberFormats="0">'
             '<location ref="F3:H10" firstHeaderRow="1" firstDataRow="1" firstDataCol="1"/>'
             '<pivotFields count="4">'
             '<pivotField axis="axisRow" showAll="0"><items count="1"><item x="0"/></items></pivotField>'
             '<pivotField showAll="0"/>'
             '<pivotField dataField="1" showAll="0"/>'
             '<pivotField axis="axisCol" showAll="0"/>'
             '</pivotFields>'
             '<rowFields count="1"><field x="0"/></rowFields>'
             '<rowItems count="1"><i><x/></i></rowItems>'
             '<colFields count="1"><field x="3"/></colFields>'
             '<colItems count="1"><i/></colItems>'
             '<pageFields count="1"><pageField fld="1" hier="0"/></pageFields>'
             '<dataFields count="2"><dataField name="Toplam Satış" fld="2"/>'
             '<dataField name="Adet" fld="2" subtotal="count"/></dataFields>'
             '</pivotTableDefinition>')

    def _wb_ekle(b):
        ek = '<pivotCaches><pivotCache cacheId="1" r:id="rIdPC1"/></pivotCaches>'
        return b.decode("utf-8").replace("</workbook>", ek + "</workbook>").encode("utf-8")

    def _wbrels_ekle(b):
        ek = (f'<Relationship Id="rIdPC1" Type="{NS_R}/pivotCacheDefinition" '
              'Target="pivotCache/pivotCacheDefinition1.xml"/>')
        return b.decode("utf-8").replace("</Relationships>", ek + "</Relationships>").encode("utf-8")

    srels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             f'<Relationships xmlns="{NS_PR}">'
             f'<Relationship Id="rIdP1" Type="{NS_R}/pivotTable" Target="../pivotTables/pivotTable1.xml"/>'
             "</Relationships>")
    prels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             f'<Relationships xmlns="{NS_PR}">'
             f'<Relationship Id="rIdC1" Type="{NS_R}/pivotCacheDefinition" '
             'Target="../pivotCache/pivotCacheDefinition1.xml"/>'
             "</Relationships>")
    _zip_yeniden_yaz(path, ekler={
        "xl/pivotCache/pivotCacheDefinition1.xml": cache,
        "xl/pivotTables/pivotTable1.xml": pivot,
        "xl/pivotTables/_rels/pivotTable1.xml.rels": prels,
        "xl/worksheets/_rels/sheet1.xml.rels": srels,
    }, degistir={"xl/workbook.xml": _wb_ekle, "xl/_rels/workbook.xml.rels": _wbrels_ekle})


def _chartex_xml(tur="waterfall", baslik="Gelir Akışı", seri="Gelir",
                 kats=("Oca", "Şub", "Mar"), degerler=(10, 20, 30)) -> str:
    """Sentetik cx:chartSpace (chartEx: waterfall/treemap...) — strDim/numDim onbellekli."""
    cx = "http://schemas.microsoft.com/office/drawing/2014/chartex"
    pts_k = "".join(f'<cx:pt idx="{i}">{xml_esc(str(k))}</cx:pt>' for i, k in enumerate(kats))
    pts_d = "".join(f'<cx:pt idx="{i}">{xml_esc(str(v))}</cx:pt>' for i, v in enumerate(degerler))
    title = (f'<cx:title><cx:tx><cx:rich><a:p><a:r><a:t>{xml_esc(baslik)}</a:t></a:r></a:p></cx:rich></cx:tx></cx:title>'
             if baslik else "")
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<cx:chartSpace xmlns:cx="{cx}" xmlns:a="{NS_A}" xmlns:r="{NS_R}">'
            '<cx:chartData><cx:data id="0">'
            f'<cx:strDim type="cat"><cx:f>Sayfa1!$A$2:$A$4</cx:f><cx:lvl ptCount="{len(kats)}">{pts_k}</cx:lvl></cx:strDim>'
            f'<cx:numDim type="val"><cx:f>Sayfa1!$B$2:$B$4</cx:f><cx:lvl ptCount="{len(degerler)}">{pts_d}</cx:lvl></cx:numDim>'
            '</cx:data></cx:chartData>'
            f'<cx:chart>{title}<cx:plotArea><cx:plotAreaRegion>'
            f'<cx:series layoutId="{xml_esc(tur)}"><cx:tx><cx:txData><cx:v>{xml_esc(seri)}</cx:v></cx:txData></cx:tx>'
            '<cx:dataId val="0"/></cx:series>'
            '</cx:plotAreaRegion></cx:plotArea></cx:chart></cx:chartSpace>')


def _xdr_chartex_anchor(n: int, rid: str) -> str:
    return ('<xdr:twoCellAnchor><xdr:from><xdr:col>8</xdr:col><xdr:colOff>0</xdr:colOff>'
            f'<xdr:row>{n}</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from>'
            '<xdr:to><xdr:col>14</xdr:col><xdr:colOff>0</xdr:colOff>'
            f'<xdr:row>{n + 15}</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to>'
            f'<xdr:graphicFrame macro=""><xdr:nvGraphicFramePr><xdr:cNvPr id="{300 + n}" name="GrafikEx {n}"/>'
            '<xdr:cNvGraphicFramePr/></xdr:nvGraphicFramePr>'
            '<xdr:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/></xdr:xfrm>'
            '<a:graphic><a:graphicData uri="http://schemas.microsoft.com/office/drawing/2014/chartex">'
            f'<cx:chart xmlns:cx="http://schemas.microsoft.com/office/drawing/2014/chartex" r:id="{rid}"/>'
            '</a:graphicData></a:graphic></xdr:graphicFrame><xdr:clientData/></xdr:twoCellAnchor>')


def _diyagram_enjekte(path: Path, slayt_no: int = 1, metinler=("Kök Süreç", "Dal A", "Dal B", "Alt Dal B1")) -> None:
    """pptx'e SmartArt benzeri diagramData parcasi + slayt rels (diagramData) enjekte eder."""
    parcalar = []
    for i, m in enumerate(metinler):
        tip = ' type="doc"' if i == 0 else ""
        parcalar.append(f'<dgm:pt modelId="{i}"{tip}><dgm:t><a:p><a:r><a:t>{xml_esc(m)}</a:t></a:r></a:p></dgm:t></dgm:pt>')
    data = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<dgm:dataModel xmlns:dgm="http://schemas.openxmlformats.org/drawingml/2006/diagram" '
            f'xmlns:a="{NS_A}"><dgm:ptLst>{"".join(parcalar)}</dgm:ptLst></dgm:dataModel>')
    rels_ad = f"ppt/slides/_rels/slide{slayt_no}.xml.rels"

    def _rels_ekle(b):
        ek = f'<Relationship Id="rIdDiag1" Type="{NS_R}/diagramData" Target="../diagrams/data1.xml"/>'
        return b.decode("utf-8").replace("</Relationships>", ek + "</Relationships>").encode("utf-8")

    _zip_yeniden_yaz(path, ekler={"ppt/diagrams/data1.xml": data}, degistir={rels_ad: _rels_ekle})


if __name__ == "__main__":
    unittest.main(verbosity=2)
