import base64,io,json,unittest
from types import SimpleNamespace
from app import Handler
from excel import example_workbook,inspect
class HTTPTests(unittest.TestCase):
    def handler(self,path,body=None):
        h=object.__new__(Handler);h.path=path
        h.server=SimpleNamespace(server_port=8765)
        class Headers(dict):
            def get_content_type(self):return "application/json"
        data=json.dumps(body or {}).encode()
        h.headers=Headers({"Host":"127.0.0.1:8765","Origin":"http://127.0.0.1:8765","Content-Length":str(len(data))})
        h.rfile=io.BytesIO(data)
        h.response=None
        def respond(code,body,ctype="application/json",filename=None):h.response=(code,body,ctype,filename)
        h.respond=respond
        return h
    def test_query(self):
        h=self.handler("/?utm_source=chatgpt.com");h.do_GET()
        self.assertEqual(h.response[0],200);self.assertIn(b"excel-panel",h.response[1])
    def test_excel_routes(self):
        h=self.handler("/api/excel/sample");h.do_GET()
        self.assertEqual(h.response[0],200)
        payload={"file":base64.b64encode(h.response[1]).decode(),"sheet":0,"header":1}
        h=self.handler("/api/excel/inspect",payload);h.do_POST()
        self.assertEqual(h.response[0],200);self.assertEqual(h.response[1]["rows"],3)
        payload["actions"]={"0":"token","1":"remove","2":"exclude"}
        h=self.handler("/api/excel/transform",payload);h.do_POST()
        self.assertEqual(h.response[0],200);self.assertEqual(inspect(h.response[1])["rows"],3)
    def test_origin(self):
        h=self.handler("/api/excel/inspect",{});h.headers["Origin"]="https://example.com";h.do_POST()
        self.assertEqual(h.response[0],403)
if __name__=="__main__":unittest.main()
