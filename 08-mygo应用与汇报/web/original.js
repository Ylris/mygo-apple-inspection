import {operatingPoints, costUnits, costText, recommend} from './operating-points.js';

import {loadSettings, observeSettings, setSettings} from './quality-settings.js';
import {loadTableReference, mountTableReference} from './table-reference.js';
const colors = ['#34748a', '#7744a6', '#a74532'];
const patterns = ['', '9 4', '3 3'];
const digits = (value, n = 4) => Number(value).toFixed(n);
const svgNS = 'http://www.w3.org/2000/svg';

function chartElement(name, attrs, text) {
  const el = document.createElementNS(svgNS, name);
  for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, value);
  if (text !== undefined) el.textContent = text;
  return el;
}

const chartX = fpr => 59 + 350 * fpr;
const chartY = tpr => 242 - 215 * tpr;

function buildChart(svg, data, curves, xLabel, yLabel) {
  const x = chartX, y = chartY;
  const add = (name, attrs, text) => svg.appendChild(chartElement(name, attrs, text));
  add('title', {}, svg.getAttribute('aria-label'));
  for (const tick of [0, .25, .5, .75, 1]) {
    add('line', {x1:x(tick), y1:y(0), x2:x(tick), y2:y(1), stroke:'#e3dfe9'});
    add('line', {x1:x(0), y1:y(tick), x2:x(1), y2:y(tick), stroke:'#e3dfe9'});
    add('text', {x:x(tick), y:261, 'text-anchor':'middle'}, (tick * 100) + '%');
    add('text', {x:51, y:y(tick)+4, 'text-anchor':'end'}, (tick * 100) + '%');
  }
  add('line', {x1:x(0), y1:y(0), x2:x(1), y2:y(1), stroke:'#aba4b5','stroke-dasharray':'4 4'});
  add('text', {x:59,y:16}, yLabel);
  add('text', {x:234,y:283,'text-anchor':'middle'}, xLabel);
  data.models.forEach((model, i) => {
    const curve = curves[i].map(p => [p.fp / (p.fp + p.tn), p.tp / (p.tp + p.fn)]);
    add('path', {d:curve.map(([f,t], j) => (j?'L':'M')+x(f).toFixed(3)+' '+y(t).toFixed(3)).join(' '),
      fill:'none', stroke:colors[i], 'stroke-width':2.5, 'stroke-dasharray':patterns[i]});
  });
}

function addWorkingPoint(svg, models) {
  const dot = svg.appendChild(chartElement('circle', {r:6, fill:'#fff', stroke:colors[0], 'stroke-width':3}));
  return (index, fpr, tpr) => {
    dot.setAttribute('cx', chartX(fpr)); dot.setAttribute('cy', chartY(tpr));
    dot.setAttribute('stroke', colors[index]);
    dot.replaceChildren(chartElement('title', {}, models[index].name+' 当前操作点'));
  };
}

const markup = `
  <div class="intro"><h1>模型与阈值</h1>
    <p>ROC 图 可对照首次汇报的表格实验与本次照片实验。这里选定的模型和品质风险阈值会直接用于「品质检查」的照片和滚动视频。</p></div>
  <article class="om-panel om-strategy">
    <h2>按采购目标选择阈值</h2>
    <div class="om-controls om-strategy-controls">
      <label>选择策略<select data-role="strategy"><option value="fpr">限制好果误报率</option><option value="cost">降低错分总代价</option></select></label>
      <label data-role="limit-field">正常果面误报率上限（%）<input type="number" data-role="fpr-limit" min="0" max="100" step="any" value="10" required></label>
      <label data-role="fn-field" hidden>漏掉一例缺陷的代价<input type="number" data-role="cost-fn" min="0" step="any" value="3" required></label>
      <label data-role="fp-field" hidden>误拦一例正常的代价<input type="number" data-role="cost-fp" min="0" step="any" value="1" required></label>
    </div>
    <p class="om-note" data-role="strategy-rule"></p>
    <p class="om-error" data-role="strategy-error" role="alert" hidden></p>
    <div class="om-choice">
      <div><strong data-role="recommendation" aria-live="polite"></strong><span data-role="recommendation-detail"></span><span class="om-limit-warning" data-role="limit-warning" hidden></span></div>
      <button type="button" data-role="apply-recommendation">应用推荐模型与阈值</button>
    </div>
    <span class="om-sr" role="status" data-role="applied"></span>
    <details class="om-comparison"><summary>比较三种模型的候选阈值</summary>
      <table class="om-table om-candidates"><thead><tr><th scope="col">模型与阈值</th><th scope="col">选择阈值 · 验证照片</th><th scope="col">固定阈值 · 测试照片</th></tr></thead>
        <tbody data-role="candidates"></tbody></table>
    <p class="om-note om-method">遍历验证集所有可达到的阈值，同分照片一同进入阳性组。代价相同先选检出更多、再选误报更少的方案，仍相同则按模型显示顺序。选定后用独立留出照片复核。</p>
    </details>
  </article>
  <div class="om-grid">
    <article class="om-panel">
      <h2>设置判定条件</h2>
      <div class="om-controls"><label>选择模型<select data-role="model"></select></label>
        <label>判坏阈值（分）<input data-role="cut" type="number" aria-label="阈值数值"></label></div>
      <label class="om-slider">调整阈值（分）<input data-role="slider" type="range" aria-label="调整模型阈值"></label>
      <div class="om-range"><span data-role="range"></span><button type="button" data-role="reset">恢复该模型默认值</button></div>
      <p class="om-policy" data-role="policy-summary"></p>
      <button type="button" class="om-to-quality" data-role="inspect">用此设置检查苹果</button>
      <p class="om-note">品质风险达到阈值就送检。照片取该图的风险，滚动视频分别取八个视角中的腐烂峰值和缺陷峰值，结合第 5 段辅助估值，经视频校正后计算一次整果风险。三个模型均输出 0–100 风险指数。SVM 用单调映射显示判别分。视频的取景、抽帧和多视角汇总会影响整果表现。</p>
    </article>
    <article class="om-panel"><h2 data-role="roc-heading" tabindex="-1">三模型 ROC 对比</h2>
      <div class="om-roc-switch" role="group" aria-label="ROC 数据来源">
        <button type="button" data-role="table-button" aria-pressed="true" aria-controls="table-roc">原报告 · 表格</button>
        <button type="button" data-role="photo-button" aria-pressed="false" aria-controls="photo-roc">照片检测</button>
      </div>
      <section id="table-roc" data-role="table-pane" aria-label="原报告表格 ROC">
        <p class="om-note" data-role="table-source"></p>
        <svg class="om-chart" data-role="table-plot" viewBox="0 0 435 290" role="img" aria-label="首次汇报 Apple Quality 表格模型的 ROC 曲线与当前操作点"></svg>
        <div class="om-legend" data-role="table-legend"></div>
        <p class="om-operating" data-role="table-operating"></p>
        <p class="om-note">拖动阈值，圆点会沿所选表格模型的曲线移动。两种逻辑回归按 Bad 概率换算成百分制；SVM 的原始判别分经 sigmoid 映射，0 对应 50 分。切到「照片检测」可看实际送检表现。</p>
      </section>
      <section id="photo-roc" data-role="photo-pane" aria-label="照片检测 ROC" hidden>
      <p class="om-note" data-role="photo-source"></p>
      <svg class="om-chart" data-role="plot" viewBox="0 0 435 290" role="img" aria-label="三种模型的 ROC 曲线与当前操作点"></svg>
      <div class="om-legend" data-role="legend"></div>
      <p class="om-operating" data-role="operating"></p>
      <table class="om-table"><caption>当前图像模型在留出照片上的混淆矩阵</caption><thead><tr><th>样本标签</th><th scope="col">送检</th><th scope="col">通过</th></tr></thead>
        <tbody><tr><th scope="row">有缺陷</th><td data-role="tp"></td><td data-role="fn"></td></tr><tr><th scope="row">正常</th><td data-role="fp"></td><td data-role="tn"></td></tr></tbody></table></section>
    </article>
  </div>
  <details data-role="reference" class="om-panel om-list"><summary>首次汇报参考 · 三个表格模型与 800 条品质记录</summary></details>
  <p class="om-source" data-role="source"></p>`;

export async function mountOriginal(container) {
  if (container.dataset.originalReady === 'yes') return;
  container.classList.add('original-models');
  container.textContent = '正在加载模型和测试样本…';
  try {
    const [data, table] = await Promise.all([loadSettings(), loadTableReference()]);
    initialize(container, data, table);
    container.dataset.originalReady = 'yes';
  } catch (error) {
    container.textContent = '模型评分未能加载。';
    const retry = document.createElement('button');
    retry.type = 'button'; retry.textContent = '重试';
    retry.addEventListener('click', () => mountOriginal(container));
    container.append(retry);
  }
}

function initialize(container, data, table) {
  container.innerHTML = markup;
  const fields = Object.fromEntries([...container.querySelectorAll('[data-role]')].map(el => [el.dataset.role, el]));
  const rows = data.test;
  const positives = rows.reduce((n, row) => n + row.label, 0);
  const trainingPoints = data.models.map((m,i)=>operatingPoints(data.validation,i,[0,100]));
  const testPoints = data.models.map((m,i)=>operatingPoints(rows,i,[0,100]));
  let active, cutoff;
  const tableCurves = table.models.map((_, i) => operatingPoints(table.rows, i, [-Infinity, Infinity]));
  buildChart(fields['table-plot'], table, tableCurves, 'Good 误报率', 'Bad 检出率');
  buildChart(fields.plot, data, testPoints, '正常果面误报率', '缺陷检出率');
  const moveTableDot = addWorkingPoint(fields['table-plot'], table.models);
  const moveDot = addWorkingPoint(fields.plot, data.models);
  const bad = tableCurves[0][0].fn;
  fields['table-source'].textContent = `首次汇报 · Apple Quality 七项表格指标。留出 ${table.rows.length} 条，${bad} 条 Bad、${table.rows.length - bad} 条 Good。`;
  fields['photo-source'].textContent = `照片检测 · 留出 ${rows.length} 张，${positives} 张有可见缺陷、${rows.length - positives} 张正常。三条 ROC 在这批照片上重合；圆点标出当前送检阈值。`;
  function showRoc(source) {
    for (const key of ['photo', 'table']) {
      fields[key + '-pane'].hidden = source !== key;
      fields[key + '-button'].setAttribute('aria-pressed', String(source === key));
    }
  }
  for (const key of ['photo', 'table']) fields[key + '-button'].onclick = () => showRoc(key);
  function addLegend(legend, models) {
    models.forEach((m, i) => {
      const item = document.createElement('span');
      const swatch = document.createElement('i'); swatch.style.borderColor = colors[i];
      if (i > 0) swatch.style.borderTopStyle = i === 1 ? 'dashed' : 'dotted';
      item.append(swatch, m.name + ' · AUC ' + digits(m.auc));
      legend.append(item);
    });
  }
  addLegend(fields['table-legend'], table.models);
  addLegend(fields.legend, data.models);
  for (const m of data.models) fields.model.add(new Option(m.name, m.id));
  let recommendation;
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

  function testCounts(model, cut, samples = rows) {
    const counts = {tp: 0, tn: 0, fp: 0, fn: 0};
    for (const row of samples) {
      const prediction = row.scores[model] >= cut;
      counts[row.label ? (prediction ? 'tp' : 'fn') : (prediction ? 'fp' : 'tn')]++;
    }
    return counts;
  }
  function updateMetrics() {
    const keys = {linear: 'LR', quadratic: 'LRQ', svm: 'SVM'};
    const tableIndex = table.models.findIndex(m => m.key === keys[data.models[active].id]);
    // Undo the display scale before comparing with the archived raw scores.
    const rawCut = table.models[tableIndex].key === 'SVM'
      ? Math.log(cutoff / (100 - cutoff)) : cutoff / 100;
    const tableCounts = testCounts(tableIndex, rawCut, table.rows);
    moveTableDot(tableIndex, tableCounts.fp / (table.rows.length - bad), tableCounts.tp / bad);
    fields['table-operating'].textContent = `${table.models[tableIndex].name} · 阈值 ${cutLabel(cutoff)}　Good 误报率 ${percent(tableCounts.fp, table.rows.length - bad)}　Bad 检出率 ${percent(tableCounts.tp, bad)}`;
    const counts = testCounts(active, cutoff);
    for(const [key,value]of Object.entries(counts))fields[key].textContent=String(value);
    const fpr=counts.fp/(rows.length-positives),tpr=counts.tp/positives;
    moveDot(active,fpr,tpr);
    fields.operating.textContent='当前操作点　误报率 '+(100*fpr).toFixed(1)+'%　检出率 '+(100*tpr).toFixed(1)+'%';
  }
  function syncControls(policy) {
    active=data.models.findIndex(m=>m.id===policy.modelKey);
    cutoff=policy.threshold;
    fields.model.value=policy.modelKey;
    for (const el of [fields.slider, fields.cut]) {
      el.min='0';el.max='100';el.step='any';
      if(el.valueAsNumber!==cutoff)el.value=String(cutoff);
    }
    fields.range.textContent='统一品质风险 · 0 至 100 分';
    fields['policy-summary'].textContent='当前使用'+data.models[active].name+'，品质风险达到 '+cutLabel(cutoff)+' 即送检。';
    updateMetrics();showApplyState();
  }
  const percent = (n, total) => (100 * n / total).toFixed(2) + '%';
  const cutLabel = value => (Number(value.toFixed(3)) === value ? value : '≈ ' + value.toFixed(3)) + ' 分';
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
      ? '累计漏检数 × 漏检代价 + 误报数 × 误报代价，选择验证集总代价最低的方案。'
      : '在验证集误报率不超过上限的方案中，优先选检出缺陷最多的阈值，再选误报最少的阈值。';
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
    const result = recommend(trainingPoints, {mode, limit, costs});
    recommendation = result.best;
    const evaluations = result.candidates.map(candidate => testCounts(candidate.model, candidate.cut));
    for (const candidate of result.candidates) {
      const model = data.models[candidate.model];
      const test = evaluations[candidate.model];
      const label = document.createElement('div');
      const name = document.createElement('strong'), cut = document.createElement('span');
      name.textContent = model.name;
      cut.textContent = '阈值 ' + cutLabel(candidate.cut);
      cut.title = '精确阈值 ' + String(candidate.cut);
      label.className = 'om-candidate-label';
      label.append(name, cut);
      const tr = fillRow(fields.candidates, [label, resultCell(candidate, costs), resultCell(test, costs)]);
      tr.dataset.model = model.id;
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
    fields.recommendation.textContent = '推荐 ' + model.name + '　阈值 ' + cutLabel(best.cut);
    fields.recommendation.title = '精确阈值 ' + best.cut;
    fields['recommendation-detail'].textContent = byCost
      ? '验证集总代价 ' + costText(best.cost, costs.decimals) + '（' + data.validation.length + ' 条）。留出总代价 '
        + costText(costs.fn * BigInt(test.fn) + costs.fp * BigInt(test.fp), costs.decimals) + '（' + rows.length + ' 条）。'
      : '验证集检出率 ' + percent(best.tp, best.tp + best.fn) + '、误报率 ' + percent(best.fp, best.fp + best.tn)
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
    const applied = recommendation && active === recommendation.model && cutoff === recommendation.cut;
    fields['apply-recommendation'].textContent = applied ? '已应用推荐模型与阈值' : '应用推荐模型与阈值';
  }
  fields.strategy.addEventListener('change', refreshStrategy);
  for (const role of ['fpr-limit', 'cost-fn', 'cost-fp']) fields[role].addEventListener('input', refreshStrategy);
  fields['apply-recommendation'].addEventListener('click', () => {
    if (!recommendation) return;
    setSettings(data.models[recommendation.model].id,recommendation.cut);
    fields['roc-heading'].focus({preventScroll: true});
    fields['roc-heading'].scrollIntoView({block: 'start'});
    fields.applied.textContent = '推荐已应用。下方品质检查、留出集混淆矩阵和 ROC 操作点已更新。';
  });
  fields.model.onchange=()=>{
    const model=data.models.find(m=>m.id===fields.model.value);
    setSettings(model.id,model.defaultThreshold);
  };
  fields.slider.oninput=()=>setSettings(data.models[active].id,fields.slider.valueAsNumber);
  fields.cut.oninput=()=>{if(fields.cut.validity.valid)setSettings(data.models[active].id,fields.cut.valueAsNumber);};
  fields.cut.onchange=()=>{fields.cut.value=String(cutoff);};
  fields.reset.onclick=()=>setSettings(data.models[active].id,data.models[active].defaultThreshold);
  fields.inspect.onclick=()=>{document.getElementById('quality-tab').click();window.scrollTo(0,0);};
  const reference=fields.reference;
  let refLoaded=false;
  reference.ontoggle=async()=>{
    if(!reference.open||refLoaded)return;
    refLoaded=true;
    try {await mountTableReference(reference);}
    catch {refLoaded=false;reference.querySelector('[role=status]')?.remove();const note=document.createElement('p');note.setAttribute('role','status');note.textContent='表格未能载入，可收起后重试。';reference.append(note);}
  };
  fields.source.textContent='训练集 '+data.counts.train+' 张，验证集 '+data.validation.length+' 张，独立留出 '+rows.length+' 张，其中 '+positives+' 张有可见缺陷、'+(rows.length-positives)+' 张正常。阳性标签包括腐烂、碰伤和疮痂。测试集中的正常图像来自同一视觉序列。';
  observeSettings(syncControls);refreshStrategy();
}
