"""Minimal local XLSX tabular import/export, without external dependencies.

Exports a new one-sheet values-only workbook: no original metadata, hidden
sheets, formulas, hyperlinks, comments, external connections or formatting.
"""
import io, re, zipfile, posixpath
from decimal import Decimal, InvalidOperation
from xml.etree import ElementTree as ET
from collections import Counter
from math import isfinite

NS="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG="http://schemas.openxmlformats.org/package/2006/relationships"
Q=lambda s:f"{{{NS}}}{s}"
MAX_FILE=8*1024*1024
MAX_UNCOMPRESSED=50*1024*1024
MAX_ROWS=10001
MAX_COLS=250
MAX_CELLS=150000
METHODS={"replace","remove","mask","token","detect","exclude"}
class ExcelError(ValueError): pass

def xml_read(z,name):
    try: raw=z.read(name)
    except KeyError: raise ExcelError("Не найдена обязательная часть Excel-файла")
    # The XML formats are not allowed to load or expand custom entities.
    if b"\x00" in raw or re.search(br"<!\s*(?:DOCTYPE|ENTITY)",raw,re.I):
        raise ExcelError("Неподдерживаемый или небезопасный XML")
    try: return ET.fromstring(raw)
    except ET.ParseError: raise ExcelError("Повреждённый Excel-файл")

def open_xlsx(data):
    if len(data)>MAX_FILE: raise ExcelError("Файл больше 8 МБ")
    try: z=zipfile.ZipFile(io.BytesIO(data))
    except (zipfile.BadZipFile,TypeError): raise ExcelError("Поддерживается только .xlsx")
    try:
        entries=z.infolist()
        if len(entries)>2000 or sum(x.file_size for x in entries)>MAX_UNCOMPRESSED:
            raise ExcelError("Внутренний размер файла превышает разрешённый предел")
        names=[x.filename for x in entries]
        if len(names)!=len(set(names)) or any(x.flag_bits&1 for x in entries):
            raise ExcelError("Зашифрованный или некорректный файл не поддерживается")
        if any(n.lower().endswith("vbaproject.bin") for n in names):
            raise ExcelError("Файлы с макросами не поддерживаются")
        book=xml_read(z,"xl/workbook.xml")
        rels=xml_read(z,"xl/_rels/workbook.xml.rels")
        refs={x.attrib.get("Id"):x.attrib.get("Target","") for x in rels
              if x.attrib.get("TargetMode","")!="External" and x.attrib.get("Type","").endswith("/worksheet")}
        sheets=[]
        for s in book.findall(f"{Q('sheets')}/{Q('sheet')}"):
            if s.attrib.get("state","visible")!="visible": continue
            ref=refs.get(s.attrib.get(f"{{{REL}}}id"))
            if not ref: continue
            target=posixpath.normpath(ref.lstrip("/") if ref.startswith("/") else posixpath.join("xl",ref))
            if not target.startswith("xl/worksheets/") or target not in names:
                raise ExcelError("Некорректная структура листа")
            sheets.append({"name":s.attrib.get("name","Лист"),"path":target})
        if not sheets: raise ExcelError("В файле нет доступных видимых листов")
        strings=[]
        if "xl/sharedStrings.xml" in names:
            sst=xml_read(z,"xl/sharedStrings.xml")
            for si in sst.findall(Q("si")):
                strings.append(read_text(si))
                if len(strings)>MAX_CELLS: raise ExcelError("Слишком много текстовых ячеек")
        return z,sheets,strings
    except Exception:
        z.close()
        raise

def read_text(node):
    # Text from rich text runs, excluding phonetic annotation.
    return "".join((t.text or "") for t in node.findall(Q("t"))+node.findall(f"{Q('r')}/{Q('t')}"))

def col_index(ref):
    m=re.fullmatch(r"([A-Z]{1,3})[1-9][0-9]*",ref)
    if not m: raise ExcelError("Некорректный адрес ячейки")
    n=0
    for c in m.group(1): n=n*26+ord(c)-64
    return n-1

def col_name(n):
    out=""
    while n>=0:
        n,r=divmod(n,26);out=chr(65+r)+out;n-=1
    return out

def value_of(c,strings):
    t=c.attrib.get("t","n")
    v=c.find(Q("v"))
    if t=="inlineStr":
        node=c.find(Q("is"))
        return read_text(node) if node is not None else ""
    if v is None or v.text is None: return None
    x=v.text
    if t=="s":
        try:
            i=int(x)
            if not 0<=i<len(strings): raise IndexError
            return strings[i]
        except (ValueError,IndexError): raise ExcelError("Повреждённый индекс текстовой ячейки")
    if t=="b": return x=="1"
    if t in ("str","d","e"): return x
    if t=="n":
        try:
            value=Decimal(x)
            if not value.is_finite() or abs(value.adjusted())>308: raise InvalidOperation
            # Preserve exact numeric text rather than converting long identifiers to floats.
            return value
        except InvalidOperation: raise ExcelError("Недопустимое число в Excel")
    return x

def parse_sheet(z,info,strings,header_row=1):
    if type(header_row) is not int or not 1<=header_row<=MAX_ROWS: raise ExcelError("Неверная строка заголовков")
    root=xml_read(z,info["path"])
    hidden=set()
    for c in root.findall(f"{Q('cols')}/{Q('col')}"):
        if c.attrib.get("hidden") in ("1","true"):
            a=int(c.attrib.get("min","1"));b=int(c.attrib.get("max","1"))
            if not 1<=a<=b<=16384: raise ExcelError("Некорректные скрытые столбцы")
            hidden.update(range(a-1,min(b,MAX_COLS)))
    rows={};maxcol=-1;formulas=0;missing_formula=0;cell_count=0;excluded_hidden_rows=0
    for row in root.findall(f"{Q('sheetData')}/{Q('row')}"):
        r=int(row.attrib.get("r","0"))
        if not 1<=r<=MAX_ROWS:
            # Reject sparse / huge workbooks rather than silently omitting data.
            raise ExcelError("Поддерживается до 10 001 строки на лист")
        if row.attrib.get("hidden","0") in ("1","true"):
            excluded_hidden_rows+=1
            continue
        if r<header_row: continue
        current={}
        for c in row.findall(Q("c")):
            i=col_index(c.attrib.get("r",""))
            if i>=MAX_COLS: raise ExcelError("Поддерживается до 250 столбцов")
            if i in hidden: continue
            if c.find(Q("f")) is not None:
                formulas+=1
                if c.find(Q("v")) is None or c.find(Q("v")).text is None: missing_formula+=1
            v=value_of(c,strings)
            if v is None: continue
            if len(str(v))>32767: raise ExcelError("Ячейка превышает 32 767 символов")
            current[i]=v;maxcol=max(i,maxcol);cell_count+=1
            if cell_count>MAX_CELLS: raise ExcelError("Слишком много заполненных ячеек (максимум 150 000)")
        if current: rows[r]=current
    if header_row not in rows: raise ExcelError("Строка заголовков пуста или скрыта")
    header=rows[header_row]
    cols=[i for i in range(maxcol+1) if i not in hidden]
    if not cols: raise ExcelError("Нет видимых столбцов")
    values=[rows[r] for r in sorted(rows) if r>header_row]
    return cols,header,values,{"formulas":formulas,"missing_formula":missing_formula,"hidden_rows":excluded_hidden_rows,"hidden_columns":len(hidden)}

def inspect(data,sheet=0,header_row=1):
    z,sheets,strings=open_xlsx(data)
    try:
        if type(sheet) is not int or not 0<=sheet<len(sheets): raise ExcelError("Выберите лист")
        cols,headers,rows,meta=parse_sheet(z,sheets[sheet],strings,header_row)
        return {"sheets":[s["name"] for s in sheets],"sheet":sheet,"columns":[
            {"index":c,"name":str(headers.get(c,"")) or f"Столбец {col_name(c)}","letter":col_name(c),
            "count":sum(c in row for row in rows)} for c in cols],
            "rows":len(rows),"meta":meta}
    finally: z.close()

def make_workbook(headers,rows):
    """Write a minimal new, values-only XLSX. Output text is never a formula."""
    ET.register_namespace("",NS)
    root=ET.Element(Q("worksheet"));sd=ET.SubElement(root,Q("sheetData"))
    for ri,values in enumerate([headers]+rows,1):
        row=ET.SubElement(sd,Q("row"),{"r":str(ri)})
        for ci,value in enumerate(values):
            if value is None: continue
            ref=col_name(ci)+str(ri)
            if isinstance(value,bool):
                c=ET.SubElement(row,Q("c"),{"r":ref,"t":"b"});ET.SubElement(c,Q("v")).text="1" if value else "0"
            elif isinstance(value,(Decimal,int,float)) and not isinstance(value,bool):
                if isinstance(value,float) and not isfinite(value): raise ExcelError("Неконечное число")
                c=ET.SubElement(row,Q("c"),{"r":ref,"t":"n"});ET.SubElement(c,Q("v")).text=str(value)
            else:
                c=ET.SubElement(row,Q("c"),{"r":ref,"t":"inlineStr"})
                t=ET.SubElement(ET.SubElement(c,Q("is")),Q("t"),{"{http://www.w3.org/XML/1998/namespace}space":"preserve"})
                t.text=str(value)
    content=io.BytesIO()
    with zipfile.ZipFile(content,"w",zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",'''<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>''')
        z.writestr("_rels/.rels",f'<Relationships xmlns="{PKG}"><Relationship Id="rId1" Type="{REL}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml",f'<workbook xmlns="{NS}" xmlns:r="{REL}"><sheets><sheet name="Результат" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels",f'<Relationships xmlns="{PKG}"><Relationship Id="rId1" Type="{REL}/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
        z.writestr("xl/worksheets/sheet1.xml",ET.tostring(root,encoding="utf-8",xml_declaration=True))
    return content.getvalue()

def transform(data,sheet,header_row,actions,engine=None):
    if not isinstance(actions,dict) or not actions: raise ExcelError("Выберите хотя бы один столбец")
    z,sheets,strings=open_xlsx(data)
    try:
        if type(sheet) is not int or not 0<=sheet<len(sheets): raise ExcelError("Выберите лист")
        cols,headers,rows,meta=parse_sheet(z,sheets[sheet],strings,header_row)
        if any(str(c) not in {str(i) for i in cols} or a not in METHODS for c,a in actions.items()): raise ExcelError("Неверные правила обработки")
        if not any(a in METHODS for a in actions.values()): raise ExcelError("Выберите хотя бы один столбец")
        keep=[c for c in cols if actions.get(str(c))!="exclude"]
        if not keep: raise ExcelError("Нельзя исключить все столбцы")
        tokens={};counts=Counter();out=[]
        if sum(1 for row in rows for c in row if actions.get(str(c))=="detect")>3000:
            raise ExcelError("Для Presidio выберите не более 3 000 заполненных ячеек за один запуск")
        if "detect" in actions.values() and (engine is None or engine.status()["engine"]!="presidio"):
            raise ExcelError("Для поиска сущностей сначала активируйте Presidio")
        for row in rows:
            output=[]
            for c in keep:
                original=row.get(c)
                action=actions.get(str(c))
                if original is None or original=="": output.append(original);continue
                if not action: output.append(original);continue
                value=str(original)
                if action=="remove": output.append(None)
                elif action=="replace": output.append("[СКРЫТО]")
                elif action=="mask": output.append("*"*len(value))
                elif action=="token":
                    key=(c,value)
                    if key not in tokens:
                        counts[("tokens",c)]+=1
                        tokens[key]=f"[COL_{col_name(c)}_{counts[('tokens',c)]:04}]"
                    output.append(tokens[key])
                elif action=="detect": output.append(engine.process(value,"replace")["text"])
                counts[("cells",c)]+=1
            out.append(output)
        # Generic output filename and sheet name, no source metadata.
        # Header values are retained; UI makes this an explicit warning.
        return make_workbook([headers[c] if c in headers and headers[c]!="" else f"Столбец {col_name(c)}" for c in keep],out)
    finally: z.close()

def example_workbook():
    return make_workbook(["Сотрудник","ИНН","Email","Подразделение","Сумма, ₽"],
        [["Иванов Иван Иванович","000000000000","employee1@example.com","Логистика",35000],
         ["Петров Пётр Петрович","111111111111","employee2@example.com","Продажи",18000],
         ["Иванов Иван Иванович","000000000000","employee1@example.com","Логистика",12000]])
