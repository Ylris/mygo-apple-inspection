import {suggestRegion,measureRegion} from './fruit-region.js';
import {inspectAppearance,purchasingVerdict} from './procurement.js';
import {scoreQuality} from './quality-risk.js';
import {loadSettings,observeSettings,setSettings} from './quality-settings.js';
import {loadSensingModel,sizeFromWidth,predictQuality} from './sensing-model.js';

const markup = `
<div class="intro"><h1>苹果品质检查</h1><p>选择一张照片或一段单果滚动视频。用当前选定的模型计算一个品质风险分，和两页共用的阈值比较，给出单果采购结论。</p></div>
<div class="q-layout q-intake">
<section class="media-card q-source" aria-labelledby="q-material"><div class="media-head"><h2 id="q-material">果面取样</h2><div class="controls inputs"><label>上传照片或视频<input id="q-file" type="file" accept="image/*,video/*"></label><label class="camera">拍张照片<input id="q-camera" type="file" accept="image/*" capture="environment"></label></div></div>
<div class="q-stage"><canvas id="q-image" role="img" aria-label="当前苹果照片或自动取样的视频画面"></canvas><video id="q-video" playsinline muted controls hidden></video></div>
<div id="q-video-tools" hidden><button id="q-playback" hidden>查看原视频</button><span id="q-representative"></span></div>
<div class="media-foot"><span id="q-filename"></span></div></section>
<section id="q-result" class="result-card"><h2>采购初筛结论</h2>
<div id="q-final" class="q-final" role="status" aria-live="polite"><h3 id="q-verdict">等待判定</h3><div id="q-score-line" hidden><span>品质风险</span><div><strong id="q-score"></strong><small> / 100</small></div><span>送检阈值 <b id="q-decision-cut">—</b> 分</span></div><p id="q-explanation">选择素材后将自动检查。</p></div>
<div class="q-policy"><label for="q-model">当前品质模型</label><select id="q-model"></select>
<div class="threshold-control"><div class="threshold-line"><label for="q-threshold">送检阈值</label><output id="q-cutoff" for="q-threshold">—</output><span>分</span><button class="restore" id="q-reset">恢复默认</button></div><input id="q-threshold" type="range" min="0" max="100" step="any" value="50"><p class="threshold-hint">切换模型会重算品质风险。调整阈值会立即更新送检判定。</p></div>
<div class="q-refresh-row"><button type="button" id="q-refresh" disabled>重新检测当前苹果</button><span id="q-refresh-status" role="status"></span></div></div>
<div class="q-sensory"><h3>辅助估计</h3><div class="q-pair"><span>估计甜度分</span><strong id="q-sweetness">—</strong></div><div class="q-pair"><span>估计脆度分</span><strong id="q-crunchiness">—</strong></div><p class="q-caption">两项沿用原表量表，分值可以为负。</p></div>
<div id="q-visual" hidden><details><summary>查看视觉证据</summary><div class="q-pair"><span>腐烂迹象</span><b id="q-rot-score"></b></div><div class="q-pair"><span>一般外观缺陷</span><b id="q-defect-score"></b></div><p id="q-visual-rule" class="q-caption"></p></details></div></section>
<section class="q-samples" aria-label="公开演示样本"><span>点击样本立即判定</span><div id="q-examples"></div></section></div>
<div class="q-layout q-output" id="q-output" tabindex="-1">
<section class="result-card"><h2>辅助估计 · 甜度与脆度</h2><div class="q-pair"><span>表格模型 Bad 分</span><b id="q-table-score">—</b></div><p class="q-caption">表格模型分作为融合模型的一个输入。甜度、脆度沿用原表量表。</p><label class="q-color-option"><input id="q-use-color" type="checkbox" checked> 色度在参考范围内时，用颜色估计甜度</label><div class="q-pair"><span>色度估计 SSC</span><strong id="q-ssc">—</strong></div><p class="q-caption" id="q-method">甜度分与脆度分沿用表格量表，可能为负值。SSC 用 °Brix 表示可溶性固形物。</p></section>
<section class="result-card q-readout" aria-labelledby="q-observed"><h2 id="q-observed">大小与颜色</h2><div class="q-pair"><span>果面宽度</span><b id="q-width">—</b></div><div class="q-pair"><span>占画面宽度</span><b id="q-fraction">—</b></div><div class="q-pair"><span>估算大小 Size</span><b id="q-size">—</b></div><div class="q-pair"><span>果面 RGB</span><b><i id="q-swatch"></i><span id="q-rgb">—</span></b></div><div class="q-pair"><span>色度 L* / a* / b*</span><b id="q-lab">—</b></div>
<p class="q-caption">在自动识别的果面内取色，排除边缘、高光和近黑像素。RGB 中位数按 sRGB、D65 白点换算为 Lab。</p>
<details class="q-calibration"><summary>固定机位标定 · 课堂假设</summary><p id="q-cal-note"></p><div class="q-anchors"><label>小果占宽 %<input id="q-low" type="number" value="35" min="1" max="99" step="1"></label><label>大果占宽 %<input id="q-high" type="number" value="75" min="2" max="100" step="1"></label><button id="q-default-cal">恢复标定</button></div></details>
<p id="q-cal-warning" class="q-caption" role="status"></p></section></div>
<section id="q-evidence" class="result-card" hidden><h2>视频的外观证据</h2><p class="q-caption">全片均分 8 段，每段选一帧清晰且有变化的画面。未入镜或出现在抽帧间隙的伤斑仍可能漏检。</p><div class="q-evidence-pics"><figure><img id="q-rot-photo" alt="腐烂分数最高的视角"><figcaption id="q-rot-time"></figcaption></figure><figure><img id="q-defect-photo" alt="一般缺陷分数最高的视角"><figcaption id="q-defect-time"></figcaption></figure></div>
<details><summary>查看 8 个视角的两项分数</summary><table class="frame-table"><thead><tr><th>视角</th><th>时间</th><th>腐烂风险</th><th>一般外观缺陷</th></tr></thead><tbody id="q-frame-scores"></tbody></table></details></section>
<p class="q-caption" id="q-reference"></p>
`;

export async function mountQuality(container) {
  container.innerHTML = markup;
  const el = name => container.querySelector('#q-'+name);
  const canvas=el('image'), video=el('video');
  const ctx=canvas.getContext('2d',{willReadFrequently:true});
  let model, policyModel, policyModels, rules, active, measured, sizeFit, latest;
  let sourceWidth=0, fileURL=null, threshold=50;
  const set=(key,val)=>{el(key).textContent=val;};
  function clearResult() {
    latest=null;
    for(const key of ['sweetness','crunchiness','ssc','table-score']) set(key,'—');
    el('score-line').hidden=true;el('result').removeAttribute('data-state');
    set('score','');
    set('verdict','等待判定');set('explanation','选择素材后将自动检查。');
    set('method','甜度分与脆度分沿用表格量表，可能为负值。SSC 用 °Brix 表示可溶性固形物。');
  }
  function clearMeasurements() {
    sizeFit=null;
    for(const key of ['width','fraction','size','rgb','lab']) set(key,'—');
    el('swatch').style.background='transparent';set('cal-warning','');
    clearResult();
  }
  function updateMeasurements() {
    clearMeasurements();
    if (!measured) {
      set('cal-warning','未能提取大小及颜色，辅助甜脆估计缺失。若画面清晰，品质模型会用视觉证据和缺失标记继续计算。');
      displayQuality();
      return;
    }
    const {widthFraction,rgb,L,a,b}=measured;
    set('width',Math.round(sourceWidth*widthFraction)+' px');set('fraction',(widthFraction*100).toFixed(1)+'%');
    set('rgb',rgb.join(' / '));el('swatch').style.background='rgb('+rgb.join(',')+')';
    set('lab',[L,a,b].map(v=>v.toFixed(1)).join(' / '));
    if (!model) return;
    try {
      sizeFit=sizeFromWidth(model,widthFraction,{low:el('low').valueAsNumber/100,high:el('high').valueAsNumber/100});
      set('size',sizeFit.size.toFixed(2));
      set('cal-warning',sizeFit.outsideTraining?'Size 超出训练范围，本次为外推估计。':sizeFit.extrapolated?'果面占宽超出两个标定点，本次按线性关系外推。':'占宽比按课堂标定换算；拍摄距离改变会影响 Size。');
      calculate();
    } catch {set('cal-warning','请设置两个有效占宽比例，小果须小于大果，范围为 1%–100%。');displayQuality();}
  }
  // The auxiliary contour may be unavailable on textured images with usable visual evidence.
  function hasImageDetail({data,width,height}) {
    const n=width*height;
    if(n<64)return false;
    const stride=Math.max(1,Math.floor(n/16384));
    const sum=[0,0,0], squared=[0,0,0];
    let count=0;
    for(let i=0;i<n;i+=stride){
      for(let c=0;c<3;c++){const v=data[4*i+c];sum[c]+=v;squared[c]+=v*v;}
      count++;
    }
    return squared.some((v,c)=>v/count-(sum[c]/count)**2>=16);
  }
  function setFrame(media,originalWidth) {
    const w=media.naturalWidth||media.videoWidth||media.width,h=media.naturalHeight||media.videoHeight||media.height;
    if(!w||!h) throw Error('无法读取画面尺寸。');
    const ratio=Math.min(1,640/Math.max(w,h));
    canvas.width=Math.max(1,Math.round(w*ratio));
    canvas.height=Math.max(1,Math.round(h*ratio));
    sourceWidth=originalWidth||w;
    ctx.fillStyle='white';
    ctx.fillRect(0,0,canvas.width,canvas.height);
    ctx.drawImage(media,0,0,canvas.width,canvas.height);
    const pixels=ctx.getImageData(0,0,canvas.width,canvas.height);
    const region=suggestRegion(pixels);
    measured=region ? measureRegion(pixels,region) : null;
    video.hidden=true;
    canvas.hidden=false;
    updateMeasurements();
    return hasImageDetail(pixels);
  }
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
    set('visual-rule',item.video?'八个有效视角分别取最高腐烂分和一般缺陷分，再计算整段的品质风险。':'两项视觉分来自这张照片，均为品质模型的输入。');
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
  async function choose(source, refreshing = false) {
    const {url, name, isVideo = false, file, exampleKey} = source;
    if(active)active.cancelled=true;
    const item={video:isVideo,progress:'正在加载素材…',visual:null,source,blob:file,url};
    active=item;
    el('refresh').disabled=true;
    set('refresh-status', refreshing ? '正在重新检测…' : '');
    for(const button of el('examples').children)button.setAttribute('aria-pressed',String(button.dataset.qExample===exampleKey));
    if(fileURL) { URL.revokeObjectURL(fileURL);fileURL=null; }
    video.pause();video.removeAttribute('src');video.load();measured=null;clearMeasurements();clearEvidence();
    canvas.hidden=true;video.hidden=true;el('video-tools').hidden=!isVideo;
    set('filename',name);el('filename').title=name;
    displayQuality();
    try {
      // Model and rule data are shared; selecting a different source invalidates this run.
      await ready;
      if(item!==active)return;
      if(isVideo && !file){
        const response=await fetch(url);if(!response.ok)throw Error('无法打开该视频。');item.blob=await response.blob();
      }
      if(item!==active)return;
      if(item.blob){fileURL=URL.createObjectURL(item.blob);item.url=fileURL;}
      if(isVideo){
        video.hidden=false;video.src=item.url;
      } else {
        const img=new Image();img.src=item.url;await img.decode();
        if(item!==active)return;
        item.photo=img;item.hasDetail=setFrame(img);
        if(!item.hasDetail)throw Error('画面接近纯色或过小，缺少可分析纹理。');
      }
      item.visual=await inspectAppearance(item,n=>{
        if(item!==active)throw Error('素材已更换。');
        item.progress='正在分析全片第 '+n+' / 8 个视角。';displayQuality();
      });
      if(item!==active)return;
      if(isVideo){
        const view=item.visual.representative;item.hasDetail=setFrame(view.canvas,view.width);video.pause();
        if(!item.hasDetail)throw Error('代表帧缺少可分析纹理。');
        set('representative','甜脆取样取全片第 5 段的清晰帧，位于 '+view.seconds.toFixed(2)+' 秒。');
        el('playback').hidden=false;
      }
      showEvidence(item);displayQuality();
      if(refreshing)set('refresh-status','已按当前参数重新检测');

    } catch(error) {
      if(item!==active)return;
      item.error=isVideo?'整段未获得完整的 8 个有效视角。请核对素材，重新拍摄清晰、持续滚动的单果短片。':'无法确认果面外观。请检查图片或重新拍摄后复检。';
      item.error += ' '+(error.message||'');
      displayQuality();
      set('refresh-status','本次检测未完成，可重试');
    } finally {
      if(item===active)el('refresh').disabled=false;
    }
  }
  el('refresh').onclick=()=>{if(active)choose(active.source,true);};
  el('playback').onclick=()=>{
    const show=video.hidden;
    video.hidden=!show;canvas.hidden=show;if(!show)video.pause();
    el('playback').textContent=show?'返回自动取样画面':'查看原视频';
  };
  for(const id of ['file','camera'])el(id).onchange=e=>{
    const file=e.target.files[0];e.target.value='';if(!file)return;
    choose({file,name:file.name,isVideo:file.type.startsWith('video/')||/\.(mp4|m4v|mov|webm)$/i.test(file.name)});
  };
  const examples=[
    ['fresh','正常红苹果'],['rot','腐烂照片'],['bruise','碰伤照片'],['scab','疮痂照片'],
    ['healthy-turn','正常外观转动',true],['damaged-turn','局部损伤多视角',true],['rolling','Apple 10 转动',true]
  ];
  for(const [key,label,isVideo=false] of examples) {
    const button=document.createElement('button');
    button.type='button';button.dataset.qExample=key;button.setAttribute('aria-pressed','false');
    const thumb=document.createElement('img');thumb.src='examples/'+key+'.jpg';thumb.alt='';
    button.append(thumb,document.createTextNode(label));
    button.onclick=()=>choose({url:'examples/'+key+(isVideo?'.mp4':'.jpg'),name:'公开样本 · '+label,isVideo,exampleKey:key});
    el('examples').append(button);
  }
  function displayQuality() {
    if(!active || !rules || !policyModel)return;
    let risk=null;
    if(active.visual && active.hasDetail && !active.error){
      const {rot,defect}=active.visual;
      risk=scoreQuality(policyModel,{rot,defect,tableRisk:latest?.qualityScore ?? null,video:active.video});
    }
    const verdict=purchasingVerdict(active,risk,threshold,rules);
    el('result').dataset.state=verdict.state;
    set('verdict',verdict.title);set('explanation',verdict.reason);
    el('score-line').hidden=risk===null || !Number.isFinite(risk);
    if(!el('score-line').hidden){
      let digits=2;
      while(digits<15 && risk!==threshold && risk.toFixed(digits)===threshold.toFixed(digits))digits++;
      set('score',risk.toFixed(digits));el('score').dataset.raw=String(risk);
    }else {set('score','');delete el('score').dataset.raw;}
  }
  function calculate() {
    if(!model||!measured||!sizeFit)return;
    latest=predictQuality(model,{size:sizeFit.size,...measured,useColor:el('use-color').checked});
    set('table-score',(100*latest.qualityScore).toFixed(2)+' / 100');
    set('sweetness',latest.sweetness.toFixed(2)+' 分');set('crunchiness',latest.crunchiness.toFixed(2)+' 分');
    set('ssc',latest.ssc===null?'色度超出参考范围':latest.ssc.toFixed(2)+' °Brix');
    set('method',latest.usedColor?'本次采用颜色估 SSC，再按两个数据集的分位数换算甜度分；脆度由大小估计。此跨库换算为课堂假设，仍待同果验证。':latest.reason==='size_only'?'本次仅用大小估计甜度和脆度，两项沿用表格量表，可为负值。有效范围内的 SSC 仍单列供对照。':'本次色度落在参考品种的实测范围外，甜度、脆度均由大小估计。两项沿用表格量表，可为负值。');
    displayQuality();
  }
  el('use-color').onchange=()=>{if(latest)calculate();};
  function syncPolicy(policy) {
    const modelChanged = policyModel?.id !== policy.modelKey;
    policyModel=policyModels.find(m=>m.id===policy.modelKey);
    threshold=policy.threshold;
    el('model').value=policyModel.id;
    el('threshold').value=String(threshold);
    set('cutoff',String(threshold));
    set('decision-cut',String(threshold));
    displayQuality();
    if(active?.visual && !active.error && !el('refresh').disabled)
      set('refresh-status', modelChanged ? '已按新模型重算品质风险' : '已按新阈值更新判定');
  }
  el('model').onchange=()=>{
    const selected=policyModels.find(m=>m.id===el('model').value);
    setSettings(selected.id,selected.defaultThreshold);
  };
  el('threshold').oninput=()=>setSettings(policyModel.id,el('threshold').valueAsNumber);
  el('reset').onclick=()=>setSettings(policyModel.id,policyModel.defaultThreshold);
  el('default-cal').disabled=true;
  const ready=Promise.all([loadSensingModel(),loadSettings(),fetch('rules.json').then(r=>r.json())]).then(([m,bundle,r])=>{
    model=m;rules=r;policyModels=bundle.models;
    for(const item of policyModels)el('model').add(new Option(item.name,item.id));
    observeSettings(syncPolicy);
  });
  try {
    await ready;el('default-cal').disabled=false;
    const {calibration,evaluation,reference}=model;
    set('cal-note','课堂示例将小果占宽对应训练集第10百分位 Size '+calibration.sizeP10.toFixed(2)+'，大果占宽对应第90百分位 '+calibration.sizeP90.toFixed(2)+'。需要固定距离、焦距和构图。');
    set('reference','130 颗 Venus Golden 苹果的仪器色度估 SSC，折外 MAE 为 '+evaluation.sscOofMae.toFixed(3)+' °Brix。参考果 '+reference.id+' 实测 '+reference.ssc.toFixed(2)+' °Brix，折外预测 '+reference.oofSsc.toFixed(2)+' °Brix。');
    if(!active) el('examples').firstElementChild.click();
  } catch {el('result').dataset.state='review';set('verdict','需复检 · 模型未载入');set('explanation','请重新打开应用后再检查。');}
}
