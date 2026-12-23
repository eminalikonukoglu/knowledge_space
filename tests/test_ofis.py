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
def make_xlsx(path: Path, sheets: list) -> None:
    """sheets: [{"name","rows":[[hucre,...]],"hidden":bool,"merges":[...]}]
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

    sheet_xmls = []
    for sy in sheets:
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
        sheet_xmls.append(
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<worksheet xmlns="{NS_SS}"><dimension ref="{dim}"/><sheetData>'
            + "".join(rows_xml) + "</sheetData>" + merge_xml + "</worksheet>")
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
          '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
          + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(1, n + 1))
          + '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
          '<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/>'
          "</Types>")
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


def _pptx_gorsel(id_: int) -> str:
    return (f'<p:pic><p:nvPicPr><p:cNvPr id="{id_}" name="Resim {id_}" descr="Kanat profili"/>'
            '<p:cNvPicPr/><p:nvPr/></p:nvPicPr>'
            '<p:blipFill><a:blip r:embed="rId2"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>'
            '<p:spPr><a:xfrm><a:off x="914400" y="914400"/><a:ext cx="914400" cy="914400"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>')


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
    """slides: [{"title","bullets":[(lvl,metin)|metin],"notes":[satir]|str|None,
    "table":[[...]]|None,"image":bool}]"""
    n = len(slides)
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
        if sl.get("image"):
            ic.append(_pptx_gorsel(5))
        parts[f"ppt/slides/slide{i}.xml"] = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<p:sld xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}"><p:cSld>'
            + _sp_tree("".join(ic)) + "</p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>")
        srels = ['<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>']
        if sl.get("image"):
            srels.append('<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="../media/image1.png"/>')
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
            srels.append(f'<Relationship Id="rId3" Type="{NS_R}/notesSlide" Target="../notesSlides/notesSlide{i}.xml"/>')
        parts[f"ppt/slides/_rels/slide{i}.xml.rels"] = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<Relationships xmlns="{NS_PR}">' + "".join(srels) + "</Relationships>")
    if any(sl.get("image") for sl in slides):
        parts["ppt/media/image1.png"] = PNG_1X1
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
        self.assertIn("| 3 | Defter | 7.5 | 12.5 |", md)
        self.assertIn("| 1 | Not | TRUE |", md)
        s0, s1 = meta["sheets"]
        self.assertEqual((s0["no"], s0["name"], s0["pages"], s0["range"]), (1, "Özet", [1], "A1:C3"))
        self.assertEqual((s0["rows"], s0["cols"], s0["formulas"], s0["hidden"]), (3, 3, 0, False))
        self.assertEqual((s1["no"], s1["name"], s1["pages"], s1["range"]), (2, "İkinci Sayfa", [2], "A1:B1"))
        self.assertEqual(len(r["tables"]), 2)
        t0 = r["tables"][0]
        self.assertEqual(t0["kind"], "xlsx")
        self.assertEqual(t0["sheet"], "Özet")
        self.assertEqual(t0["headers"], ["Ürün", "Adet", "Tarih"])
        self.assertEqual((t0["n_rows"], t0["n_cols"], t0["formulas"]), (2, 3, 0))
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
        # gorsel_donustur yokmus gibi: PNG eski ikili katalog davranisina duser (LLM cagrilmaz)
        from unittest import mock
        with mock.patch.object(self.metin, "_gorsel", return_value=None):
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
        self.assertIn("formül yok", self.space_ofis.cmd_table(space, "tablo", "Özet", formula=True))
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
        self.assertEqual(json.loads((space / "cleaned" / "notlar" / "_meta.json").read_text(encoding="utf-8")),
                         {"kind": "text", "ext": ".json", "redacted": 0})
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
