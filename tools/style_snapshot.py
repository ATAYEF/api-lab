"""Computed-style snapshot of many UI states, to compare two versions of style.css."""
import os, sys, tempfile, threading, json, http.server, hashlib
sys.path.insert(0, "/home/claude/proj/API testing tool")
os.chdir("/home/claude/proj/API testing tool")
os.environ["QUOTABATCH_DATA_DIR"] = tempfile.mkdtemp()
from backend import web_server
from backend.job_state import JobState
from backend import test_namespaced_inputs as t

class Fake(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, body, ctype="text/xml; charset=utf-8"):
        data = body.encode(); self.send_response(200); self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    def do_GET(self):
        host = f"http://127.0.0.1:{self.server.server_address[1]}"
        if "xsd=xsd3" in self.path: return self._send(t.ARRAY_SCHEMA)
        if self.path.startswith("/j"): return self._send(json.dumps({"Data": [{"Id": i, "T": "x"} for i in range(8)]}), "application/json")
        self._send(t.WSDL.replace("https://svc.local/s?xsd=xsd3", f"{host}/s?xsd=xsd3").replace("https://svc.local/s", f"{host}/s"))
    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self._send('<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><GetStuffsResponse xmlns="http://tempuri.org/"><GetStuffsResult><ResultCode>0</ResultCode></GetStuffsResult></GetStuffsResponse></s:Body></s:Envelope>')
fake = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=fake.serve_forever, daemon=True).start()
server = web_server.create_server(JobState(), port=0)
port = server.server_address[1]
threading.Thread(target=server.serve_forever, daemon=True).start()

PROPS = ["display","position","color","background-color","border-top","border-right","border-bottom","border-left","border-radius","padding","margin",
 "font-size","font-weight","font-family","line-height","text-align","width","height","min-width","min-height","max-width","max-height","opacity","overflow",
 "flex-direction","flex-wrap","justify-content","align-items","gap","grid-template-columns","box-shadow","z-index","top","left","right","bottom","cursor","white-space","visibility"]
JS = """(props) => { const out=[]; const walk=(el,path)=>{ const r=el.getBoundingClientRect(); el.style.setProperty('transition','none','important'); el.style.setProperty('animation','none','important'); const s=getComputedStyle(el);
  if (s.display==='none') return; const key=path+'/'+el.tagName+(el.id?'#'+el.id:'')+(typeof el.className==='string'&&el.className?'.'+el.className.split(' ').join('.'):'');
  out.push([key, props.map(p=>s.getPropertyValue(p)).join('|'), Math.round(r.width)+'x'+Math.round(r.height)]);
  [...el.children].forEach((c,i)=>walk(c,key+'['+i+']')); }; walk(document.body,''); return out; }"""

def run(out_path):
    from playwright.sync_api import sync_playwright
    result = {}
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": 1300, "height": 900})
        page.goto(f"http://127.0.0.1:{port}/"); page.wait_for_timeout(900)
        def snap(name):
            page.evaluate("() => document.activeElement && document.activeElement.blur && document.activeElement.blur()")
            result[name] = page.evaluate(JS, PROPS)
        snap("tour-1")
        for i in range(7): page.click("#tourNext"); page.wait_for_timeout(200)
        snap("tour-8")
        page.evaluate("() => { const k=document.getElementById('tourSkip')||document.getElementById('tourClose'); if (k) k.click(); }"); page.wait_for_timeout(300)
        snap("soap-empty")
        page.fill("#endpoint", f"http://127.0.0.1:{fake.server_address[1]}/s"); page.click("#discoverButton"); page.wait_for_timeout(1200)
        page.fill("#methodInput", "GetStuffs"); page.wait_for_timeout(300)
        page.evaluate("() => { const li=document.querySelector('#methodList li'); if (li) { li.dispatchEvent(new MouseEvent('mousedown',{bubbles:true})); li.click(); } }"); page.wait_for_timeout(800)
        snap("soap-params")
        page.evaluate("() => showTab('soap','help')"); page.wait_for_timeout(200); snap("soap-help")
        page.evaluate("() => showTab('soap','params')"); page.locator("#mappingBody textarea").first.fill("111\n222")
        page.click("#manualSubmit"); page.wait_for_timeout(1800); snap("soap-result")
        page.evaluate("() => document.getElementById('aboutDialog').showModal()"); page.wait_for_timeout(300); snap("about")
        page.evaluate("() => document.getElementById('aboutDialog').close()")
        # rest
        page.evaluate("""() => { const t=[...document.querySelectorAll('button,[role=tab]')].find(x=>x.textContent.includes('REST')); if(t) t.click(); }"""); page.wait_for_timeout(300)
        page.fill("#restUrl", f"http://127.0.0.1:{fake.server_address[1]}/j"); snap("rest-request")
        for tabname in ("auth","body","params"): page.evaluate(f"() => showRestTab('{tabname}')"); snap("rest-tab-"+tabname)
        page.evaluate("() => document.getElementById('restSendButton').click()"); page.wait_for_timeout(1500); snap("rest-result")
        box = page.locator("#restResponseBody .code-box").first
        box.locator("button[title*='تمام']").first.click(); page.wait_for_timeout(300); snap("code-fullscreen")
        page.keyboard.press("Escape")
        for step in ("rules","batch"): page.evaluate(f"() => showTab('rest','{step}')"); page.wait_for_timeout(150); snap("rest-"+step)
        page.click("#dashboardNav"); page.wait_for_timeout(600)
        for tabname in ("test","schedule","report","bale"): page.evaluate(f"() => showTab('dash','{tabname}')"); page.wait_for_timeout(250); snap("dash-"+tabname)
        b.close()
    json.dump(result, open(out_path, "w"), ensure_ascii=False)
    print("states:", len(result), "elements:", sum(len(v) for v in result.values()))

if __name__ == "__main__":
    run(sys.argv[1])
