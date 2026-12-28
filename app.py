#!/usr/bin/env python3
"""Loopback-only test server. No request bodies logged or persisted."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import argparse, json, base64, binascii
from urllib.parse import urlsplit
from excel import inspect as inspect_excel, transform as transform_excel, example_workbook, ExcelError, MAX_FILE
from privacy import PrivacyEngine

ROOT=Path(__file__).resolve().parent
engine=PrivacyEngine()
MAX_BYTES=200_000
MAX_EXCEL_BODY=12*1024*1024
XLSX_TYPE="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def valid_host(self):
        return self.headers.get("Host") in {f"127.0.0.1:{self.server.server_port}",f"localhost:{self.server.server_port}"}
    def respond(self,code,body,ctype="application/json; charset=utf-8",filename=None):
        if isinstance(body,dict): body=json.dumps(body,ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type",ctype)
        self.send_header("Content-Length",str(len(body)))
        if filename: self.send_header("Content-Disposition",f'attachment; filename="{filename}"')
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy","default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        if not self.valid_host(): return self.respond(403,{"error":"Недопустимый адрес"})
        path=urlsplit(self.path).path
        if path=="/api/status": return self.respond(200,engine.status())
        if path=="/api/excel/sample": return self.respond(200,example_workbook(),XLSX_TYPE,"privacy-lab-sample.xlsx")
        files={"/":("index.html","text/html; charset=utf-8"),"/style.css":("style.css","text/css; charset=utf-8"),"/app.js":("app.js","application/javascript; charset=utf-8"),"/excel.js":("excel.js","application/javascript; charset=utf-8")}
        if path not in files: return self.respond(404,{"error":"Не найдено"})
        name,ctype=files[path]
        self.respond(200,(ROOT/"static"/name).read_bytes(),ctype)
    def do_POST(self):
        allowed={f"http://127.0.0.1:{self.server.server_port}",f"http://localhost:{self.server.server_port}"}
        if not self.valid_host() or self.headers.get("Origin") not in allowed:
            return self.respond(403,{"error":"Недопустимый источник запроса"})
        path=urlsplit(self.path).path
        if path in {"/api/excel/inspect","/api/excel/transform"}: return self.handle_excel(path)
        if path!="/api/process": return self.respond(404,{"error":"Не найдено"})
        if self.headers.get_content_type()!="application/json": return self.respond(415,{"error":"Ожидается JSON"})
        try:
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=MAX_BYTES: return self.respond(413,{"error":"Слишком большой запрос"})
            data=json.loads(self.rfile.read(n))
            text=data.get("text")
            if not isinstance(text,str) or not text.strip(): raise ValueError()
            if len(text)>50000: return self.respond(413,{"error":"Максимум 50 000 символов"})
            if data.get("method") not in {"replace","remove","mask","token"}: raise ValueError()
        except (ValueError,AttributeError,UnicodeError):
            return self.respond(400,{"error":"Некорректный запрос"})
        try:
            self.respond(200,engine.process(text,data["method"]))
        except Exception:
            self.respond(500,{"error":"Обработка остановлена из-за ошибки движка. Результат не сформирован."})

    def handle_excel(self,path):
        if self.headers.get_content_type()!="application/json":
            return self.respond(415,{"error":"Ожидается JSON"})
        try:
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=MAX_EXCEL_BODY: return self.respond(413,{"error":"Файл слишком большой"})
            data=json.loads(self.rfile.read(n))
            raw=base64.b64decode(data["file"],validate=True)
            if len(raw)>MAX_FILE: raise ExcelError("Файл больше 8 МБ")
            sheet=data.get("sheet",0)
            header=data.get("header",1)
            if path.endswith("/inspect"):
                return self.respond(200,inspect_excel(raw,sheet,header))
            output=transform_excel(raw,sheet,header,data.get("actions"),engine)
            return self.respond(200,output,XLSX_TYPE,"privacy-lab-result.xlsx")
        except ExcelError as exc:
            return self.respond(400,{"error":str(exc)})
        except (ValueError,TypeError,KeyError,AttributeError,binascii.Error):
            return self.respond(400,{"error":"Некорректный Excel-файл или параметры"})
        except Exception:
            return self.respond(500,{"error":"Обработка остановлена. Результат не сформирован."})

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--port",type=int,default=8765)
    args=p.parse_args()
    server=ThreadingHTTPServer(("127.0.0.1",args.port),Handler)
    print(f"Privacy Lab: http://127.0.0.1:{args.port} | {engine.status()['engine']}",flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
