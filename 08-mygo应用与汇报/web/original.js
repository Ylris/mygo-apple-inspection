import {operatingPoints, costUnits, costText, recommend} from './operating-points.js';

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

function buildChart(svg, data, curves) {
  const x = fpr => 59 + 350 * fpr;
  const y = tpr => 242 - 215 * tpr;
  const add = (name, attrs, text) => svg.appendChild(chartElement(name, attrs, text));
  add('title', {}, '三个品质模型的测试集 ROC 曲线');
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
    const curve = curves[i].map(p => [p.fp / (p.fp + p.tn), p.tp / (p.tp + p.fn)]);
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
  <div class="intro"><h1>模型与阈值</h1>
    <p>先用 3,200 条训练记录的折外分数选择模型与阈值，再用 800 条留出记录复核。可逐颗查看 Apple Quality 表格样本被判为 Good 还是 Bad。</p></div>
  <article class="om-panel om-strategy">
    <h2>按采购目标选择阈值</h2>
    <div class="om-controls om-strategy-controls">
      <label>选择策略<select data-role="strategy"><option value="fpr">限制好果误报率</option><option value="cost">降低错分总代价</option></select></label>
      <label data-role="limit-field">Good 误报率上限（%）<input type="number" data-role="fpr-limit" min="0" max="100" step="any" value="10" required></label>
      <label data-role="fn-field" hidden>漏掉一颗 Bad 的代价<input type="number" data-role="cost-fn" min="0" step="any" value="3" required></label>
      <label data-role="fp-field" hidden>误拦一颗 Good 的代价<input type="number" data-role="cost-fp" min="0" step="any" value="1" required></label>
    </div>
    <p class="om-note" data-role="strategy-rule"></p>
    <p class="om-error" data-role="strategy-error" role="alert" hidden></p>
    <div class="om-choice">
      <div><strong data-role="recommendation" aria-live="polite"></strong><span data-role="recommendation-detail"></span><span class="om-limit-warning" data-role="limit-warning" hidden></span></div>
      <button type="button" data-role="apply-recommendation">应用推荐模型与阈值</button>
    </div>
    <span class="om-sr" role="status" data-role="applied"></span>
    <details class="om-comparison"><summary>比较三种模型的候选阈值</summary>
      <table class="om-table om-candidates"><thead><tr><th scope="col">模型与阈值</th><th scope="col">训练折外 · 3,200 条</th><th scope="col">留出复核 · 800 条</th></tr></thead>
        <tbody data-role="candidates"></tbody></table>
    <p class="om-note om-method">每条训练记录的分数由未见过该记录的模型给出。遍历折外分数选择模型与阈值，同分样本一同判定。随后将阈值固定，在 800 条留出记录上复核实际表现。代价相同时先选检出更多、再选误报更少的方案，两者仍相同则按表格模型顺序推荐。两种逻辑回归使用 Bad 概率，SVM 使用判别分数。</p>
    </details>
  </article>
  <div class="om-grid">
    <article class="om-panel">
      <h2>设置判定条件</h2>
      <div class="om-controls"><label>选择模型<select data-role="model"></select></label>
        <label>判坏阈值<input data-role="cut" type="number" aria-label="阈值数值"></label></div>
      <label class="om-slider">调整阈值<input data-role="slider" type="range" aria-label="调整模型阈值"></label>
      <div class="om-range"><span data-role="range"></span><button type="button" data-role="reset">恢复该模型默认值</button></div>
      <h3>查看样本判定</h3>
      <form class="om-search" data-role="lookup"><label>按 A_id 查找<input type="search" inputmode="numeric" pattern="[0-9]+" placeholder="输入样本编号" required data-role="query"></label>
        <button type="submit">查找</button></form>
      <div data-role="error" class="om-error" role="status"></div>
      <div class="om-sample-nav"><button type="button" data-role="back" aria-label="上一条测试样本">上一条</button><span data-role="index"></span><button type="button" data-role="next" aria-label="下一条测试样本">下一条</button></div>
      <p class="om-current" data-role="current" aria-live="polite"></p>
      <table class="om-table om-score"><caption>当前样本的分数与判定</caption><thead><tr><th scope="col">模型</th><th scope="col">原始分数</th><th scope="col">判定</th></tr></thead><tbody data-role="scores"></tbody></table>
      <p class="om-note">分数达到阈值即判为 Bad。两种逻辑回归给出模型估计的 Bad 概率。RBF-SVM 显示带符号的判别分数，默认分界为 0。三个分数均随判坏倾向升高。</p>
      <details class="om-details" open><summary>样本的七项品质指标</summary><dl data-role="features" class="om-features"></dl><p class="om-note">表中为缩放后的特征值。</p></details>
    </article>
    <article class="om-panel"><h2 data-role="roc-heading" tabindex="-1">三模型 ROC 对比</h2>
      <svg class="om-chart" data-role="plot" viewBox="0 0 435 290" role="img" aria-label="三种模型的 ROC 曲线与当前操作点"></svg>
      <div class="om-legend" data-role="legend"></div>
      <p class="om-operating" data-role="operating"></p>
      <table class="om-table"><caption>当前模型在全部测试样本上的混淆矩阵</caption><thead><tr><th>样本标签</th><th scope="col">判为 Bad</th><th scope="col">判为 Good</th></tr></thead>
        <tbody><tr><th scope="row">Bad</th><td data-role="tp"></td><td data-role="fn"></td></tr><tr><th scope="row">Good</th><td data-role="fp"></td><td data-role="tn"></td></tr></tbody></table>
    </article>
  </div>
  <details class="om-panel om-list" open><summary>全部留出记录</summary>
    <p class="om-note">按 A_id 排序。选择编号可在上方查看该条原始特征与判定。</p>
    <div class="om-list-scroll"><table class="om-table"><caption class="om-sr">三模型逐条测试分数</caption><thead><tr><th>A_id</th><th>标签</th><th>线性 LR</th><th>二次 LR</th><th>SVM</th></tr></thead><tbody data-role="records"></tbody></table></div>
    <div class="om-pages"><button type="button" data-role="prev-page">上一页</button><label>第 <select data-role="page" aria-label="测试记录页码"></select> 页</label><span data-role="page-count"></span><button type="button" data-role="next-page">下一页</button></div>
  </details>
  <p class="om-source">数据来自 Apple Quality。测试集包含 399 条 Bad、401 条 Good。</p>`;

export async function mountOriginal(container) {
  if (container.dataset.originalReady === 'yes') return;
  container.classList.add('original-models');
  container.textContent = '正在加载模型和测试样本…';
  const resource = new URL('./original-models.json', import.meta.url);
  let response;
  try {
    response = await fetch(resource);
    if (!response.ok) throw new Error('HTTP ' + response.status);
    const data = await response.json();
    if (!data.rows?.length || !data.oof?.length || data.models?.length !== 3) throw new Error('数据缺失');
    initialize(container, data);
    container.dataset.originalReady = 'yes';
  } catch (error) {
    container.textContent = '模型评分未能加载。';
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
  const lastPage = Math.ceil(rows.length / pageSize) - 1;
  let selected = 0, active = 0, page = 0;
  function modelRange(records, model, index) {
    const scores = records.map(row => row.scores[index]);
    const max = Math.max(...scores);
    if (model.key === 'SVM') return [Math.floor(Math.min(...scores)) - 1, Math.ceil(max) + 1];
    return [0, max < 1 ? 1 : 1 + Number.EPSILON];
  }
  const trainingRanges = data.models.map((m, i) => modelRange(data.oof, m, i));
  const ranges = data.models.map((m, i) => {
    const [min, max] = modelRange(rows, m, i);
    return [Math.min(min, trainingRanges[i][0]), Math.max(max, trainingRanges[i][1])];
  });
  const trainingPoints = data.models.map((m, i) => operatingPoints(data.oof, i, trainingRanges[i]));
  const testPoints = data.models.map((m, i) => operatingPoints(rows, i, ranges[i]));
  const moveDot = buildChart(fields.plot, data, testPoints);
  let recommendation;
  data.models.forEach((m, i) => {
    fields.model.add(new Option(m.name, String(i)));
    const item = document.createElement('span');
    const swatch = document.createElement('i'); swatch.style.borderColor = colors[i];
    if (i > 0) swatch.style.borderTopStyle = i===1?'dashed':'dotted';
    item.append(swatch, m.name + ' · AUC ' + digits(m.auc)); fields.legend.append(item);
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
    fields.current.textContent='A_id '+row.id+'　样本标签 '+truth(row.label);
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
  function testCounts(model, cut) {
    const counts = {tp: 0, tn: 0, fp: 0, fn: 0};
    for (const row of rows) {
      const prediction = row.scores[model] >= cut;
      counts[row.label ? (prediction ? 'tp' : 'fn') : (prediction ? 'fp' : 'tn')]++;
    }
    return counts;
  }
  function updateMetrics() {
    const counts = testCounts(active, cutoffs[active]);
    for(const [key,value]of Object.entries(counts))fields[key].textContent=String(value);
    const fpr=counts.fp/(rows.length-positives),tpr=counts.tp/positives;
    moveDot(active,fpr,tpr);
    fields.operating.textContent='当前操作点　误报率 '+(100*fpr).toFixed(1)+'%　检出率 '+(100*tpr).toFixed(1)+'%';
  }
  function syncControls(){
    const [min,max]=ranges[active];
    for(const el of [fields.slider,fields.cut]) {
      el.min=String(min);el.max=String(max);el.step='any';el.value=String(cutoffs[active]);
    }
    fields.range.textContent=(data.models[active].key==='SVM'?'SVM 判别分数':'模型估计概率')+'　'+min+' 至 '+max;
    updateMetrics();showSample();showApplyState();
  }
  function setCutoff(value,source) {
    const [min,max]=ranges[active];
    if (!Number.isFinite(value) || value<min || value>max) return;
    cutoffs[active]=value;
    if(source!==fields.cut) fields.cut.value=String(value);
    if(source!==fields.slider) fields.slider.value=String(value);
    updateMetrics();showSample();showApplyState();
  }
  const percent = (n, total) => (100 * n / total).toFixed(2) + '%';
  const approximate = value => '≈ ' + Number(value.toPrecision(5));
  function resultCell(point, costs) {
    const cell = document.createElement('div');
    cell.className = 'om-observations';
    const text = [
      '检出 ' + point.tp + '/' + (point.tp + point.fn) + '（' + percent(point.tp, point.tp + point.fn) + '）',
      '误报 ' + point.fp + '/' + (point.fp + point.tn) + '（' + percent(point.fp, point.fp + point.tn) + '）',
      '漏检 ' + point.fn
    ];
    if (costs) text.push('总代价 ' + costText(costs.fn * BigInt(point.fn) + costs.fp * BigInt(point.fp), costs.decimals));
    for (const line of text) {
      const item = document.createElement('span');
      item.textContent = line;
      cell.append(item);
    }
    return cell;
  }
  function refreshStrategy() {
    const mode = fields.strategy.value;
    const byCost = mode === 'cost';
    fields['limit-field'].hidden = byCost;
    fields['fn-field'].hidden = fields['fp-field'].hidden = !byCost;
    const read = role => fields[role].valueAsNumber;
    const limit = read('fpr-limit'), fn = read('cost-fn'), fp = read('cost-fp');
    const rule = byCost
      ? '累计漏检数 × 漏检代价 + 误报数 × 误报代价，选择折外总代价最低的方案。'
      : '在折外误报率不超过上限的方案中，优先选检出 Bad 最多的阈值，再选误报最少的阈值。';
    fields['strategy-rule'].textContent = rule;
    const error = byCost
      ? (![fn, fp].every(n => Number.isFinite(n) && n >= 0) || (fn === 0 && fp === 0)
        ? '请输入两个非负代价，其中至少一个大于 0。' : '')
      : (!Number.isFinite(limit) || limit < 0 || limit > 100 ? '请输入 0 到 100 之间的误报率上限。' : '');
    fields['strategy-error'].textContent = error;
    fields['strategy-error'].hidden = !error;
    fields['apply-recommendation'].disabled = Boolean(error);
    fields.candidates.replaceChildren();
    fields.applied.textContent = '';
    fields['limit-warning'].hidden = true;
    if (error) {
      recommendation = null;
      showApplyState();
      fields.recommendation.removeAttribute('title');
      fields.recommendation.textContent = '等待有效的策略参数';
      fields['recommendation-detail'].textContent = '';
      return;
    }
    const costs = byCost ? costUnits(fn, fp) : null;
    if (byCost) {
      // Rescale first so the reference is stable even for large finite unit costs.
      const largest = Math.max(fn, fp);
      const reference = (fp / largest) / (fp / largest + fn / largest);
      fields['strategy-rule'].textContent += ' 在概率已校准时，逻辑回归的理论参考阈值为 C_FP / (C_FP + C_FN) ≈ '
        + Number(reference.toPrecision(5)) + '。SVM 按自身判别分数寻找最低代价点。';
    }
    const result = recommend(trainingPoints, {mode, limit, costs});
    recommendation = result.best;
    const evaluations = result.candidates.map(candidate => testCounts(candidate.model, candidate.cut));
    for (const candidate of result.candidates) {
      const model = data.models[candidate.model];
      const test = evaluations[candidate.model];
      const label = document.createElement('div');
      const name = document.createElement('strong'), cut = document.createElement('span');
      name.textContent = model.name;
      cut.textContent = '阈值 ' + approximate(candidate.cut);
      cut.title = '精确阈值 ' + String(candidate.cut);
      label.className = 'om-candidate-label';
      label.append(name, cut);
      const tr = fillRow(fields.candidates, [label, resultCell(candidate, costs), resultCell(test, costs)]);
      tr.dataset.model = model.key;
      tr.dataset.cut = candidate.cut;
      tr.dataset.best = String(recommendation === candidate);
      for (const key of ['tp', 'fp', 'fn', 'tn']) {
        tr.dataset[key] = candidate[key];
        tr.setAttribute('data-test-' + key, test[key]);
      }
      if (byCost) {
        tr.dataset.cost = costText(candidate.cost, costs.decimals);
        tr.dataset.testCost = costText(costs.fn * BigInt(test.fn) + costs.fp * BigInt(test.fp), costs.decimals);
      }
    }
    const best = recommendation, model = data.models[best.model];
    const test = evaluations[best.model];
    fields.recommendation.textContent = '推荐 ' + model.name + '　阈值 ' + approximate(best.cut);
    fields.recommendation.title = '精确阈值 ' + best.cut;
    fields['recommendation-detail'].textContent = byCost
      ? '折外总代价 ' + costText(best.cost, costs.decimals) + '（' + data.oof.length + ' 条）。留出总代价 '
        + costText(costs.fn * BigInt(test.fn) + costs.fp * BigInt(test.fp), costs.decimals) + '（' + rows.length + ' 条）。'
      : '折外检出率 ' + percent(best.tp, best.tp + best.fn) + '、误报率 ' + percent(best.fp, best.fp + best.tn)
        + '。留出检出率 ' + percent(test.tp, test.tp + test.fn) + '、误报率 ' + percent(test.fp, test.fp + test.tn) + '。';
    if (!byCost && 100 * test.fp / (test.fp + test.tn) > limit) {
      fields['limit-warning'].hidden = false;
      const metLimit = result.candidates.filter(c => {
        const counts = evaluations[c.model];
        return 100 * counts.fp / (counts.fp + counts.tn) <= limit;
      });
      const example = metLimit.sort((a, b) => evaluations[b.model].tp - evaluations[a.model].tp)[0];
      let message = '留出误报率超出 ' + limit + '% 目标。';
      if (example) {
        const counts = evaluations[example.model];
        message += '本批复核达标示例为' + data.models[example.model].name + '，误报 '
          + percent(counts.fp, counts.fp + counts.tn) + '、检出 ' + percent(counts.tp, counts.tp + counts.fn) + '。';
      }
      fields['limit-warning'].textContent = message;
    }
    showApplyState();
  }
  function showApplyState() {
    const applied = recommendation && active === recommendation.model && cutoffs[active] === recommendation.cut;
    fields['apply-recommendation'].textContent = applied ? '已应用推荐模型与阈值' : '应用推荐模型与阈值';
  }
  fields.strategy.addEventListener('change', refreshStrategy);
  for (const role of ['fpr-limit', 'cost-fn', 'cost-fp']) fields[role].addEventListener('input', refreshStrategy);
  fields['apply-recommendation'].addEventListener('click', () => {
    if (!recommendation) return;
    active = recommendation.model;
    fields.model.value = String(active);
    cutoffs[active] = recommendation.cut;
    syncControls();
    fields['roc-heading'].focus({preventScroll: true});
    fields['roc-heading'].scrollIntoView({block: 'start'});
    fields.applied.textContent = '推荐已应用。下方样本判定、留出集混淆矩阵和 ROC 操作点已更新。';
  });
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
  showPage();syncControls();refreshStrategy();
}
