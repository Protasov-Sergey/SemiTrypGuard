"""Actual Chromium component test against real annotation exports (not full Streamlit)."""
import argparse,json,zipfile,threading, tempfile, shutil,struct
from pathlib import Path
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from functools import partial
from stage63_evidence import Evidence, LEVELS
from stage63_visual import matrix_svg,network_svg,landscape_svg
from playwright.sync_api import sync_playwright

def run(annotation,out,chromium=None):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(annotation) as z:d=Evidence(*[json.loads(z.read(n+'.json')) for n in ('sites','cleavage_candidates')])
    cs,ps,rows=d.matrix(LEVELS[0]);rock=next(s for s in d.sites.values() if s['accession']=='sp|Q13464|ROCK1_HUMAN' and s['bond0']==1113)
    figs={'matrix':matrix_svg(d,cs,ps,rows),'overview':network_svg(d,d.network(LEVELS[0],'Overview'),'Overview'),'focused':network_svg(d,d.network(LEVELS[0],'Focused',('code','C14.003')),'Focused'),'landscape':landscape_svg(d,[rock],rock,rock['site_id'])}
    c2,p2,r2=d.matrix(LEVELS[2],20,30);figs['extended']=matrix_svg(d,c2,p2,r2)
    result=[]
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);shutil.copy(Path(__file__).parent/'stage63_component/index.html',root/'component.html')
        (root/'index.html').write_text("""<!doctype html><meta charset=utf-8><style>body{margin:0;font:14px Arial;background:#f7f5f2}header{height:60px;background:#65516f;color:white;padding:12px;box-sizing:border-box}main{margin:10px 24px 0 265px;}iframe{width:100%;border:0}</style><header>SemiTrypGuard · component test harness (not application)</header><main><iframe src="component.html" id="f" sandbox="allow-scripts allow-same-origin allow-downloads"></iframe></main><script>window.events=[];window.addEventListener('message',e=>{window.events.push(e.data);if(e.data.type==='streamlit:setFrameHeight')f.style.height=e.data.height+'px'});window.draw=(svg,scope,show=true)=>f.contentWindow.postMessage({type:'streamlit:render',args:{svg,scope,show,filename:scope}},'*')</script>""",encoding='utf-8')
        server=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=td));threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=chromium,args=['--no-sandbox'],headless=True)
                page=browser.new_page(accept_downloads=True);errors=[];page.on('pageerror',lambda exc:errors.append(str(exc)))
                page.goto(f'http://127.0.0.1:{server.server_port}/');page.wait_for_function("events.some(x=>x.type==='streamlit:componentReady')")
                frame=page.frame_locator('#f')
                for width,height in [(1280,720),(1366,768),(1440,900),(1920,1080)]:
                    page.set_viewport_size({'width':width,'height':height})
                    for key,svg in figs.items():
                        scope=f'{key}_{width}';page.evaluate('([s,k])=>draw(s,k)',[svg,scope])
                        frame.locator('svg').wait_for()
                        page.wait_for_timeout(120)
                        dims=frame.locator('#view').evaluate('(el)=>({client:el.clientWidth,scroll:el.scrollWidth,height:el.clientHeight})')
                        assert dims['scroll']<=dims['client']+1,(key,width,dims)
                        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(key,width)
                        # Actual element activation through keyboard; matrix and node/edge targets all expose native IDs.
                        hit=frame.locator('[data-select]').first
                        expected=json.loads(hit.get_attribute('data-select'))
                        hit.focus();hit.press('Enter')
                        page.wait_for_function("k=>events.some(x=>x.type==='streamlit:setComponentValue'&&x.value.scope===k)",arg=scope)
                        observed=page.evaluate("k=>events.filter(x=>x.type==='streamlit:setComponentValue'&&x.value.scope===k).at(-1).value.selection",scope)
                        assert observed==expected
                        if width==1440:
                            page.locator('#f').screenshot(path=str(out/f'{key}_{width}.png'))
                        result.append({'viewport':[width,height],'figure':key,'status':'PASS','scroll':dims,'selection':expected})
                # Mouse interaction on matrix cell, rerender, no stale submission.
                page.evaluate('s=>draw(s,"click_matrix")',figs['matrix']);frame.locator('[data-select]').first.click()
                page.wait_for_function("events.some(x=>x.type==='streamlit:setComponentValue'&&x.value.scope==='click_matrix')")
                count=page.evaluate("events.filter(x=>x.type==='streamlit:setComponentValue').length")
                page.evaluate('s=>draw(s,"new_filter")',figs['extended']);page.wait_for_timeout(200)
                assert page.evaluate("events.filter(x=>x.type==='streamlit:setComponentValue').length")==count
                frame.get_by_role('button',name='Expand figure').click();frame.get_by_role('button',name='Fit figure').click()
                for key in ('matrix','focused','landscape'):
                    page.evaluate('([s,k])=>draw(s,k)',[figs[key],key])
                    with page.expect_download() as dl:frame.get_by_role('button',name='Download PNG (300 dpi)').click()
                    png=out/(key+'_300dpi.png');dl.value.save_as(png)
                    raw=png.read_bytes();assert raw[:8]==b'\x89PNG\r\n\x1a\n'
                    ix=raw.index(b'pHYs');a,b,unit=struct.unpack('>IIB',raw[ix+4:ix+13]);assert (a,b,unit)==(11811,11811,1)
                    result.append({'figure':key,'status':'PASS','png_pixels':struct.unpack('>II',raw[16:24]),'pixels_per_metre':[a,b],'unit':unit})
                assert not errors,errors
                browser.close()
        finally:server.shutdown()
    (out/'component_browser_report.json').write_text(json.dumps({'scope':'Chromium iframe with Streamlit protocol harness; not full integrated app or Windows','checks':result,'status':'PASS_COMPONENT_BROWSER','count':len(result)},indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--annotation',required=True);p.add_argument('--out',required=True);p.add_argument('--chromium');a=p.parse_args();run(a.annotation,a.out,a.chromium)
