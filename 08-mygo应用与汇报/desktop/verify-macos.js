(async () => {
    const field = name => document.querySelector('[data-role="' + name + '"]');
    const q = name => document.getElementById('q-' + name);
    const check = (value, message) => { if (!value) throw Error(message); };
    const wait = async (test, message) => {
        for (let i = 0; i < 250; i++) {
            if (test()) return;
            await new Promise(resolve => setTimeout(resolve, 80));
        }
        throw Error(message);
    };
    const set = (input, value, event = 'input') => {
        input.value = String(value);
        input.dispatchEvent(new Event(event, {bubbles: true}));
    };
    const selectId = id => {
        q('id-search').value = String(id);
        q('find').click();
    };
    const summary = [];
    await wait(() => field('model')?.options.length === 3, 'Quality models did not load');
    check(!field('table-pane').hidden && field('screening-pane').hidden, 'Original ROC was not the default');
    check(['0.8241', '0.9441', '0.9620'].every(v => field('table-legend').textContent.includes(v)), 'Original ROC AUC mismatch');
    field('screening-button').click();
    check(!field('screening-pane').hidden && ['0.6786', '0.7048', '0.6957'].every(v => field('legend').textContent.includes(v)), 'Nondestructive ROC AUC mismatch');
    for (const mode of ['fpr', 'cost']) {
        set(field('strategy'), mode, 'change');
        const best = field('candidates').querySelector('[data-best="true"]');
        check(best, 'No recommendation for ' + mode);
        field('apply-recommendation').click();
        check(field('model').value === best.dataset.model && +field('cut').value === +best.dataset.cut, 'Recommendation not applied');
        for (const name of ['tp', 'fp', 'tn', 'fn'])
            check(+field(name).textContent === +best.getAttribute('data-test-' + name), 'Incorrect held-out ' + name);
    }
    set(field('model'), 'linear', 'change');
    field('reset').click();
    document.getElementById('quality-tab').click();
    await wait(() => !!q('record-id')?.dataset.id && q('model')?.options.length === 3, 'Apple records did not load');
    check(!document.querySelector('input[type=file],video,img[src*="examples/"]'), 'Unexpected photo workflow');
    selectId(0);
    check(q('cohort').value === 'train' && q('position').textContent.endsWith('/ 3200'), 'Incorrect training cohort');
    check(q('size').textContent === '-3.97' && q('weight').textContent === '-2.51' &&
        q('sweetness').textContent === '0.99' && q('crunchiness').textContent === '0.33', 'Incorrect training inputs or estimates');
    q('truth').open = true;
    check(q('actual-sweetness').textContent === '5.35' && q('actual-crunchiness').textContent === '-1.01' &&
        q('actual-label').textContent === 'Good', 'Incorrect original training truth');
    summary.push(['train', 0, q('score').textContent, q('actual-label').textContent]);
    selectId(5);
    check(q('cohort').value === 'test' && q('position').textContent.endsWith('/ 800') &&
        q('record-id').dataset.id === '5', 'Cross-cohort lookup failed');
    check(q('actual-label').textContent === 'Bad' && q('actual-sweetness').textContent === '-1.91' &&
        q('actual-crunchiness').textContent === '-0.56', 'Incorrect original held-out truth');
    check(q('sweetness').textContent === '0.57' && q('crunchiness').textContent === '0.49', 'Incorrect held-out estimates');
    for (const [key, cut, risk] of [['linear', 49.4, 67.31], ['quadratic', 47.6, 73.63], ['svm', 43.8, 73.28]]) {
        document.getElementById('original-report-tab').click();
        set(field('model'), key, 'change');
        field('reset').click();
        document.getElementById('quality-tab').click();
        check(q('model').value === key && +q('cutoff').textContent === cut && +q('score').textContent === risk &&
            q('result').dataset.state === 'review', 'Selected model did not regrade A_id 5: ' + key);
        summary.push(['test', 5, key, risk, cut]);
    }
    set(q('threshold'), 100);
    check(q('verdict').textContent === '初筛通过', 'Maximum threshold was not applied');
    document.getElementById('original-report-tab').click();
    check(+field('cut').value === 100 && +field('tp').textContent === 0, 'Inspection cutoff did not return to the ROC');
    set(field('cut'), 0);
    document.getElementById('quality-tab').click();
    check(+q('cutoff').textContent === 0 && q('verdict').textContent === '送检复核', 'Minimum threshold was not applied');
    q('refresh').click();
    check(q('refresh-status').textContent.includes('A_id 5'), 'Regrade lost the selected record');
    selectId(99999);
    check(!q('search-note').hidden && q('record-id').dataset.id === '5', 'Invalid A_id replaced the current record');
    set(q('model'), 'linear', 'change');
    q('reset').click();
    field('table-button').click();
    return JSON.stringify(summary);
})()
