(async () => {
    const el = selector => document.querySelector(selector);
    async function wait(check, message) {
        for (let i=0;i<900;i++) {
            if (check()) return;
            await new Promise(resolve=>setTimeout(resolve,100));
        }
        throw Error(message);
    }
    function set(input,value,event='input') {
        input.value=String(value);
        input.dispatchEvent(new Event(event,{bubbles:true}));
    }
    const field=role=>el('[data-role="'+role+'"]');
    const risk=()=>Number(el('#q-score').dataset.raw);
    const state=()=>el('#q-result').dataset.state;
    const ready=()=>el('#q-score')?.hasAttribute('data-raw') && !el('#q-visual').hidden;
    const selected=[];
    await wait(()=>field('model')?.options.length===3,'Models did not load');
    const table=field('table-pane'), photos=field('photo-pane');
    if(table.hidden || !photos.hidden || !table.querySelector('circle') ||
       !['0.8241','0.9441','0.9620'].every(v=>field('table-legend').textContent.includes(v)) ||
       new Set([...table.querySelectorAll('path')].map(p=>p.getAttribute('d'))).size!==3)
        throw Error('Original report ROC did not load as the default comparison');
    const before=[field('model').value,field('cut').value].join('/');
    field('photo-button').click();
    if(photos.hidden || !table.hidden || field('legend').textContent.match(/1[.]0000/g)?.length!==3 ||
       !photos.querySelector('circle') || !field('photo-source').textContent.includes('777'))
        throw Error('Photo ROC source or working point incorrect');
    field('table-button').click();
    if(before!==[field('model').value,field('cut').value].join('/'))throw Error('ROC view changed the active policy');
    const marker=table.querySelector('circle');
    const atPoint=(fp,tp)=>Math.abs(+marker.getAttribute('cx')-(59+350*fp/401))<0.001 &&
        Math.abs(+marker.getAttribute('cy')-(242-215*tp/399))<0.001;
    for(const [key,fp,tp] of [["linear", 78, 280], ["quadratic", 47, 343], ["svm", 43, 362]]) {
        set(field('model'),key,'change');
        set(field('slider'),50);
        if(table.hidden || !atPoint(fp,tp))throw Error('Incorrect original model ROC point at 50: '+key);
        set(field('slider'),0);
        if(!atPoint(401,399))throw Error('All-positive endpoint missing');
        set(field('slider'),100);
        if(!atPoint(0,0))throw Error('All-negative endpoint missing');
    }
    for (const mode of ['fpr','cost']) {
        set(field('strategy'),mode,'change');
        const best=field('candidates').querySelector('[data-best="true"]');
        if(!best)throw Error('Missing validation-set recommendation');
        field('apply-recommendation').click();
        if(table.hidden || field('model').value!==best.dataset.model || +field('cut').value!==+best.dataset.cut ||
            +field('fp').textContent!==+best.dataset.testFp)throw Error('Recommendation not reflected in test ROC');
    }
    set(field('model'),'linear','change');field('reset').click();
    el('#quality-tab').click();await wait(ready,'No initial risk');
    if (el('#q-scale, #q-auto, #q-run') || el('#q-model').value!=='linear' || +el('#q-threshold').value!==+field('cut').value)
        throw Error('Shared defaults or automatic measurement missing');
    if(el('[data-q-example="golden"]') || !el('[data-q-example="fresh"][aria-pressed="true"]'))
        throw Error('Unexpected default apple or retired sample');
    for (const key of ['fresh','rot','bruise','healthy-turn','rolling','damaged-turn']) {
        el('[data-q-example="'+key+'"]').click();await wait(ready,key+' incomplete');
        const atDefault=risk();
        if(!Number.isFinite(atDefault) || (state()==='good')!==(atDefault<+el('#q-threshold').value))throw Error('Decision and risk disagree');
        if(key==='fresh' && atDefault>=50 || key==='rot' && (atDefault<50 || !el('#q-verdict').textContent.includes('腐烂')))throw Error('Fresh/rotten regression');
        for(const id of ['sweetness','crunchiness']) if(!Number.isFinite(parseFloat(el('#q-result #q-'+id).textContent)))throw Error('Missing estimate');
        if(['healthy-turn','rolling','damaged-turn'].includes(key) && document.querySelectorAll('#q-frame-scores tr').length!==8)throw Error('Video sampling incomplete');
        if(key==='rot' || key==='damaged-turn') {
            const name=el('#q-filename').textContent;
            set(el('#q-threshold'),100);
            if(state()!=='good' || risk()!==atDefault || !el('#q-refresh-status').textContent.includes('新阈值'))
                throw Error('Cutoff did not immediately update the current apple');
            el('#q-refresh').click();
            if(!el('#q-refresh').disabled || ready())throw Error('Refresh did not start a new inspection');
            await wait(()=>ready() && !el('#q-refresh').disabled,'Refresh did not finish');
            if(el('#q-filename').textContent!==name || !el('#q-refresh-status').textContent.includes('已按当前参数重新检测') ||
               +el('#q-threshold').value!==100 || state()!=='good' ||
               key==='damaged-turn' && document.querySelectorAll('#q-frame-scores tr').length!==8)
                throw Error('Refresh lost the source, evidence or policy');
            el('#q-reset').click();
        }
        selected.push([key,atDefault,el('#q-verdict').textContent]);
    }
    el('#original-report-tab').click();set(field('model'),'quadratic','change');set(field('cut'),100);
    el('#quality-tab').click();
    if(el('#q-model').value!=='quadratic' || +el('#q-threshold').value!==100 || state()!=='good')throw Error('First page did not regrade the current video');
    field('table-button').click();
    set(el('#q-threshold'),0);
    if(state()==='good')throw Error('Detection page cutoff ignored');
    el('#original-report-tab').click();
    if(table.hidden || +field('cut').value!==0 || +field('fn').textContent!==0)throw Error('Cutoff did not return to first page');
    set(field('model'),'linear','change');field('reset').click();
    return JSON.stringify(selected);
})()
