(async () => {
    const el = selector => document.querySelector(selector);
    const waitFor = async (check, message) => {
        for (let i = 0; i < 900; i++) {
            if (check()) return;
            await new Promise(resolve => setTimeout(resolve,100));
        }
        throw Error(message);
    };
    const adjust = (input, value, event='input') => {
        input.value = String(value);
        input.dispatchEvent(new Event(event, {bubbles:true}));
    };
    await waitFor(()=>el('[data-role="model"]')?.options.length===3,'Three models failed to load');
    const tabs = [...document.querySelectorAll('header nav button')].map(button=>button.textContent);
    if (tabs.join('/')!=='模型与阈值/品质检查' || el('#original-report').hidden) throw Error('Two-page navigation missing');
    const field = role => el('[data-role="'+role+'"]');
    await waitFor(()=>field('candidates')?.rows.length===3,'Missing threshold comparison');
    const applyStrategy = (fp,fn) => {
        field('apply-recommendation').click();
        if (field('model').value!=='2' || Number(field('fp').textContent)!==fp ||
            Number(field('fn').textContent)!==fn) throw Error('The applied threshold disagrees with the held-out counts');
    };
    applyStrategy(46,36);
    adjust(field('strategy'),'cost','change');
    applyStrategy(82,15);
    adjust(field('strategy'),'fpr','change');
    adjust(field('model'),2,'change');
    adjust(field('slider'),field('slider').min);
    if (field('fp').textContent!=='401' || field('tp').textContent!=='399') throw Error('SVM threshold not applied');
    field('reset').click();
    el('#quality-tab').click();
    await waitFor(()=>el('[data-q-example="fresh"]') && el('#q-result').dataset.state==='review','Default example failed');
    if (el('#q-scale, #q-auto, #q-run, #q-image[tabindex]')) throw Error('Unexpected manual fruit selection');
    const output = [];
    for (const [key,state] of [['fresh','good'],['rot','bad'],['bruise','review'],['healthy-turn','good'],['rolling','review'],['damaged-turn','review']]) {
        el('[data-q-example="'+key+'"]').click();
        await waitFor(()=>el('#q-result').dataset.state===state && !el('#q-visual').hidden, key+' quality result incorrect');
        for (const id of ['sweetness','crunchiness']) {
            const score=el('#q-result #q-'+id);
            if (!score || !Number.isFinite(parseFloat(score.textContent))) throw Error('Missing sensory score in result');
        }
        if (key==='rot' && !el('#q-verdict').textContent.includes('疑似腐烂')) throw Error('Rot evidence missing');
        if (key==='fresh') {
            adjust(el('#q-threshold'),0);
            if (el('#q-result').dataset.state!=='bad') throw Error('Quality threshold not applied');
            el('#q-reset').click();
        }
        if (['healthy-turn','rolling','damaged-turn'].includes(key)) {
            const frames=[...document.querySelectorAll('#q-frame-scores tr')];
            if(frames.length!==8 || !(parseFloat(frames[7].cells[1].textContent)>parseFloat(frames[0].cells[1].textContent))) throw Error('Whole video evidence missing');
        }
        output.push([key,el('#q-verdict').textContent,el('#q-rot-score').textContent,el('#q-defect-score').textContent]);
    }
    return JSON.stringify(output);
})()
