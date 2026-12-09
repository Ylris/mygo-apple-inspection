"""Collect the deployed browser's whole-video evidence and evaluate the frozen classifiers at their respective validation-selected thresholds."""
import argparse
import csv
import functools
import json
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from playwright.sync_api import sync_playwright
from export_photo_sensing import Handler, WEB, ROOT

def videos():
    stage=next(ROOT.glob('04-*'))
    for split in ['val','test']:
        for row in csv.DictReader((stage/'results'/f'{split}_per_fruit.csv').open()):
            yield dict(id=row['fruit_id'], split=split, label=int(row['label']), file=stage/row['media'])
    batch=next(ROOT.glob('07-*/新批次数据'))
    for row in csv.DictReader((batch/'交接候选.csv').open()):
        yield dict(id=row['fruit_id'],split='external',label=int(row['label']),file=batch/row['media'])

def collect(output,browser):
    with TemporaryDirectory() as tmp, sync_playwright() as p:
        root=Path(tmp)
        (root/'web').symlink_to(WEB)
        for name in ['vendor','apple.onnx']:(root/name).symlink_to(WEB/name)
        (root/'index.html').write_text('<script src="/vendor/ort.wasm.min.js"></script><script src="/vendor/mp4box.all.min.js"></script>')
        (root/'videos').mkdir()
        rows=list(videos())
        for row in rows:(root/'videos'/f"{row['id']}.mp4").symlink_to(row.pop('file'))
        with ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Handler,directory=root)) as srv:
            Thread(target=srv.serve_forever,daemon=True).start()
            b=p.chromium.launch(executable_path=browser)
            pg=b.new_page();pg.goto(f'http://127.0.0.1:{srv.server_port}')
            for row in rows:
                row.update(pg.evaluate("""async id=>{
                    const {inspectAppearance}=await import('/web/procurement.js');
                    const {suggestRegion,measureRegion}=await import('/web/fruit-region.js');
                    const {loadSensingModel,sizeFromWidth,predictQuality}=await import('/web/sensing-model.js');
                    const url='/videos/'+id+'.mp4',blob=await (await fetch(url)).blob();
                    const v=await inspectAppearance({url,blob,video:true},()=>{});
                    const c=v.representative.canvas,pixels=c.getContext('2d').getImageData(0,0,c.width,c.height);
                    const reg=suggestRegion(pixels),meas=reg && measureRegion(pixels,reg);
                    const m=await loadSensingModel(),tableRisk=meas && predictQuality(m,{
                      size:sizeFromWidth(m,meas.widthFraction).size,...meas,useColor:true
                    }).qualityScore;
                    const {loadQualityModels,scoreQuality}=await import('/web/quality-risk.js');
                    const bundle=await loadQualityModels(),inputs={rot:v.rot,defect:v.defect,tableRisk:tableRisk ?? null,video:true};
                    return {...inputs,frames:v.rows.length,predictions:bundle.models.map(model=>{
                        const risk=scoreQuality(model,inputs);
                        return {model:model.id,risk,cut:model.defaultThreshold,refer:risk>=model.defaultThreshold};
                    })};
                }""",row['id']))
            b.close();srv.shutdown()
    output.write_text(json.dumps(rows,indent=2)+'\n')

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('output',type=Path);ap.add_argument('--browser')
    a=ap.parse_args();collect(a.output,a.browser)
