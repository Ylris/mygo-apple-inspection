const labels = { Size: '大小', Weight: '重量', Sweetness: '甜度', Crunchiness: '脆度', Juiciness: '多汁程度', Ripeness: '成熟度', Acidity: '酸度' };
const colors = ['#34748a', '#7744a6', '#a74532'];
const patterns = ['', '9 4', '3 3'];
const pageSize = 10;
const truth = value => value ? 'Bad' : 'Good';
const digits = (value, n = 4) => Number(value).toFixed(n);
const svgNS = 'http://www.w3.org/2000/svg';

function chartElement(name, attrs, text) {
  const el = document.createElementNS(svgNS, name);
  for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, value);
  if (text !== undefined) el.textContent = text;
  return el;
}

function makeCurve(rows, index, positives) {
  const sorted = [...rows].sort((a, b) => b.scores[index] - a.scores[index]);
  let tp = 0, fp = 0;
  const points = [[0, 0]];
  for (let i = 0; i < sorted.length; i++) {
    if (sorted[i].label) tp++; else fp++;
    if (i === sorted.length - 1 || sorted[i].scores[index] !== sorted[i + 1].scores[index]) {
      points.push([fp / (rows.length - positives), tp / positives]);
    }
  }
  return points;
}

function buildChart(svg, data, positives) {
  const x = fpr => 59 + 350 * fpr;
  const y = tpr => 242 - 215 * tpr;
  const add = (name, attrs, text) => svg.appendChild(chartElement(name, attrs, text));
  add('title', {}, '首次报告三个模型的测试集 ROC 曲线');
  for (const tick of [0, .25, .5, .75, 1]) {
    add('line', {x1:x(tick), y1:y(0), x2:x(tick), y2:y(1), stroke:'#e3dfe9'});
    add('line', {x1:x(0), y1:y(tick), x2:x(1), y2:y(tick), stroke:'#e3dfe9'});
    add('text', {x:x(tick), y:261, 'text-anchor':'middle'}, (tick * 100) + '%');
    add('text', {x:51, y:y(tick)+4, 'text-anchor':'end'}, (tick * 100) + '%');
  }
  add('line', {x1:x(0), y1:y(0), x2:x(1), y2:y(1), stroke:'#aba4b5','stroke-dasharray':'4 4'});
  add('text', {x:59,y:16}, 'Bad 检出率');
  add('text', {x:234,y:283,'text-anchor':'middle'}, 'Good 误报率');
  data.models.forEach((model, i) => {
    const curve = makeCurve(data.rows, i, positives);
    add('path', {d:curve.map(([f,t], j) => (j?'L':'M')+x(f).toFixed(3)+' '+y(t).toFixed(3)).join(' '),
      fill:'none', stroke:colors[i], 'stroke-width':2.5, 'stroke-dasharray':patterns[i]});
  });
  const dot = add('circle', {r:6, fill:'#fff', stroke:colors[0], 'stroke-width':3});
  return (index, fpr, tpr) => {
    dot.setAttribute('cx', x(fpr)); dot.setAttribute('cy', y(tpr));
    dot.setAttribute('stroke', colors[index]);
    dot.replaceChildren(chartElement('title', {}, data.models[index].name+' 当前操作点'));
  };
}

const markup = `
  <div class="intro"><h1>首次报告的三模型评分</h1>
    <p>从 800 条留出记录中选择一条，查看三种模型怎样用同一组品质指标判断 Good 或 Bad。这些数值来自原始表格。</p></div>
  <div class="om-grid">
    <article class="om-panel">
      <h2>逐样本判定</h2>
      <form class="om-search" data-role="lookup"><label>按 A_id 查找<input type="search" inputmode="numeric" pattern="[0-9]+" placeholder="输入原始编号" required data-role="query"></label>
        <button type="submit">查找</button></form>
      <div data-role="error" class="om-error" role="status"></div>
      <div class="om-sample-nav"><button type="button" data-role="back" aria-label="上一条测试样本">上一条</button><span data-role="index"></span><button type="button" data-role="next" aria-label="下一条测试样本">下一条</button></div>
      <p class="om-current" data-role="current" aria-live="polite"></p>
      <table class="om-table om-score"><caption>当前样本的分数与判定</caption><thead><tr><th scope="col">模型</th><th scope="col">原始分数</th><th scope="col">判定</th></tr></thead><tbody data-role="scores"></tbody></table>
      <p class="om-note">两种逻辑回归给出模型估计的 Bad 概率。RBF-SVM 显示带符号的判别分数，默认分界为 0。三个分数均随判坏倾向升高。</p>
      <details class="om-details" open><summary>原表七项特征</summary><dl data-role="features" class="om-features"></dl><p class="om-note">原表使用经过缩放的数值，未标定物理单位。</p></details>
    </article>
    <article class="om-panel"><h2>三模型 ROC 对比</h2>
      <svg class="om-chart" data-role="plot" viewBox="0 0 435 290" role="img" aria-label="三种模型的 ROC 曲线与当前操作点"></svg>
      <div class="om-legend" data-role="legend"></div>
      <div class="om-controls"><label>调节模型<select data-role="model"></select></label>
        <label>判为 Bad 的门槛<input data-role="cut" type="number" aria-label="门槛数值"></label></div>
      <label class="om-slider">调整门槛<input data-role="slider" type="range" aria-label="调整模型门槛"></label>
      <div class="om-range"><span data-role="range"></span><button type="button" data-role="reset">恢复该模型默认值</button></div>
      <p class="om-operating" data-role="operating"></p>
      <table class="om-table"><caption>当前模型在全部测试样本上的混淆矩阵</caption><thead><tr><th>原表标签</th><th scope="col">判为 Bad</th><th scope="col">判为 Good</th></tr></thead>
        <tbody><tr><th scope="row">Bad</th><td data-role="tp"></td><td data-role="fn"></td></tr><tr><th scope="row">Good</th><td data-role="fp"></td><td data-role="tn"></td></tr></tbody></table>
    </article>
  </div>
  <details class="om-panel om-list" open><summary>全部留出记录</summary>
    <p class="om-note">按 A_id 排序。选择编号可在上方查看该条原始特征与判定。</p>
    <div class="om-list-scroll"><table class="om-table"><caption class="om-sr">三模型逐条测试分数</caption><thead><tr><th>A_id</th><th>标签</th><th>线性 LR</th><th>二次 LR</th><th>SVM</th></tr></thead><tbody data-role="records"></tbody></table></div>
    <div class="om-pages"><button type="button" data-role="prev-page">上一页</button><label>第 <select data-role="page" aria-label="测试记录页码"></select> 页</label><span data-role="page-count"></span><button type="button" data-role="next-page">下一页</button></div>
  </details>
  <p class="om-source">来源为首次课程汇报归档的 Apple Quality 数据和复现代码。测试集含 399 条 Bad、401 条 Good，按原报告的分层划分与超参数计算。</p>`;

export async function mountOriginal(container) {
  if (container.dataset.originalReady === 'yes') return;
  container.classList.add('original-models');
  container.textContent = '正在加载原报告的留出记录…';
  const resource = new URL('./original-models.json', import.meta.url);
  let response;
  try {
    response = await fetch(resource);
    if (!response.ok) throw new Error('HTTP ' + response.status);
    const data = await response.json();
    if (!data.rows?.length || data.models?.length !== 3) throw new Error('数据缺失');
    initialize(container, data);
    container.dataset.originalReady = 'yes';
  } catch (error) {
    container.textContent = '原报告评分未能加载。';
    const retry = document.createElement('button');
    retry.type = 'button'; retry.textContent = '重试';
    retry.addEventListener('click', () => mountOriginal(container));
    container.append(retry);
  }
}

function initialize(container, data) {
  container.innerHTML = markup;
  const fields = Object.fromEntries([...container.querySelectorAll('[data-role]')].map(el => [el.dataset.role, el]));
  const rows = data.rows;
  const cutoffs = data.models.map(m => m.default);
  const positives = rows.reduce((count, row) => count + row.label, 0);
  const moveDot = buildChart(fields.plot, data, positives);
  const lastPage = Math.ceil(rows.length / pageSize) - 1;
  let selected = 0, active = 0, page = 0;
  const ranges = data.models.map((m,i) => m.key === 'SVM'
    ? [Math.floor(Math.min(...rows.map(r=>r.scores[i])))-1,Math.ceil(Math.max(...rows.map(r=>r.scores[i])))+1,.01]
    : [0,1,.001]);
  data.models.forEach((m, i) => {
    fields.model.add(new Option(m.name, String(i)));
    const item = document.createElement('span');
    const swatch = document.createElement('i'); swatch.style.borderColor = colors[i];
    if (i > 0) swatch.style.borderTopStyle = i===1?'dashed':'dotted';
    item.append(swatch, m.name + ' ' + digits(m.auc)); fields.legend.append(item);
  });
  for (let i = 0; i <= lastPage; i++) fields.page.add(new Option(String(i+1),String(i+1)));
  fields['page-count'].textContent = '共 '+(lastPage+1)+' 页';

  function fillRow(tbody, values, firstIsHeader=true) {
    const tr = document.createElement('tr');
    values.forEach((value, i) => {
      const cell = document.createElement(i===0 && firstIsHeader?'th':'td');
      if (i===0 && firstIsHeader) cell.scope='row';
      if (value instanceof Node) cell.append(value); else cell.textContent=value;
      tr.append(cell);
    });
    tbody.append(tr); return tr;
  }

  function showSample() {
    const row = rows[selected];
    fields.index.textContent = (selected+1)+' / '+rows.length;
    fields.back.disabled=selected===0; fields.next.disabled=selected===rows.length-1;
    fields.current.textContent='A_id '+row.id+'　原表标签 '+truth(row.label);
    fields.scores.replaceChildren();
    data.models.forEach((m,i)=>{
      const tr=fillRow(fields.scores,[m.name, digits(row.scores[i]), truth(Number(row.scores[i]>=cutoffs[i]))]);
      if (i===active) tr.classList.add('om-active');
    });
    fields.features.replaceChildren();
    data.features.forEach((name,i)=>{
      const div=document.createElement('div'), term=document.createElement('dt'), value=document.createElement('dd');
      term.textContent=labels[name]; term.title=name; value.textContent=String(row.features[i]);
      div.append(term,value); fields.features.append(div);
    });
  }
  function showPage() {
    fields.records.replaceChildren(); fields.page.value=String(page+1);
    fields['prev-page'].disabled=page===0; fields['next-page'].disabled=page===lastPage;
    rows.slice(page*pageSize,(page+1)*pageSize).forEach((row,i)=>{
      const button=document.createElement('button');button.type='button';button.textContent=String(row.id);
      button.setAttribute('aria-label','查看 A_id '+row.id);
      const current=page*pageSize+i===selected;
      button.setAttribute('aria-pressed',String(current));
      button.addEventListener('click',()=>{ select(page*pageSize+i); fields.current.setAttribute('tabindex','-1'); fields.current.focus(); });
      const tr=fillRow(fields.records,[button,truth(row.label),...row.scores.map(s=>digits(s))]);
      if (current) tr.classList.add('om-active');
    });
  }
  function select(i) {
    selected=i;page=Math.floor(i/pageSize);fields.error.textContent='';
    showSample();showPage();
  }
  function updateMetrics() {
    const counts={tp:0,tn:0,fp:0,fn:0};
    for (const row of rows) {
      const prediction=row.scores[active]>=cutoffs[active];
      counts[row.label?(prediction?'tp':'fn'):(prediction?'fp':'tn')]++;
    }
    for(const [key,value]of Object.entries(counts))fields[key].textContent=String(value);
    const fpr=counts.fp/(rows.length-positives),tpr=counts.tp/positives;
    moveDot(active,fpr,tpr);
    fields.operating.textContent='当前操作点　误报率 '+(100*fpr).toFixed(1)+'%　检出率 '+(100*tpr).toFixed(1)+'%';
  }
  function syncControls(){
    const [min,max,step]=ranges[active];
    for(const el of [fields.slider,fields.cut]) {
      el.min=String(min);el.max=String(max);el.step=String(step);el.value=String(cutoffs[active]);
    }
    fields.range.textContent=(data.models[active].key==='SVM'?'SVM 判别分数':'模型估计概率')+'　'+min+' 至 '+max;
    updateMetrics();showSample();
  }
  function setCutoff(value,source) {
    const [min,max]=ranges[active];
    if (!Number.isFinite(value) || value<min || value>max) return;
    cutoffs[active]=value;
    if(source!==fields.cut) fields.cut.value=String(value);
    if(source!==fields.slider) fields.slider.value=String(value);
    updateMetrics();showSample();
  }
  fields.lookup.addEventListener('submit',e=>{
    e.preventDefault();const value=fields.query.value.trim();const id=Number(value);
    const i=rows.findIndex(r=>r.id===id);
    if (!/^\d+$/.test(value)||i<0) {fields.error.textContent='该 A_id 不在本次 800 条留出记录中。';return;}
    select(i);
  });
  fields.back.addEventListener('click',()=>select(Math.max(0,selected-1)));
  fields.next.addEventListener('click',()=>select(Math.min(rows.length-1,selected+1)));
  fields['prev-page'].addEventListener('click',()=>{page=Math.max(0,page-1);showPage()});
  fields['next-page'].addEventListener('click',()=>{page=Math.min(lastPage,page+1);showPage()});
  fields.page.addEventListener('change',()=>{page=Number(fields.page.value)-1;showPage()});
  fields.model.addEventListener('change',()=>{active=Number(fields.model.value);syncControls()});
  fields.slider.addEventListener('input',()=>setCutoff(fields.slider.valueAsNumber,fields.slider));
  fields.cut.addEventListener('input',()=>{if (fields.cut.validity.valid) setCutoff(fields.cut.valueAsNumber,fields.cut)});
  fields.cut.addEventListener('change',()=>{fields.cut.value=String(cutoffs[active])});
  fields.reset.addEventListener('click',()=>{cutoffs[active]=data.models[active].default;syncControls()});
  showPage();syncControls();
}
