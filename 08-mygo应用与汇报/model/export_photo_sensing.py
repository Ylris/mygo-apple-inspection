"""Extract the auxiliary size/color quality estimate from the deployed JS pipeline."""
import argparse
import csv
import functools
import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from tempfile import TemporaryDirectory
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
WEB = Path(__file__).resolve().parents[1] / 'web'

class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass

def export(output, browser, with_visual=False):
    with (ROOT / '01-数据准备/data/manifest.csv').open() as stream:
        allowed = ('val','test') if with_visual else ('train','val','test')
        paths = [row['path'] for row in csv.DictReader(stream) if row['split'] in allowed]
    with TemporaryDirectory() as tmp, sync_playwright() as p:
        serve = Path(tmp)
        (serve/'web').symlink_to(WEB)
        (serve/'vendor').symlink_to(WEB/'vendor')
        (serve/'apple.onnx').symlink_to(WEB/'apple.onnx')
        (serve/'data').symlink_to(ROOT/'01-数据准备/data')
        (serve/'runner.html').write_text('<!doctype html><title>Photo measurement export</title><script src="/web/vendor/ort.wasm.min.js"></script>')
        with ThreadingHTTPServer(('127.0.0.1',0), functools.partial(Handler,directory=serve)) as server:
            Thread(target=server.serve_forever,daemon=True).start()
            b=p.chromium.launch(executable_path=browser)
            page=b.new_page()
            page.goto(f'http://127.0.0.1:{server.server_port}/runner.html')
            rows=[]
            for i in range(0,len(paths),96):
                rows.extend(page.evaluate("""async ({paths,withVisual}) => {
                    const {scores}=await import('/web/inference.js');
                    const {suggestRegion,measureRegion}=await import('/web/fruit-region.js');
                    const {loadSensingModel,sizeFromWidth,predictQuality}=await import('/web/sensing-model.js');
                    const model=await loadSensingModel();
                    const canvas=document.createElement('canvas');
                    const ctx=canvas.getContext('2d',{willReadFrequently:true});
                    const rows=[];
                    for(const path of paths){
                        const img=new Image(); img.src='/'+path; await img.decode();
                        const scale=Math.min(1,640/Math.max(img.naturalWidth,img.naturalHeight));
                        canvas.width=Math.max(1,Math.round(img.naturalWidth*scale));
                        canvas.height=Math.max(1,Math.round(img.naturalHeight*scale));
                        ctx.fillStyle='white';ctx.fillRect(0,0,canvas.width,canvas.height);
                        ctx.drawImage(img,0,0,canvas.width,canvas.height);
                        const pixels=ctx.getImageData(0,0,canvas.width,canvas.height), region=suggestRegion(pixels);
                        const measured=region && measureRegion(pixels,region);
                        const risk=measured && predictQuality(model,{
                            size:sizeFromWidth(model,measured.widthFraction).size,...measured,useColor:true
                        }).qualityScore;
                        const entry={path,tableRisk:risk ?? null};
                        if (withVisual) Object.assign(entry,await scores(img));
                        rows.push(entry);
                    }
                    return rows;
                }""",{'paths':paths[i:i+96],'withVisual':with_visual}))
            b.close(); server.shutdown()
    output.write_text(json.dumps(rows,separators=(',',':'),allow_nan=False))
    print(f'{len(rows)} images; {sum(r["tableRisk"] is None for r in rows)} without a sensory estimate')

if __name__=='__main__':
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument('output',type=Path)
    args.add_argument('--browser')
    args.add_argument('--with-visual',action='store_true',help='Run both offline visual heads on validation and test photographs')
    options=args.parse_args()
    export(options.output,options.browser,options.with_visual)
