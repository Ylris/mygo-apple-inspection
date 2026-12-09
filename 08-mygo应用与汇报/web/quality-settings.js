// A single deployed policy is shared by both views. Only the model key and its cut survive reloads.
async function loadQualityModels() {
  const response = await fetch(new URL('./nondestructive-models.json', import.meta.url));
  if (!response.ok) throw Error('Apple Quality 评分数据未能加载。');
  return response.json();
}

const KEY = 'mygo.apple-quality-table-policy';
const SCHEMA = 1;
let ready, bundle, current;
const listeners = new Set();
const initial = () => {
  const model = bundle.models.find(model => model.id === bundle.defaultModel) || bundle.models[0];
  return {modelKey: model.id, threshold: model.defaultThreshold};
};
function valid(value) {
  return value?.schema === SCHEMA && bundle.models.some(m=>m.id===value.modelKey) &&
    Number.isFinite(value.threshold) && value.threshold>=0 && value.threshold<=100;
}
function read(raw) {
  try {
    const value=JSON.parse(raw);
    if(valid(value))return {modelKey:value.modelKey,threshold:value.threshold};
  } catch { /* A denied store or an old copy uses the packaged default. */ }
  return initial();
}
export function loadSettings() {
  if (!ready) ready=loadQualityModels().then(data=>{
    bundle=data;
    try {current=read(localStorage.getItem(KEY));} catch {current=initial();}
    window.addEventListener('storage',event=>{
      if (event.key === KEY || event.key === null) publish(read(event.newValue));
    });
    return bundle;
  }).catch(error=>{ready=null;throw error;});
  return ready;
}
function publish(next) {
  current=Object.freeze(next);
  for(const listener of listeners)listener(current);
}
export function observeSettings(listener) {
  listeners.add(listener);listener(current);
  return ()=>listeners.delete(listener);
}
export function setSettings(modelKey,threshold) {
  if (!valid({schema:SCHEMA,modelKey,threshold}))return;
  if (modelKey===current.modelKey && threshold===current.threshold)return;
  try {localStorage.setItem(KEY,JSON.stringify({schema:SCHEMA,modelKey,threshold}));} catch { /* In-memory settings remain active. */ }
  publish({modelKey,threshold});
}
