import {scores} from './inference.js';
import {inspectVideo, waitEvent} from './video.js';

const $ = id => document.getElementById(id);
const rules = await (await fetch('rules.json')).json();
const selectNames = {fresh:'正常果', rot:'腐烂果', bruise:'碰伤果', rolling:'转动视频'};
let source = {url:'examples/fresh.jpg', video:false}, objectURL = null, busy = false;
function status(title, message, state='ready') {
  $('result').dataset.state=state;
  $('verdict').textContent = title;
  $('message').textContent = message;
}
function reset() {
  $('numbers').hidden = true; $('peak').hidden = true;
  status('等待检测','素材已就绪。点击「开始判定」分析当前果面。');
}
async function select(next, name) {
  if (busy) return;
  if (objectURL) { URL.revokeObjectURL(objectURL); objectURL = null; }
  if (next.blob) { objectURL = URL.createObjectURL(next.blob); next.url = objectURL; }
  source = next;
  $('media-label').textContent = name; $('media-label').title = name;
  for (const sample of document.querySelectorAll('.sample')) {
    if (sample.dataset.sample === next.example) sample.setAttribute('aria-current', 'true');
    else sample.removeAttribute('aria-current');
  }
  reset();
  $('photo').hidden = !!next.video; $('video').hidden = !next.video;
  $('video').pause(); $('video').removeAttribute('src'); $('video').load();
  if (next.video) {
    $('video').src=next.url;
  } else {
    $('photo').alt=name; $('photo').src=next.url;
  }
}
function lock(value) {
  busy=value;
  $('run').textContent=value?'检测中…':'开始判定';
  for (const el of document.querySelectorAll('.controls input,.controls button,.sample')) el.disabled=value;
}
function fileChosen(event) {
  const file=event.target.files[0]; event.target.value='';
  if (!file) return;
  select({blob:file,video:file.type.startsWith('video/') || /\.(mp4|m4v|mov|webm)$/i.test(file.name)},file.name);
}
for (const id of ['file','camera']) $(id).addEventListener('change',fileChosen);
for (const button of document.querySelectorAll('.sample')) button.addEventListener('click',async () => {
  const id=button.dataset.sample, video=id==='rolling';
  await select({url:'examples/'+id+(video?'.mp4':'.jpg'),video,example:id},'公开示例 · '+selectNames[id]);
  await run();
});
async function run() {
  if (busy) return;
  lock(true);
  if (window.matchMedia('(max-width: 700px)').matches) {
    $('result').focus({preventScroll:true});
    $('result').scrollIntoView({block:'start',behavior:'instant'});
  }
  $('numbers').hidden=true; $('peak').hidden = true;
  status('正在检测','正在本机加载模型并分析果面。','working');
  try {
    let result, rows, image;
    if (source.video) {
      const video=$('video');
      if (!source.blob) {
        source.blob=await (await fetch(source.url)).blob();
        objectURL=URL.createObjectURL(source.blob); video.src=objectURL;
      }
      video.pause(); video.controls=false;
      if (video.readyState<2) await waitEvent(video,'loadeddata',() => video.load());
      const blob=source.blob;
      const sample = await inspectVideo(video,blob,scores,n=>status('正在检测','正在分析第 '+n+' / 8 个视角。','working'));
      rows=sample.rows; image=sample.peakImage;
      result={rot:Math.max(...rows.map(r=>r.rot)),defect:Math.max(...rows.map(r=>r.defect))};
    } else { await $('photo').decode(); result=await scores($('photo')); }
    const rot=result.rot >= rules.rot, defect=result.defect >= (rows ? rules.videoDefect : rules.photoDefect);
    const title=rot?'疑似烂果':'未见明显腐烂';
    const message=rot?'果面出现与腐烂样本相似的特征，建议人工复核。':defect?'检测到其他外观缺陷迹象，建议检查碰伤或疮痂。':'当前可见果面判为外观正常。';
    status(title,message,rot?'rot':defect?'defect':'normal');
    $('rot-score').textContent=result.rot.toFixed(5); $('defect-score').textContent=result.defect.toFixed(5);
    let detail='照片腐烂判定门槛 '+rules.rot.toFixed(3)+'。分数表示模型排序。';
    if(rows) {
      const best=rows.reduce((a,b)=>a.rot>=b.rot?a:b);
      detail='8 个视角中最高腐烂分数出现在 '+best.seconds.toFixed(2)+' 秒。多视角提示沿用照片门槛 '+rules.rot.toFixed(3)+'，未经整果腐烂标签验证。';
      $('peak').src=image; $('peak').hidden=false;
    }
    $('details').textContent=detail; $('numbers').hidden=false;
  } catch (e) {
    const known=/无法解码|这一时段|视频不足|请选/.test(e.message);
    status('未能完成判定',known?e.message:'请确认素材能在本机打开，并使用支持 WebAssembly SIMD 的新版浏览器或 Android System WebView。','error');
    console.error(e);
  } finally { $('video').controls=true; lock(false); }
}
$('run').addEventListener('click',run);
for (const tab of ['inspect','report']) $(tab+'-tab').addEventListener('click',()=>{
  for (const id of ['inspect','report']) {
    $(id).hidden=id!==tab; $(id+'-tab').setAttribute('aria-pressed',String(id===tab));
  }
});
const report=await(await fetch('roc.json')).json();
$('auc').textContent=report.auc.toFixed(3);
$('matrix').textContent='在 '+report.n+' 张留出照片中，检出 '+report.tp+' 张腐烂图，漏检 '+report.fn+' 张；'+report.tn+' 张非腐烂图判为阴性，误报 '+report.fp+' 张。';
const ctx=$('roc').getContext('2d'), px=x=>82+x*487, py=y=>331-y*293;
ctx.font='17px sans-serif'; ctx.fillStyle='#465747'; ctx.lineWidth=1;
for (let n=0;n<=4;n++) {
  const v=n/4;ctx.strokeStyle='#d7ddce';ctx.beginPath();ctx.moveTo(px(v),py(0));ctx.lineTo(px(v),py(1));ctx.moveTo(px(0),py(v));ctx.lineTo(px(1),py(v));ctx.stroke();
  ctx.textAlign='center';ctx.fillText(v.toFixed(2),px(v),py(0)+24);
  ctx.textAlign='right';ctx.fillText(v.toFixed(2),px(0)-7,py(v)+5);
}
ctx.setLineDash([7,7]);ctx.strokeStyle='#7c897d';ctx.beginPath();ctx.moveTo(px(0),py(0));ctx.lineTo(px(1),py(1));ctx.stroke();ctx.setLineDash([]);
ctx.strokeStyle='#366848';ctx.lineWidth=5;ctx.beginPath();
report.curve.forEach(([x,y],i)=>i?ctx.lineTo(px(x),py(y)):ctx.moveTo(px(x),py(y)));ctx.stroke();
ctx.fillStyle='#a64c32';ctx.beginPath();ctx.arc(px(report.fpr),py(report.tpr),6,0,2*Math.PI);ctx.fill();
ctx.fillStyle='#3b4c3d';ctx.textAlign='center';ctx.fillText('非腐烂误报率 FPR',328,399);
ctx.save();ctx.translate(20,190);ctx.rotate(-Math.PI/2);ctx.fillText('腐烂检出率 TPR',0,0);ctx.restore();
