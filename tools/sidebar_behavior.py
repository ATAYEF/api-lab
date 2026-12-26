import os, sys, tempfile, threading, json, urllib.request, http.server
sys.path.insert(0, "/home/claude/proj/API testing tool"); os.chdir("/home/claude/proj/API testing tool")
os.environ["QUOTABATCH_DATA_DIR"] = tempfile.mkdtemp()
from backend import web_server
from backend.job_state import JobState
from backend import test_namespaced_inputs as t
class Fake(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        host = f"http://127.0.0.1:{self.server.server_address[1]}"
        body = t.ARRAY_SCHEMA if "xsd=xsd3" in self.path else t.WSDL.replace("https://svc.local/s?xsd=xsd3", f"{host}/s?xsd=xsd3").replace("https://svc.local/s", f"{host}/s")
        d = body.encode(); self.send_response(200); self.send_header("Content-Type","text/xml"); self.send_header("Content-Length",str(len(d))); self.end_headers(); self.wfile.write(d)
fake = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fake); threading.Thread(target=fake.serve_forever, daemon=True).start()
server = web_server.create_server(JobState(), port=0); port = server.server_address[1]
threading.Thread(target=server.serve_forever, daemon=True).start()
H={"Host": f"127.0.0.1:{port}"}
def call(path, payload):
    r = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=json.dumps(payload).encode(), method="POST", headers=H); return json.loads(urllib.request.urlopen(r).read())
def req(n,p): return {"name": n, "request": {"method": "GET", "url": f"http://127.0.0.1:1/{p}"}}
call("/api/rest/import/postman", {"text": json.dumps({"info":{"name":"GW","schema":"https://schema.getpostman.com/json/collection/v2.1.0/collection.json"},"item":[
  {"name":"مجوزها","item":[req("m1","a"),req("m2","b"),req("m3","c")]},{"name":"AsnafGW","item":[req("t1","t"),req("t2","u")]},{"name":"Solo","item":[req("only","o")]}]})})
from playwright.sync_api import sync_playwright
ok=True
def check(name, cond, extra=""):
    global ok; ok = ok and bool(cond); print(("PASS " if cond else "FAIL ")+name, extra)
with sync_playwright() as p:
    b=p.chromium.launch(); page=b.new_page(viewport={"width":1300,"height":900}); errs=[]; page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(f"http://127.0.0.1:{port}/"); page.wait_for_timeout(900)
    page.evaluate("() => { const k=document.getElementById('tourSkip')||document.getElementById('tourClose'); if (k) k.click(); }"); page.wait_for_timeout(300)
    # ---- SOAP world
    page.fill("#endpoint", f"http://127.0.0.1:{fake.server_address[1]}/s"); page.click("#discoverButton"); page.wait_for_timeout(1200)
    page.fill("#methodInput", "GetStuffs"); page.wait_for_timeout(300)
    page.evaluate("() => { const li=document.querySelector('#methodList li'); li.dispatchEvent(new MouseEvent('mousedown',{bubbles:true})); li.click(); }"); page.wait_for_timeout(600)
    page.locator("#mappingBody textarea").first.fill("5"); page.click("#manualSubmit"); page.wait_for_timeout(1200)
    soap_blocks = lambda: page.evaluate("() => [...document.querySelectorAll('#servicesList .service-block')].map(b=>[b.querySelector('.group-name').textContent, [...b.querySelectorAll('.method-list li .item-title')].map(x=>x.textContent)])")
    check("soap sidebar lists the called service", soap_blocks()==[["Svc",["GetStuffs"]]], soap_blocks())
    blk=page.locator("#servicesList .service-block").first
    blk.locator("summary .row-menu-btn").click(); page.get_by_text("تغییر نام سرویس").click()
    page.locator("#servicesList .rename-input").fill("نام تازه"); page.keyboard.press("Enter"); page.wait_for_timeout(700)
    check("soap rename works", soap_blocks()[0][0]=="نام تازه", soap_blocks())
    page.fill("#sideSearch", "zzz"); page.wait_for_timeout(200)
    check("soap search hides non-matching", page.evaluate("() => document.querySelector('#servicesList .service-block').hidden"))
    page.fill("#sideSearch", "GetStuffs"); page.wait_for_timeout(200)
    check("soap search shows a match", not page.evaluate("() => document.querySelector('#servicesList .service-block').hidden"))
    page.fill("#sideSearch", "")
    page.locator("#servicesList .method-list li .row-menu-btn").first.click(); page.get_by_text("افزودن به سرویس‌های منتخب").click(); page.wait_for_timeout(500)
    check("soap star mark appears", page.locator("#servicesList .selected-mark").count()==1)
    page.locator("#servicesList .method-list li .row-menu-btn").first.click(); page.get_by_text("حذف این متد از سرویس").click(); page.wait_for_timeout(300)
    page.get_by_role("button", name="حذف", exact=True).last.click(); page.wait_for_timeout(700)
    check("soap method deleted", page.locator("#servicesList .method-list li").count()==0)
    # ---- REST world
    page.evaluate("""() => { const t=[...document.querySelectorAll('button,[role=tab]')].find(x=>x.textContent.includes('REST')); if(t) t.click(); }"""); page.wait_for_timeout(500)
    rb = lambda: page.evaluate("() => [...document.querySelectorAll('#restServicesList .service-block')].map(b=>[b.querySelector('.group-name').textContent, b.classList.contains('is-single'), [...b.querySelectorAll('.method-list li .item-title')].map(x=>x.textContent)])")
    check("rest list with a single-request row", rb()==[["مجوزها",False,["m1","m2","m3"]],["AsnafGW",False,["t1","t2"]],["Solo — only" if False else "Solo",True,[]]], rb())
    page.locator("#restServicesList li", has_text="m3").first.drag_to(page.locator("#restServicesList li", has_text="m1").first, target_position={"x":50,"y":4}); page.wait_for_timeout(800)
    check("rest drag reorders", rb()[0][2]==["m3","m1","m2"], rb()[0])
    page.locator("#restServicesList li", has_text="m2").first.drag_to(page.locator("#restServicesList li", has_text="t1").first, target_position={"x":50,"y":4}); page.wait_for_timeout(800)
    check("rest drag moves to another service", rb()[1][2]==["m2","t1","t2"], rb()[1])
    page.fill("#restSideSearch", "t2"); page.wait_for_timeout(200)
    check("rest search filters", page.evaluate("() => [...document.querySelectorAll('#restServicesList .service-block')].filter(b=>!b.hidden).length")==1)
    page.fill("#restSideSearch", "")
    blk=page.locator("#restServicesList .service-block", has_text="AsnafGW").first
    blk.locator("summary .row-menu-btn").click(); page.get_by_text("تغییر نام سرویس").click()
    page.locator("#restServicesList .rename-input").fill("Gateway"); page.keyboard.press("Enter"); page.wait_for_timeout(700)
    check("rest rename works", "Gateway" in [x[0] for x in rb()], rb())
    page.locator("#restServicesList li", has_text="m1").first.locator(".row-menu-btn").click(); page.get_by_text("حذف این درخواست").click(); page.wait_for_timeout(300)
    page.get_by_role("button", name="حذف", exact=True).last.click(); page.wait_for_timeout(700)
    check("rest request deleted", "m1" not in rb()[0][2], rb()[0])
    page.locator("#restServicesList .service-block", has_text="Gateway").first.locator("summary .row-menu-btn").click(); page.get_by_text("حذف کل سرویس").click(); page.wait_for_timeout(300)
    page.get_by_role("button", name="حذف سرویس", exact=True).last.click(); page.wait_for_timeout(800)
    check("rest whole service deleted", [x[0] for x in rb()]==["مجوزها","Solo"], rb())
    check("no page errors", not errs, errs)
    b.close()
server.shutdown(); print("ALL PASS" if ok else "SOME FAILED")
