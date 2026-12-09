import {suggestRegion,measureRegion} from './fruit-region.js';
import {inspectAppearance,purchasingVerdict} from './procurement.js';
import {loadSensingModel,sizeFromWidth,predictQuality} from './sensing-model.js';

const markup = `
<div class="intro"><h1>苹果品质检查</h1><p>选择一张照片或一段单果滚动视频。程序检查可见腐烂与缺陷，并结合大小、颜色和甜脆估计给出采购初筛结论。</p></div>
<div class="q-layout">
<section class="media-card q-source" aria-labelledby="q-material"><div class="media-head"><h2 id="q-material">果面取样</h2><div class="controls inputs"><label>上传照片或视频<input id="q-file" type="file" accept="image/*,video/*"></label><label class="camera">拍张照片<input id="q-camera" type="file" accept="image/*" capture="environment"></label></div></div>
<div class="q-stage"><canvas id="q-image" tabindex="0" aria-label="苹果取样框。拖动重画，方向键移动，下方滑块缩放。"></canvas><video id="q-video" playsinline muted controls hidden></video></div>
<div id="q-video-tools" hidden><button id="q-playback" hidden>查看原视频</button><span id="q-representative"></span></div>
<div class="q-edit"><p id="q-roi-note" role="status"></p><div class="q-scale"><label for="q-scale">选框大小</label><input id="q-scale" type="range" min="25" max="155" step="1" value="100"><button id="q-auto">重新识别</button></div></div>
<div class="media-foot"><span id="q-filename">公开样本 · 金冠苹果</span><div class="controls"><button id="q-run">更新判定</button></div></div></section>
<section id="q-result" class="result-card"><h2>采购初筛结论</h2><div id="q-final" class="q-final" role="status" aria-live="polite"><h3 id="q-verdict">等待推断</h3><div id="q-score-line" hidden>表格品质分（Bad） <strong id="q-score"></strong> / 100</div><p id="q-explanation">选择素材后将自动检查。</p></div>
<div id="q-visual" hidden><div class="q-pair"><span>可见腐烂风险</span><b id="q-rot-score"></b></div><div class="q-pair"><span>一般外观缺陷</span><b id="q-defect-score"></b></div><p id="q-visual-rule" class="q-caption"></p></div>
<div class="threshold-control"><div class="threshold-line"><label for="q-threshold">品质 Bad 判定阈值</label><output id="q-cutoff" for="q-threshold">50.0</output><span>分</span><button class="restore" id="q-reset">恢复默认</button></div><input id="q-threshold" type="range" min="0" max="100" step="0.1" value="50"><p class="threshold-hint">此阈值只调节表格品质分的判定。果面异常仍按其独立门槛送检。</p></div></section></div>
<section class="q-samples" aria-label="公开演示样本"><span>点击样本立即判定</span><div id="q-examples"></div></section>
<div class="q-layout q-output" id="q-output" tabindex="-1">
<section class="result-card"><h2>甜度与脆度估计</h2><label class="q-color-option"><input id="q-use-color" type="checkbox" checked> 色度在参考范围内时，用颜色估计甜度</label><div class="q-pair"><span>甜度分 Sweetness</span><strong id="q-sweetness">—</strong></div><div class="q-pair"><span>脆度分 Crunchiness</span><strong id="q-crunchiness">—</strong></div><div class="q-pair"><span>色度估计 SSC</span><strong id="q-ssc">—</strong></div><p class="q-caption" id="q-method">甜度分与脆度分沿用表格量表，可能为负值。SSC 用 °Brix 表示可溶性固形物。</p></section>
<section class="result-card q-readout" aria-labelledby="q-observed"><h2 id="q-observed">大小与颜色</h2><div class="q-pair"><span>果面宽度</span><b id="q-width">—</b></div><div class="q-pair"><span>占画面宽度</span><b id="q-fraction">—</b></div><div class="q-pair"><span>估算大小 Size</span><b id="q-size">—</b></div><div class="q-pair"><span>果面 RGB</span><b><i id="q-swatch"></i><span id="q-rgb">—</span></b></div><div class="q-pair"><span>色度 L* / a* / b*</span><b id="q-lab">—</b></div>
<p class="q-caption">在椭圆内部取色，排除边缘、高光和近黑像素。RGB 中位数按 sRGB、D65 白点换算为 Lab。</p>
<details class="q-calibration"><summary>固定机位标定 · 课堂假设</summary><p id="q-cal-note"></p><div class="q-anchors"><label>小果占宽 %<input id="q-low" type="number" value="35" min="1" max="99" step="1"></label><label>大果占宽 %<input id="q-high" type="number" value="75" min="2" max="100" step="1"></label><button id="q-default-cal">恢复标定</button></div></details>
<p id="q-cal-warning" class="q-caption" role="status"></p></section></div>
<section id="q-evidence" class="result-card" hidden><h2>视频的外观证据</h2><p class="q-caption">全片均分 8 段，每段选一帧清晰且有变化的画面。未入镜或出现在抽帧间隙的伤斑仍可能漏检。</p><div class="q-evidence-pics"><figure><img id="q-rot-photo" alt="腐烂分数最高的视角"><figcaption id="q-rot-time"></figcaption></figure><figure><img id="q-defect-photo" alt="一般缺陷分数最高的视角"><figcaption id="q-defect-time"></figcaption></figure></div>
<details><summary>查看 8 个视角的两项分数</summary><table class="frame-table"><thead><tr><th>视角</th><th>时间</th><th>腐烂风险</th><th>一般外观缺陷</th></tr></thead><tbody id="q-frame-scores"></tbody></table></details></section>
<details class="q-eval"><summary>表格基线复核 · 800 条留出记录</summary><div class="q-eval-grid"><div><p>用表格 Size 估计甜度和脆度，再由二次逻辑回归判定质量。AUC <b id="q-auc">—</b>。图中圆点随上方品质阈值移动。</p><canvas id="q-roc" width="500" height="300" aria-label="表格大小模型的 ROC 和当前工作点"></canvas></div><div><table class="confusion"><caption>以表格 Bad 为正类</caption><thead><tr><th>表格标签</th><th>判为差</th><th>判为好</th></tr></thead><tbody><tr><th>Bad</th><td>TP <b id="q-tp"></b></td><td>FN <b id="q-fn"></b></td></tr><tr><th>Good</th><td>FP <b id="q-fp"></b></td><td>TN <b id="q-tn"></b></td></tr></tbody></table><p id="q-rates"></p><p class="q-caption">这批记录有表格标签。照片尺寸换算和颜色参与甜度估计的结果，仍需同批实物的实测品质验证。</p><p class="q-caption" id="q-reference"></p></div></div></details>
`;

export async function mountQuality(container) {
  container.innerHTML = markup;
  const el = name => container.querySelector('#q-'+name);
  const canvas=el('image'), video=el('video'), ctx=canvas.getContext('2d');
  const source=document.createElement('canvas'), raw=source.getContext('2d',{willReadFrequently:true});
  let model, rules, active, pixels, region, base, measured, sizeFit, latest;
  let sourceWidth=0, fileURL=null, drag=null, threshold=.5, curve=[];
  const set=(key,val)=>{el(key).textContent=val;};
  function clearResult() {
    latest=null;
    for(const key of ['sweetness','crunchiness','ssc']) set(key,'—');
    el('score-line').hidden=true;el('result').removeAttribute('data-state');
    set('score','');
    set('verdict','等待判定');set('explanation','选择素材后将自动检查。');
    set('method','甜度分与脆度分沿用表格量表，可能为负值。SSC 用 °Brix 表示可溶性固形物。');
  }
  function clearMeasurements() {
    measured=null;sizeFit=null;el('run').disabled=true;
    for(const key of ['width','fraction','size','rgb','lab']) set(key,'—');
    el('swatch').style.background='transparent';set('cal-warning','');
    clearResult();
  }
  function draw() {
    ctx.clearRect(0,0,canvas.width,canvas.height);ctx.drawImage(source,0,0);
    const {x,y,rx,ry}=region, w=canvas.width,h=canvas.height;
    ctx.beginPath();ctx.ellipse(x*w,y*h,rx*w,ry*h,0,0,2*Math.PI);
    ctx.lineWidth=Math.max(3,w/120);ctx.strokeStyle='#ffffff';ctx.stroke();
    ctx.lineWidth=Math.max(1.5,w/230);ctx.strokeStyle='#6941a5';ctx.stroke();
  }
  function updateMeasurements() {
    clearMeasurements();
    if(!pixels)return;
    draw();
    measured=measureRegion(pixels,region);
    if (!measured) {set('cal-warning','选框内可用果面像素过少，请重新拖框。');displayQuality();return;}
    const {widthFraction,rgb,L,a,b}=measured;
    set('width',Math.round(sourceWidth*widthFraction)+' px');set('fraction',(widthFraction*100).toFixed(1)+'%');
    set('rgb',rgb.join(' / '));el('swatch').style.background='rgb('+rgb.join(',')+')';
    set('lab',[L,a,b].map(v=>v.toFixed(1)).join(' / '));
    if (!model) return;
    try {
      sizeFit=sizeFromWidth(model,widthFraction,{low:el('low').valueAsNumber/100,high:el('high').valueAsNumber/100});
      set('size',sizeFit.size.toFixed(2));
      set('cal-warning',sizeFit.outsideTraining?'Size 超出训练范围，本次为外推估计。':sizeFit.extrapolated?'果面占宽超出两个标定点，本次按线性关系外推。':'占宽比按课堂标定换算；拍摄距离改变会影响 Size。');
      el('run').disabled=false;
      calculate();
    } catch {set('cal-warning','请设置两个有效占宽比例，小果须小于大果，范围为 1%–100%。');displayQuality();}
  }
  function resetRegion() {
    if(!pixels) return;
    const draft=suggestRegion(pixels);region=draft.region;base={...region};el('scale').value=100;
    set('roi-note',draft.automatic?'已初选果面。请核对紫色椭圆，拖动可重新框选。':'未可靠识别轮廓。请在图上从一角拖向另一角，框住整颗苹果。');
    updateMeasurements();
  }
  function setFrame(media,originalWidth) {
    const w=media.naturalWidth||media.videoWidth||media.width,h=media.naturalHeight||media.videoHeight||media.height;
    if(!w||!h) throw Error('请等待视频画面加载后再取帧。');
    const ratio=Math.min(1,640/Math.max(w,h));
    canvas.width=source.width=Math.max(1,Math.round(w*ratio));canvas.height=source.height=Math.max(1,Math.round(h*ratio));
    sourceWidth=originalWidth||w;raw.fillStyle='white';raw.fillRect(0,0,source.width,source.height);raw.drawImage(media,0,0,source.width,source.height);
    pixels=raw.getImageData(0,0,source.width,source.height);video.hidden=true;canvas.hidden=false;
    el('scale').disabled=false;el('auto').disabled=false;resetRegion();
  }
  const coord=e=>{const r=canvas.getBoundingClientRect();return {x:Math.max(0,Math.min(1,(e.clientX-r.left)/r.width)),y:Math.max(0,Math.min(1,(e.clientY-r.top)/r.height))};};
  canvas.addEventListener('pointerdown',e=>{
    if(!pixels||e.button!==0)return;
    drag=coord(e);canvas.setPointerCapture(e.pointerId);
  });
  canvas.addEventListener('pointermove',e=>{
    if(!drag)return;
    const current=coord(e), dx=Math.abs(current.x-drag.x),dy=Math.abs(current.y-drag.y);
    if(dx<.035||dy<.035)return;
    region={x:(current.x+drag.x)/2,y:(current.y+drag.y)/2,rx:dx/2,ry:dy/2};
    base={...region};el('scale').value=100;updateMeasurements();
  });
  for(const event of ['pointerup','pointercancel','lostpointercapture'])canvas.addEventListener(event,()=>{drag=null;});
  canvas.addEventListener('keydown',e=>{
    if(!pixels)return;
    const moves={ArrowLeft:[-.01,0],ArrowRight:[.01,0],ArrowUp:[0,-.01],ArrowDown:[0,.01]};
    if(!moves[e.key])return;
    e.preventDefault();const [dx,dy]=moves[e.key];
    region.x=Math.min(1-region.rx,Math.max(region.rx,region.x+dx));region.y=Math.min(1-region.ry,Math.max(region.ry,region.y+dy));
    base={...region};el('scale').value=100;updateMeasurements();
  });
  el('scale').addEventListener('input',()=>{
    if(!pixels)return;
    const factor=el('scale').valueAsNumber/100;
    region={...base,rx:Math.min(base.x,1-base.x,base.rx*factor),ry:Math.min(base.y,1-base.y,base.ry*factor)};
    updateMeasurements();
  });
  el('auto').onclick=resetRegion;
  for(const id of ['low','high'])el(id).oninput=updateMeasurements;
  el('default-cal').onclick=()=>{el('low').value=model.calibration.widthLow*100;el('high').value=model.calibration.widthHigh*100;updateMeasurements();};
  function clearEvidence() {
    el('visual').hidden=true;el('evidence').hidden=true;el('frame-scores').replaceChildren();
    for (const key of ['rot-score','defect-score','rot-time','defect-time','representative'])set(key,'');
    for (const key of ['rot-photo','defect-photo'])el(key).removeAttribute('src');
    el('playback').hidden=true;el('playback').textContent='查看原视频';
  }
  function showEvidence(item) {
    const v=item.visual;
    set('rot-score',(v.rot*100).toFixed(2)+' / 100');set('defect-score',(v.defect*100).toFixed(2)+' / 100');
    set('visual-rule','腐烂门槛 '+(rules.rot*100).toFixed(1)+' 分，一般缺陷门槛 '+(100*(item.video?rules.videoDefect:rules.photoDefect)).toFixed(1)+' 分。'
      +(item.video?'取八帧最高分；视频腐烂门槛沿用照片验证值。':'两项均从上传照片实际计算。'));
    el('visual').hidden=false;
    if(!item.video)return;
    el('rot-photo').src=v.peakImage;el('defect-photo').src=v.peakDefectImage;
    set('rot-time','腐烂最高分 '+(v.rot*100).toFixed(2)+' / 100，位于 '+v.rotTime.toFixed(2)+' 秒');
    set('defect-time','缺陷最高分 '+(v.defect*100).toFixed(2)+' / 100，位于 '+v.defectTime.toFixed(2)+' 秒');
    el('frame-scores').replaceChildren(...v.rows.map((r,i)=>{
      const tr=document.createElement('tr');
      for(const text of [i+1,r.seconds.toFixed(2)+' 秒',(100*r.rot).toFixed(2),(100*r.defect).toFixed(2)])tr.insertCell().textContent=text;
      return tr;
    }));
    el('evidence').hidden=false;
  }
  async function choose(url,name,isVideo=false,file) {
    if(active)active.cancelled=true;
    const item={video:isVideo,progress:'正在加载素材…',visual:null,blob:file,url};
    active=item;drag=null;
    if(fileURL) { URL.revokeObjectURL(fileURL);fileURL=null; }
    video.pause();video.removeAttribute('src');video.load();pixels=null;clearMeasurements();clearEvidence();
    canvas.hidden=true;video.hidden=true;el('video-tools').hidden=!isVideo;
    el('scale').disabled=true;el('auto').disabled=true;set('filename',name);el('filename').title=name;
    set('roi-note','正在读取素材…');displayQuality();
    try {
      // Model and rule data are shared; selecting a different source invalidates this run.
      await ready;
      if(item!==active)return;
      if(isVideo && !file){
        const response=await fetch(url);if(!response.ok)throw Error('无法打开该视频。');file=await response.blob();
      }
      if(item!==active)return;
      if(file){fileURL=URL.createObjectURL(file);item.blob=file;item.url=fileURL;}
      if(isVideo){
        video.hidden=false;video.src=item.url;
        set('roi-note','正在检查全片，系统会自动选择甜脆取样画面。');
      } else {
        const img=new Image();img.src=item.url;await img.decode();
        if(item!==active)return;
        item.photo=img;setFrame(img);
      }
      item.visual=await inspectAppearance(item,n=>{
        if(item!==active)throw Error('素材已更换。');
        item.progress='正在分析全片第 '+n+' / 8 个视角。';displayQuality();
      });
      if(item!==active)return;
      if(isVideo){
        const view=item.visual.representative;setFrame(view.canvas,view.width);video.pause();
        set('representative','甜脆取样取全片第 5 段的清晰帧，位于 '+view.seconds.toFixed(2)+' 秒。');
        el('playback').hidden=false;
      }
      showEvidence(item);displayQuality();
    } catch(error) {
      if(item!==active)return;
      item.error=isVideo?'整段未获得完整的 8 个有效视角。请核对素材，重新拍摄清晰、持续滚动的单果短片。':'无法确认果面外观。请检查图片或重新拍摄后复检。';
      item.error += ' '+(error.message||'');
      set('roi-note',item.error);displayQuality();
    }
  }
  el('playback').onclick=()=>{
    const show=video.hidden;
    video.hidden=!show;canvas.hidden=show;if(!show)video.pause();
    el('playback').textContent=show?'返回自动取样画面':'查看原视频';
  };
  for(const id of ['file','camera'])el(id).onchange=e=>{
    const file=e.target.files[0];e.target.value='';if(!file)return;
    choose(null,file.name,file.type.startsWith('video/')||/\.(mp4|m4v|mov|webm)$/i.test(file.name),file);
  };
  const examples=[
    ['fresh','正常红苹果'],['golden','金冠苹果'],['rot','腐烂照片'],['bruise','碰伤照片'],['scab','疮痂照片'],
    ['healthy-turn','正常外观转动',true],['damaged-turn','局部损伤多视角',true],['rolling','Apple 10 转动',true]
  ];
  for(const [key,label,isVideo=false] of examples) {
    const button=document.createElement('button');
    button.type='button';button.dataset.qExample=key;
    const thumb=document.createElement('img');thumb.src='examples/'+key+'.jpg';thumb.alt='';
    button.append(thumb,document.createTextNode(label));
    button.onclick=()=>choose('examples/'+key+(isVideo?'.mp4':'.jpg'),'公开样本 · '+label,isVideo);
    el('examples').append(button);
  }
  function displayQuality() {
    if(!active || !rules)return;
    const verdict=purchasingVerdict(active,latest,threshold,rules);
    el('result').dataset.state=verdict.state;
    set('verdict',verdict.title);set('explanation',verdict.reason);
    el('score-line').hidden=!latest;
    if(latest)set('score',(latest.qualityScore*100).toFixed(2));
  }
  function calculate() {
    if(!model||!measured||!sizeFit)return;
    latest=predictQuality(model,{size:sizeFit.size,...measured,useColor:el('use-color').checked});
    set('sweetness',latest.sweetness.toFixed(2)+' 分');set('crunchiness',latest.crunchiness.toFixed(2)+' 分');
    set('ssc',latest.ssc===null?'色度超出参考范围':latest.ssc.toFixed(2)+' °Brix');
    set('method',latest.usedColor?'本次采用颜色估 SSC，再按两个数据集的分位数换算甜度分；脆度由大小估计。此跨库换算为课堂假设，仍待同果验证。':latest.reason==='size_only'?'本次仅用大小估计甜度和脆度，两项沿用表格量表，可为负值。有效范围内的 SSC 仍单列供对照。':'本次色度落在参考品种的实测范围外，甜度、脆度均由大小估计。两项沿用表格量表，可为负值。');
    displayQuality();
  }
  el('use-color').onchange=()=>{if(latest)calculate();};
  el('run').onclick=()=>{
    calculate();
    if(matchMedia('(max-width:700px)').matches){el('result').setAttribute('tabindex','-1');el('result').focus({preventScroll:true});el('result').scrollIntoView({block:'start'});}
  };
  function updateEval() {
    if(!model)return;
    let tp=0,fp=0,fn=0,tn=0;
    for(const r of model.holdout){if(r.label){if(r.score>=threshold)tp++;else fn++;}else if(r.score>=threshold)fp++;else tn++;}
    for(const [k,v] of Object.entries({tp,fp,fn,tn}))set(k,String(v));
    const tpr=tp/(tp+fn),fpr=fp/(fp+tn);
    set('rates','Bad 检出率 '+(100*tpr).toFixed(1)+'%　Good 误报率 '+(100*fpr).toFixed(1)+'%');
    const c=el('roc').getContext('2d'),X=x=>61+x*410,Y=y=>247-y*220;
    c.clearRect(0,0,500,300);c.font='15px "Microsoft YaHei", sans-serif';c.fillStyle='#534b5f';c.lineWidth=1;
    for(const t of [0,.25,.5,.75,1]){c.strokeStyle='#ded7e8';c.beginPath();c.moveTo(X(t),Y(0));c.lineTo(X(t),Y(1));c.moveTo(X(0),Y(t));c.lineTo(X(1),Y(t));c.stroke();c.textAlign='right';c.fillText(t,X(0)-5,Y(t)+5);c.textAlign='center';c.fillText(t,X(t),Y(0)+18);}
    c.setLineDash([5,5]);c.strokeStyle='#8a8294';c.beginPath();c.moveTo(X(0),Y(0));c.lineTo(X(1),Y(1));c.stroke();c.setLineDash([]);
    c.beginPath();c.lineWidth=3;c.strokeStyle='#6941a5';curve.forEach(([f,t],n)=>n?c.lineTo(X(f),Y(t)):c.moveTo(X(f),Y(t)));c.stroke();
    c.beginPath();c.fillStyle='#a7412c';c.arc(X(fpr),Y(tpr),5,0,2*Math.PI);c.fill();
    c.fillStyle='#352046';c.fillText('Good 误报率',270,289);c.save();c.translate(14,145);c.rotate(-Math.PI/2);c.fillText('Bad 检出率',0,0);c.restore();
  }
  function setCutoff(value){threshold=value/100;el('threshold').value=value;set('cutoff',value.toFixed(1));displayQuality();updateEval();}
  el('threshold').oninput=()=>setCutoff(el('threshold').valueAsNumber);el('reset').onclick=()=>setCutoff(50);
  el('run').disabled=true;el('default-cal').disabled=true;
  const ready=Promise.all([loadSensingModel(),fetch('rules.json').then(r=>r.json())]).then(([m,r])=>{model=m;rules=r;});
  try {
    await ready;el('default-cal').disabled=false;
    const {calibration,evaluation,reference}=model;
    set('cal-note','课堂示例将小果占宽对应训练集第10百分位 Size '+calibration.sizeP10.toFixed(2)+'，大果占宽对应第90百分位 '+calibration.sizeP90.toFixed(2)+'。需要固定距离、焦距和构图。');
    set('reference','130 颗 Venus Golden 苹果的仪器色度估 SSC，折外 MAE 为 '+evaluation.sscOofMae.toFixed(3)+' °Brix。参考果 '+reference.id+' 实测 '+reference.ssc.toFixed(2)+' °Brix，折外预测 '+reference.oofSsc.toFixed(2)+' °Brix。');
    set('auc',evaluation.tableAuc.toFixed(3));
    const sorted=[...model.holdout].sort((a,b)=>b.score-a.score),positives=sorted.reduce((n,r)=>n+r.label,0);let tp=0,fp=0;
    curve=[[0,0]];sorted.forEach((r,i)=>{r.label?tp++:fp++;if(i===sorted.length-1||r.score!==sorted[i+1].score)curve.push([fp/(sorted.length-positives),tp/positives]);});
    updateEval();if(!active)await choose('examples/golden.jpg','公开样本 · 金冠苹果');
  } catch {set('cal-warning','品质模型未载入，请重新打开应用。');}
}
