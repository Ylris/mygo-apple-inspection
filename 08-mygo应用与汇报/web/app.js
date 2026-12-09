import {scores} from './inference.js';
import {inspectVideo, waitEvent} from './video.js';

const $ = id => document.getElementById(id);
const [rules, report] = await Promise.all(['rules.json', 'roc.json'].map(async path => {
  const response = await fetch(path);
  return response.json();
}));
let threshold = rules.rot;
let latest = null;
const selectNames = {fresh:'正常果', rot:'腐烂果', bruise:'碰伤果', rolling:'转动视频'};
let source = {url:'examples/fresh.jpg', video:false}, objectURL = null, busy = false;
function status(title, message, state='ready') {
  $('result').dataset.state=state;
  $('verdict').textContent = title;
  $('message').textContent = message;
}
function reset() {
  latest = null; $('frames-panel').hidden = true; $('risk').hidden = true; $('numbers').hidden = true; $('peak').hidden = true;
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
  latest=null; $('frames-panel').hidden=true; $('risk').hidden=true; $('numbers').hidden=true; $('peak').hidden = true;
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
    latest = {result, rows};
    if (rows) {
      $('peak').src=image; $('peak').hidden=false;
      renderFrames(rows,result);
    }
    renderResult();
  } catch (e) {
    const known=/无法解码|这一时段|视频不足|请选/.test(e.message);
    status('未能完成判定',known?e.message:'请确认素材能在本机打开，并使用支持 WebAssembly SIMD 的新版浏览器或 Android System WebView。','error');
    console.error(e);
  } finally { $('video').controls=true; lock(false); }
}
function formatScore(value) {
  const points = 100 * value;
  if (points > 0 && points < 0.01) return '<0.01';
  if (points > 99.99 && points < 100) return '>99.99';
  return points.toFixed(2);
}

function renderFrames(rows, maxima) {
  const entries = rows.map((frame, i) => {
    const row = document.createElement('tr');
    row.insertCell().textContent = String(i + 1);
    row.insertCell().textContent = frame.seconds.toFixed(2) + ' 秒';
    for (const key of ['rot','defect']) {
      const cell = row.insertCell();
      cell.textContent = formatScore(frame[key]);
      if (frame[key] === maxima[key]) {
        const badge = document.createElement('span');
        badge.className = 'peak-badge';
        badge.textContent = '最高';
        cell.append(badge);
      }
    }
    return row;
  });
  $('frame-scores').replaceChildren(...entries);
  $('frames-panel').hidden = false;
}

function renderResult() {
  if (!latest) return;
  const {result, rows} = latest;
  const rot = result.rot >= threshold;
  const defect = result.defect >= (rows ? rules.videoDefect : rules.photoDefect);
  const title = rot ? '疑似烂果' : '未见明显腐烂';
  const message = rot ? '腐烂分数达到当前阈值，建议人工复核。' :
    defect ? '检测到其他外观缺陷迹象，建议检查碰伤或疮痂。' : '当前可见果面判为外观正常。';
  status(title, message, rot ? 'rot' : defect ? 'defect' : 'normal');
  $('risk-value').textContent = formatScore(result.rot);
  $('defect-score').textContent = formatScore(result.defect);
  $('risk').hidden = false;
  let detail='评分越高，果面与腐烂样本越相似。判定采用舍入前的评分。';
  if (rows) {
    const best=rows.reduce((a,b)=>a.rot>=b.rot?a:b);
    detail+=' 8 个视角取最高分，出现在 '+best.seconds.toFixed(2)+' 秒。多视角提示尚待整果腐烂标签验证。';
  }
  $('details').textContent=detail;
  $('numbers').hidden=false;
}
$('run').addEventListener('click',run);
const sections = ['quality','inspect','report','original-report'];
let originalMount;
async function openOriginal() {
  const container = $('original-report');
  if (!document.getElementById('original-styles')) {
    const sheet = document.createElement('link');
    sheet.id = 'original-styles'; sheet.rel = 'stylesheet'; sheet.href = 'original.css';
    document.head.append(sheet);
  }
  if (!originalMount) {
    container.textContent = '正在加载原报告模型…';
    originalMount = import('./original.js').then(module => module.mountOriginal(container))
      .catch(error => {
        originalMount = null;
        container.textContent = '加载失败。请重新打开「原报告模型」。';
        console.error(error);
      });
  }
  await originalMount;
}
for (const tab of sections) $(tab+'-tab').addEventListener('click',()=>{
  for (const id of sections) {
    $(id).hidden=id!==tab; $(id+'-tab').setAttribute('aria-pressed',String(id===tab));
  }
  if (tab === 'original-report') openOriginal();
});
$('auc').textContent=report.auc.toFixed(3);
$('matrix').textContent=report.n+' 张留出照片';
function renderOperatingPoint() {
  let tp = 0, fp = 0, fn = 0, tn = 0;
  for (const [label, score] of report.predictions) {
    if (label === 1) {
      if (score >= threshold) tp++; else fn++;
    } else {
      if (score >= threshold) fp++; else tn++;
    }
  }
  const tpr = tp/(tp+fn), fpr = fp/(fp+tn);
  for (const [key,value] of Object.entries({tp,fp,fn,tn})) $(key).textContent = String(value);
  $('tpr').textContent = (100*tpr).toFixed(1)+'%';
  $('fpr').textContent = (100*fpr).toFixed(1)+'%';
  drawCurve(fpr,tpr);
}
function changeThreshold(points) {
  threshold = points / 100;
  for (const context of ['inspect','report']) {
    const slider=$(context+'-threshold');
    slider.value=points.toFixed(1);
    slider.setAttribute('aria-valuetext',points.toFixed(1)+' 分');
    $(context+'-cutoff').textContent=points.toFixed(1);
  }
  renderResult();
  renderOperatingPoint();
}
for (const context of ['inspect','report']) {
  $(context+'-threshold').addEventListener('input',event => changeThreshold(event.target.valueAsNumber));
  $(context+'-reset').addEventListener('click',() => changeThreshold(rules.rot * 100));
}
function drawCurve(fpr, tpr) {
  const ctx=$('roc').getContext('2d'), px=x=>82+x*487, py=y=>331-y*293;
  ctx.clearRect(0,0,620,420); ctx.textAlign='start';
  ctx.font='17px "Microsoft YaHei", "PingFang SC", sans-serif'; ctx.fillStyle='#534b5f'; ctx.lineWidth=1;
  for (let n=0;n<=4;n++) {
    const v=n/4;ctx.strokeStyle='#ded7e8';ctx.beginPath();ctx.moveTo(px(v),py(0));ctx.lineTo(px(v),py(1));ctx.moveTo(px(0),py(v));ctx.lineTo(px(1),py(v));ctx.stroke();
    ctx.textAlign='center';ctx.fillText(v.toFixed(2),px(v),py(0)+24);
    ctx.textAlign='right';ctx.fillText(v.toFixed(2),px(0)-7,py(v)+5);
  }
  ctx.setLineDash([7,7]);ctx.strokeStyle='#8a8294';ctx.beginPath();ctx.moveTo(px(0),py(0));ctx.lineTo(px(1),py(1));ctx.stroke();ctx.setLineDash([]);
  ctx.strokeStyle='#6941a5';ctx.lineWidth=5;ctx.beginPath();
  report.curve.forEach(([x,y],i)=>i?ctx.lineTo(px(x),py(y)):ctx.moveTo(px(x),py(y)));ctx.stroke();
  ctx.fillStyle='#a7412c';ctx.beginPath();ctx.arc(px(fpr),py(tpr),6,0,2*Math.PI);ctx.fill();
  ctx.fillStyle='#352046';ctx.textAlign='center';ctx.fillText('非腐烂误报率 FPR',328,399);
  ctx.save();ctx.translate(20,190);ctx.rotate(-Math.PI/2);ctx.fillText('腐烂检出率 TPR',0,0);ctx.restore();
}
changeThreshold(rules.rot * 100);

import('./quality.js').then(({mountQuality})=>mountQuality($('quality'))).catch(error=>{
  $('quality').textContent='品质推断页面未能载入，请重新打开应用。'; console.error(error);
});
