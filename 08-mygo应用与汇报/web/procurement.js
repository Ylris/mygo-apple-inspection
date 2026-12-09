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

// Separate consequences so changing the table cutoff never removes a visual referral.
export function purchasingVerdict(item, table, cutoff, rules) {
  if (item?.error) return {state:'review',title:'需复检 · 取证不足',reason:item.error};
  const visual=item?.visual;
  if (!visual) return {state:'working',title:'正在检查果面',reason:item?.progress || '正在分析当前素材。'};
  const rotLimit=rules.rot, defectLimit=item.video?rules.videoDefect:rules.photoDefect;
  if (visual.rot>=rotLimit) return {state:'bad',title:'品质差 · 疑似腐烂',
    reason:'腐烂风险达到 '+(100*rotLimit).toFixed(1)+' 分，建议剔出复检。'};
  if (visual.defect>=defectLimit) return {state:'review',title:'需复检 · 可见外观缺陷',
    reason:'一般外观缺陷分达到 '+(100*defectLimit).toFixed(1)+' 分，建议核对碰伤、疮痂等果面异常。'};
  if (!table) return {state:'review',title:'需复检 · 果面测量不足',reason:'请检查机位标定，或在均匀背景下重新拍摄一颗清晰的苹果。'};
  if (table.qualityScore>=cutoff) return {state:'bad',title:'推断品质差',
    reason:'表格 Bad 分达到当前品质阈值，建议人工复核品质。'};
  return {state:'good',title:'初筛通过',reason:'当前素材的可见异常分与表格 Bad 分均低于对应阈值。'};
}
