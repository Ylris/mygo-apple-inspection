import {scores, canvasFrame} from './inference.js';
import {inspectVideo, waitEvent} from './video.js';

export async function inspectAppearance(item, progress) {
  if (!item.video) {
    const {rot,defect}=await scores(item.photo);
    return {rot,defect,rows:[]};
  }
  const decoder=document.createElement('video');
  decoder.muted=true;decoder.playsInline=true;decoder.preload='auto';
  try {
    await waitEvent(decoder,'loadeddata',()=>{decoder.src=item.url;decoder.load();});
    let representative=null;
    const scored=await inspectVideo(decoder,item.blob,async (frame,seconds,segment)=>{
      if(item.cancelled)throw Error('素材已更换。');
      // Use the first clear view in interval 5 for size/color regardless of its scores.
      if(segment===5) representative={canvas:canvasFrame(frame,640),width:frame.videoWidth,seconds};
      return scores(frame);
    },n=>progress(n));
    const rotPeak=scored.rows.reduce((best,row)=>row.rot>best.rot?row:best);
    const defectPeak=scored.rows.reduce((best,row)=>row.defect>best.defect?row:best);
    return {...scored,rot:rotPeak.rot,defect:defectPeak.defect,rotTime:rotPeak.seconds,
      defectTime:defectPeak.seconds,representative};
  } finally {
    decoder.pause();decoder.removeAttribute('src');decoder.load();
  }
}

// Only the deployed quality risk and the shared cutoff decide complete observations.
export function purchasingVerdict(item,risk,cutoff,rules) {
  if(item?.error)return {state:'review',title:'需复检 · 取证不足',reason:item.error};
  if(!item?.visual)return {state:'working',title:'正在检查果面',reason:item?.progress || '正在分析当前素材。'};
  if(!Number.isFinite(risk))return {state:'review',title:'需复检 · 取证不足',reason:'有效果面数据不足，请重新拍摄。'};
  if(risk<cutoff)return {state:'good',title:'初筛通过',reason:'品质风险低于当前送检阈值。'};
  if(item.visual.rot>=rules.rot)return {state:'bad',title:'品质差 · 疑似腐烂',reason:'品质风险已达到送检阈值，果面有明显腐烂迹象，建议剔出复检。'};
  return {state:'review',title:'需复检 · 品质风险过线',reason:'品质风险已达到送检阈值，建议人工核对果面异常。'};
}
