// Switching tabs retains each source and the shared inspection policy.
const pages = {
  'original-report': async container => (await import('./original.js')).mountOriginal(container),
  quality: async container => (await import('./table-inspection.js')).mountTableInspection(container),
};
const loaded = new Map();

async function activate(selected) {
  for (const name of Object.keys(pages)) {
    document.getElementById(name).hidden=name!==selected;
    document.getElementById(name+'-tab').setAttribute('aria-pressed',String(name===selected));
  }
  if (!loaded.has(selected)) {
    const container=document.getElementById(selected);
    const loading=pages[selected](container).catch(error=>{
      loaded.delete(selected);
      container.textContent='页面未能载入，请重新选择此页。';
      console.error(error);
    });
    loaded.set(selected,loading);
  }
  await loaded.get(selected);
}
for (const name of Object.keys(pages)) {
  document.getElementById(name+'-tab').addEventListener('click',()=>activate(name));
}
activate('original-report');
