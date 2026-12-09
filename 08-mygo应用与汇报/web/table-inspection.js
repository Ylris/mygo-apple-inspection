import {loadSettings, observeSettings, setSettings} from './quality-settings.js';

const markup = `
<div class="intro"><h1>苹果品质检查</h1><p>选一条苹果记录，用大小和重量估计甜度、脆度，再用选定模型计算品质风险。</p></div>
<div class="ti-grid">
  <section class="result-card ti-record" aria-labelledby="q-input-heading">
    <h2 id="q-input-heading">苹果记录</h2>
    <div class="ti-tools">
      <label>记录来源<select id="q-cohort"><option value="train">训练集</option><option value="test">独立留出集</option></select></label>
      <form id="q-search-form"><label for="q-id-search">查找苹果编号 A_id</label>
        <div><input id="q-id-search" type="search" inputmode="numeric" autocomplete="off"><button id="q-find" type="submit">查找</button></div>
      </form>
    </div>
    <p class="ti-warning" id="q-search-note" role="status" hidden></p>
    <div class="ti-paging"><strong id="q-record-id"></strong><span id="q-position"></span><button type="button" id="q-prev">上一颗</button><button type="button" id="q-next">下一颗</button></div>
    <h3>无损输入</h3>
    <dl class="ti-measures"><div><dt>大小 Size</dt><dd id="q-size"></dd></div><div><dt>重量 Weight</dt><dd id="q-weight"></dd></div></dl>
    <p class="ti-note">数值沿用原表的缩放量表，可取负值。</p>
    <h3>模型估计</h3>
    <dl class="ti-measures"><div><dt>估计甜度</dt><dd id="q-sweetness"></dd></div><div><dt>估计脆度</dt><dd id="q-crunchiness"></dd></div></dl>
    <details id="q-truth" class="ti-details"><summary>查看原表真值对照</summary>
      <dl class="ti-truth-list"><div><dt>原表甜度</dt><dd id="q-actual-sweetness"></dd></div><div><dt>原表脆度</dt><dd id="q-actual-crunchiness"></dd></div><div><dt>原表品质标签</dt><dd id="q-actual-label"></dd></div></dl>
    </details>
  </section>
  <section id="q-result" class="result-card ti-result" aria-labelledby="q-inspection-heading">
    <h2 id="q-inspection-heading">采购初筛结论</h2>
    <div class="ti-verdict" role="status" aria-live="polite"><h3 id="q-verdict"></h3>
      <p>品质风险 <strong id="q-score"></strong> / 100</p><p id="q-explanation"></p></div>
    <label class="ti-model-label" for="q-model">当前品质模型</label><select id="q-model"></select>
    <div class="ti-threshold"><label for="q-threshold">送检阈值 <output id="q-cutoff" for="q-threshold"></output> 分</label>
      <button type="button" id="q-reset">恢复默认</button></div>
    <input id="q-threshold" type="range" min="0" max="100" step="any">
    <div class="ti-recalc"><button type="button" id="q-refresh">重新判定当前苹果</button><span id="q-refresh-status" role="status"></span></div>
    <details class="ti-details" id="q-estimation"><summary>估计误差</summary>
      <table><caption>独立留出记录上的甜度、脆度估计</caption><thead><tr><th>指标</th><th>平均绝对误差</th><th>R²</th></tr></thead>
        <tbody><tr><th>甜度</th><td id="q-sweetness-mae"></td><td id="q-sweetness-r2"></td></tr>
        <tr><th>脆度</th><td id="q-crunchiness-mae"></td><td id="q-crunchiness-r2"></td></tr></tbody></table>
    </details>
  </section>
</div>`;

const valueText = (number, digits=2) => Number.isFinite(number) ? number.toFixed(digits) : '—';

function displayScore(score, threshold) {
  let decimals = 2;
  while (decimals < 15 && score !== threshold && score.toFixed(decimals) === threshold.toFixed(decimals)) decimals++;
  return score.toFixed(decimals);
}

export async function mountTableInspection(container) {
  const data = await loadSettings();
  if (!data.models?.length || !data.train?.length || !data.test?.length) {
    throw Error('缺少苹果品质记录或模型结果');
  }
  container.innerHTML = markup;
  const q = name=>container.querySelector('#q-'+name);
  const set = (name, text)=>{q(name).textContent = text;};
  const modelSelect=q('model'), selector=q('cohort'), slider=q('threshold');
  for (const item of data.models) modelSelect.add(new Option(item.name,item.id));
  for (const name of ['sweetness','crunchiness']) {
    set(name+'-mae',valueText(data.metrics[name+'MAE'],3));
    set(name+'-r2',valueText(data.metrics[name+'R2'],3));
  }
  const positions={train:0,test:0};
  let cohort='train', activeModel=0, cutoff=0;
  const current=()=>data[cohort][positions[cohort]];

  function grade() {
    const risk = current().scores[activeModel];
    const review = risk >= cutoff;
    q('score').dataset.raw = String(risk);
    set('score',displayScore(risk,cutoff));
    q('result').dataset.state = review ? 'review' : 'good';
    set('verdict',review ? '送检复核' : '初筛通过');
    set('explanation',review ? '品质风险达到当前阈值，送人工复核。' : '品质风险低于当前送检阈值。');
  }

  function showRecord() {
    const row=current(), index=positions[cohort], count=data[cohort].length;
    set('record-id','A_id '+row.id);
    q('record-id').dataset.id=String(row.id);
    set('position',(index+1)+' / '+count);
    q('prev').disabled=index===0;
    q('next').disabled=index===count-1;
    q('search-note').hidden=true;
    set('refresh-status','');
    for (const key of ['size','weight','sweetness','crunchiness']) set(key,valueText(row[key]));
    set('actual-sweetness',valueText(row.actualSweetness));
    set('actual-crunchiness',valueText(row.actualCrunchiness));
    set('actual-label',row.label===1 || row.label==='Bad' ? 'Bad' : 'Good');
    grade();
  }

  selector.onchange=()=>{cohort=selector.value;showRecord();};
  q('prev').onclick=()=>{if (positions[cohort]>0) {positions[cohort]--;showRecord();}};
  q('next').onclick=()=>{if (positions[cohort]<data[cohort].length-1) {positions[cohort]++;showRecord();}};
  q('search-form').onsubmit=event=>{
    event.preventDefault();
    const id=q('id-search').value.trim();
    for (const group of [cohort,cohort==='train'?'test':'train']) {
      const index=data[group].findIndex(row=>String(row.id)===id);
      if (index<0) continue;
      cohort=group; positions[group]=index; selector.value=group; showRecord();return;
    }
    set('search-note',id?'没有找到此编号，请核对 A_id。':'请输入苹果编号 A_id。');
    q('search-note').hidden=false;
  };
  modelSelect.onchange=()=>{
    const selected=data.models[modelSelect.selectedIndex];
    setSettings(selected.id,selected.defaultThreshold);
  };
  slider.oninput=()=>setSettings(data.models[activeModel].id,slider.valueAsNumber);
  q('reset').onclick=()=>setSettings(data.models[activeModel].id,data.models[activeModel].defaultThreshold);
  q('refresh').onclick=()=>{grade();set('refresh-status','已按当前设置重新判定 A_id '+current().id);};
  observeSettings(policy=>{
    activeModel=data.models.findIndex(m=>m.id===policy.modelKey);
    cutoff=policy.threshold;
    modelSelect.selectedIndex=activeModel;
    slider.value=String(cutoff);
    set('cutoff',String(cutoff));
    set('refresh-status','');
    grade();
  });
  showRecord();
}
