// The archived tabular models retain their original score scales and default thresholds.
let tableData;
export function loadTableReference() {
  if (!tableData) {
    tableData = fetch(new URL('./original-models.json', import.meta.url)).then(response => {
      if (!response.ok) throw Error('表格样本未载入。');
      return response.json();
    }).catch(error => { tableData = undefined; throw error; });
  }
  return tableData;
}

export async function mountTableReference(details) {
  const {models, rows, features} = await loadTableReference();
  const body = document.createElement('div');
  body.innerHTML = `
    <p class="om-note">首次汇报使用 Apple Quality 的七项表格指标预测 Good / Bad。下列结果按原模型默认阈值复现，适用于这 800 条留出记录。</p>
    <div class="om-list-scroll"><table class="om-table"><caption>原模型的判定刻度与测试表现</caption><thead><tr><th>模型</th><th>分数刻度</th><th>阈值</th><th>AUC</th><th>检出 Bad</th><th>误报 Good</th></tr></thead><tbody data-ref="models"></tbody></table></div>
    <form class="om-search"><label>查找表格样本 A_id<input type="search" required inputmode="numeric" placeholder="输入编号"></label><button type="submit">查找</button></form>
    <p class="om-note" data-ref="note" role="status"></p><dl class="om-features" data-ref="features"></dl>
    <div class="om-list-scroll"><table class="om-table"><caption>800 条记录的原始分数与默认判定</caption><thead><tr><th>A_id</th><th>标签</th><th>线性 LR</th><th>二次 LR</th><th>RBF-SVM</th></tr></thead><tbody data-ref="records"></tbody></table></div>
    <div class="om-pages"><button type="button" data-ref="prev">上一页</button><label>第 <select data-ref="page" aria-label="表格参考页码"></select> 页</label><span>共 80 页</span><button type="button" data-ref="next">下一页</button></div>`;
  const get = name => body.querySelector('[data-ref="' + name + '"]');
  const truth = n => n ? 'Bad' : 'Good';
  const names = {Size:'大小', Weight:'重量', Sweetness:'甜度', Crunchiness:'脆度', Juiciness:'多汁程度', Ripeness:'成熟度', Acidity:'酸度'};
  function addRow(tbody, entries) {
    const tr = tbody.insertRow();
    for (const value of entries) {
      const td = tr.insertCell();
      if (value instanceof Node) td.append(value); else td.textContent = value;
    }
    return tr;
  }
  for (const m of models) {
    addRow(get('models'), [m.name,m.key === 'SVM' ? '带符号判别分数' : 'Bad 概率',m.default,m.auc.toFixed(4),m.counts.tp + '/399',m.counts.fp + '/401']);
  }
  let current = 0, page = 0;
  const pages = Math.ceil(rows.length / 10);
  for (let i=0; i<pages; i++) get('page').add(new Option(String(i+1),String(i)));
  function render() {
    const row = rows[current];
    get('note').textContent = 'A_id ' + row.id + '　原始标签 ' + truth(row.label) + '　·　七项缩放后的指标';
    get('features').replaceChildren(...features.map((key,i) => {
      const pair = document.createElement('div'), term = document.createElement('dt'), value = document.createElement('dd');
      term.textContent = names[key]; value.textContent = row.features[i]; pair.append(term,value); return pair;
    }));
    get('records').replaceChildren();
    rows.slice(page*10,page*10+10).forEach((r, offset) => {
      const button = document.createElement('button'); button.type = 'button'; button.textContent = r.id;
      button.onclick = () => { current = page*10+offset; render(); };
      const tr = addRow(get('records'),[button,truth(r.label),...r.scores.map((score,i)=>score.toFixed(4)+' · '+truth(score>=models[i].default))]);
      tr.classList.toggle('om-active',page*10+offset===current);
    });
    get('page').value = String(page); get('prev').disabled = page===0; get('next').disabled = page===pages-1;
  }
  const setPage = n => { page=n; current=n*10; render(); };
  get('prev').onclick = () => setPage(page-1); get('next').onclick = () => setPage(page+1);
  get('page').onchange = () => setPage(Number(get('page').value));
  body.querySelector('form').onsubmit = e => {
    e.preventDefault();
    const text = body.querySelector('input').value.trim();
    const index = /^\d+$/.test(text) ? rows.findIndex(r => r.id===Number(text)) : -1;
    if(index < 0) {get('note').textContent='此编号未出现在 800 条留出记录中。'; return;}
    current = index; page = Math.floor(index/10); render();
  };
  details.append(body); render();
}
