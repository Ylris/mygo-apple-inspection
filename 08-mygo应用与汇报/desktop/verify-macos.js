(async () => {
    const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
    for (let i = 0; i < 200 && document.querySelector('#auc')?.textContent !== '1.000'; ++i) await pause(100);
    const output = [];
    for (let i=0;i<250 && !document.querySelector('#q-run:not(:disabled)');i++) await pause(100);
    document.querySelector('#q-run').click();
    for (let i=0;i<250 && !document.querySelector('#q-score')?.textContent.trim();i++) await pause(100);
    const score = Number(document.querySelector('#q-score').textContent.trim());
    if (!(score>0 && score<100) || !document.querySelector('#q-verdict').textContent.includes('品质')) throw Error('Missing quality prediction');
    const qcut = document.querySelector('#q-threshold');
    qcut.value = '0'; qcut.dispatchEvent(new Event('input', {bubbles:true}));
    if (document.querySelector('#q-verdict').textContent !== '推断品质差') throw Error('Quality threshold did not change the verdict');
    document.querySelector('#q-reset').click();
    output.push(['quality',score,document.querySelector('#q-sweetness').textContent,document.querySelector('#q-crunchiness').textContent]);
    document.querySelector('#inspect-tab').click();
    for (const [sample, expected] of [['fresh','未见明显腐烂'],['rot','疑似烂果'],['bruise','未见明显腐烂'],['rolling','未见明显腐烂']]) {
        document.querySelector('[data-sample="'+sample+'"]').click();
        await pause(250);
        for (let i = 0; i < 500 && document.querySelector('#run').disabled; ++i) await pause(100);
        const verdict=document.querySelector('#verdict').textContent;
        if (verdict !== expected || document.querySelector('#numbers').hidden)
            throw new Error(sample+' '+verdict+' '+document.querySelector('#message').textContent);
        output.push([sample,verdict,document.querySelector('#risk-value').textContent]);
    }
    if (document.querySelectorAll('#frame-scores tr').length !== 8) throw Error('Missing eight-frame breakdown');
    document.querySelector('#report-tab').click();
    const cutoff = document.querySelector('#report-threshold');
    cutoff.value = '0';
    cutoff.dispatchEvent(new Event('input', {bubbles:true}));
    if (document.querySelector('#fp').textContent !== '627') throw Error('ROC threshold not applied');
    document.querySelector('#report-reset').click();
    document.querySelector('#original-report-tab').click();
    for (let i=0;i<250 && !document.querySelector('#original-report').textContent.includes('RBF');i++) await pause(100);
    if (!document.querySelector('#original-report').textContent.includes('RBF')) throw Error('Missing source models');
    return JSON.stringify(output);
})()
