(async () => {
    const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
    for (let i = 0; i < 200 && document.querySelector('#auc')?.textContent !== '1.000'; ++i) await pause(100);
    const output = [];
    for (const [sample, expected] of [['fresh','未见明显腐烂'],['rot','疑似烂果'],['bruise','未见明显腐烂'],['rolling','未见明显腐烂']]) {
        document.querySelector('[data-sample="'+sample+'"]').click();
        await pause(250);
        for (let i = 0; i < 500 && document.querySelector('#run').disabled; ++i) await pause(100);
        const verdict=document.querySelector('#verdict').textContent;
        if (verdict !== expected || document.querySelector('#numbers').hidden)
            throw new Error(sample+' '+verdict+' '+document.querySelector('#message').textContent);
        output.push([sample,verdict,document.querySelector('#rot-score').textContent]);
    }
    return JSON.stringify(output);
})()
