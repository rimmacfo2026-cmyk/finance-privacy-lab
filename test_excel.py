import io, zipfile, unittest
from decimal import Decimal
from excel import (inspect,transform,make_workbook,example_workbook,open_xlsx,parse_sheet,ExcelError)
def values(blob):
    z,sheets,strings=open_xlsx(blob)
    try: return parse_sheet(z,sheets[0],strings)
    finally:z.close()
class ExcelTests(unittest.TestCase):
    def test_inspect(self):
        x=inspect(example_workbook())
        self.assertEqual(x["rows"],3)
        self.assertEqual(len(x["columns"]),5)
        self.assertEqual(x["columns"][0]["name"],"Сотрудник")
    def test_transform(self):
        x=transform(example_workbook(),0,1,{"0":"token","1":"remove","2":"exclude"})
        cols,header,rows,_=values(x)
        self.assertEqual([header[c] for c in cols],["Сотрудник","ИНН","Подразделение","Сумма, ₽"])
        self.assertEqual(rows[0][0],rows[2][0])
        self.assertNotEqual(rows[0][0],rows[1][0])
        self.assertNotIn(1,rows[0])
        self.assertEqual([row[3] for row in rows],[Decimal(35000),Decimal(18000),Decimal(12000)])
        with zipfile.ZipFile(io.BytesIO(x)) as z:
            raw=b"".join(z.read(n) for n in z.namelist())
            self.assertNotIn("Иванов".encode(),raw)
            self.assertNotIn(b"employee1@example.com",raw)
            self.assertNotIn(b"000000000000",raw)
    def test_mask_and_replace(self):
        x=transform(example_workbook(),0,1,{"0":"replace","1":"mask"})
        _,_,rows,_=values(x)
        self.assertEqual(rows[0][0],"[СКРЫТО]")
        self.assertEqual(rows[0][1],"************")
    def test_reject_invalid(self):
        for b in [b"not a spreadsheet",b""]:
            with self.assertRaises(ExcelError): inspect(b)
        with self.assertRaises(ExcelError): transform(example_workbook(),0,1,{"999":"token"})
        with self.assertRaises(ExcelError): transform(example_workbook(),0,1,{str(i):"exclude" for i in range(5)})
        with self.assertRaises(ExcelError): transform(example_workbook(),0,1,{"0":"detect"})
    def test_plain_formula_text(self):
        b=make_workbook(["A","B"],[["=1+2","012345"]])
        _,_,rows,_=values(b)
        self.assertEqual(rows[0][0],"=1+2")
        self.assertEqual(rows[0][1],"012345")
        with zipfile.ZipFile(io.BytesIO(b)) as z:
            self.assertNotIn(b"<f>",z.read("xl/worksheets/sheet1.xml"))
    def test_hidden_and_formula(self):
        source=make_workbook(["Hidden","Amount","Formula"],[["secret",23,5],["hiddenrow",100,5],["visible",7,5]])
        out=io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(source)) as z,zipfile.ZipFile(out,'w') as o:
            for name in z.namelist():
                data=z.read(name)
                if name=="xl/worksheets/sheet1.xml":
                    data=data.replace(b"<sheetData>",b'<cols><col min="1" max="1" hidden="1"/></cols><sheetData>')
                    data=data.replace(b'<row r="3">',b'<row r="3" hidden="1">')
                    data=data.replace(b'<c r="C2" t="n"><v>5</v>',b'<c r="C2" t="n"><f>A1</f><v>5</v>')
                o.writestr(name,data)
        x=inspect(out.getvalue())
        self.assertEqual(x["meta"]["formulas"],1)
        self.assertEqual(x["rows"],2)
        result=transform(out.getvalue(),0,1,{"2":"remove"})
        _,header,rows,_=values(result)
        self.assertEqual(header[0],"Amount")
        self.assertEqual([r[0] for r in rows],[Decimal(23),Decimal(7)])
        with zipfile.ZipFile(io.BytesIO(result)) as z:
            data=z.read("xl/worksheets/sheet1.xml")
            self.assertNotIn(b"secret",data); self.assertNotIn(b"<f>",data)
if __name__=="__main__":unittest.main()
