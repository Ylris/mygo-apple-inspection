import {canvasFrame} from './inference.js';

export function waitEvent(media, type, action, timeout = 20000) {
  return new Promise((resolve, reject) => {
    const finish = () => { clean(); resolve(); };
    const failure = () => { clean(); reject(Error('无法解码媒体，请使用 JPG、PNG 照片或 H.264 MP4 视频。')); };
    const clean = () => {
      clearTimeout(timer); media.removeEventListener(type, finish); media.removeEventListener('error', failure);
    };
    const timer = setTimeout(failure, timeout);
    media.addEventListener(type, finish, {once:true});
    media.addEventListener('error', failure, {once:true});
    try { action(); } catch (error) { clean(); reject(error); }
  });
}

async function frameCount(blob) {
  // MP4Box locates metadata even if moov follows the video payload.
  const file = MP4Box.createFile(false);
  let frames = 0;
  file.onReady = info => { frames = info.videoTracks[0]?.nb_samples || 0; };
  let offset = 0;
  while (!frames && offset < blob.size) {
    const chunk = await blob.slice(offset, offset + 262144).arrayBuffer();
    chunk.fileStart = offset;
    const next = file.appendBuffer(chunk);
    offset = next > offset ? next : offset + chunk.byteLength;
  }
  return frames;
}

function qualityThumbnail(media) {
  const scaled = canvasFrame(media, 320);
  const {width:w, height:h} = scaled;
  const rgba = scaled.getContext('2d').getImageData(0, 0, w, h).data;
  const gray = new Float32Array(w*h);
  let sum = 0, sq = 0;
  for (let i = 0; i < gray.length; i++) {
    const g = Math.round(rgba[4*i]*0.299 + rgba[4*i+1]*0.587 + rgba[4*i+2]*0.114);
    gray[i]=g; sum+=g; sq+=g*g;
  }
  if (sq / gray.length - (sum / gray.length)**2 < 64) return null;
  let lap = 0, lapSq = 0;
  const n = (w-2)*(h-2);
  for (let y=1; y<h-1; y++) for (let x=1; x<w-1; x++) {
    const i=y*w+x, d=gray[i-w]+gray[i+w]+gray[i-1]+gray[i+1]-4*gray[i];
    lap+=d; lapSq+=d*d;
  }
  if (n<=0 || lapSq/n-(lap/n)**2 < 12) return null;
  const thumb = new Float32Array(32*32), counts = new Uint32Array(32*32);
  for (let y=0; y<h; y++) for (let x=0; x<w; x++) {
    const i=Math.floor(y*32/h)*32 + Math.floor(x*32/w);
    thumb[i]+=gray[y*w+x]; counts[i]++;
  }
  return thumb.map((v,i) => v / Math.max(1,counts[i]));
}

function similar(a,b) {
  let diff = 0;
  for(let i=0; i<a.length; i++) diff += Math.abs(a[i]-b[i]);
  return diff/a.length < 1.5;
}

export async function inspectVideo(video, blob, score, progress) {
  const duration = video.duration;
  if (!Number.isFinite(duration) || duration <= 0) throw Error('请选一个已保存的单果短视频。');
  let length = 0;
  try { length = await frameCount(blob); } catch { /* Non-ISO containers use time sampling. */ }
  if (length && length < 8) throw Error('视频不足 8 帧，请拍摄更完整的转动过程。');
  const frameDuration = length ? duration/length : 1/30;
  const count = length || Math.max(8, Math.round(duration/frameDuration));
  const thumbnails = [], rows = [];
  let peakImage = '', peakDefectImage = '', bestRot = -1, bestDefect = -1;
  for (let segment=0; segment<8; segment++) {
    const left = Math.floor(segment*count/8), right = Math.floor((segment+1)*count/8)-1;
    const k = Math.min(right-left+1, 5), middle = (left+right)/2;
    const candidates = Array.from({length:k}, (_,i) => left + (k===1 ? 0 : Math.floor(i*(right-left)/(k-1))));
    candidates.sort((a,b) => Math.abs(a-middle)-Math.abs(b-middle) || a-b);
    for (const index of candidates) {
      // Seek just inside the requested frame, avoiding exact boundary rounding.
      const time = Math.min(duration-0.00001, (index+0.2)*duration/count);
      await waitEvent(video, 'seeked', () => { video.currentTime = time; });
      const thumb = qualityThumbnail(video);
      if (!thumb || thumbnails.some(other => similar(thumb, other))) continue;
      progress(segment+1);
      const result = await score(video,index*duration/count,segment+1);
      if (result.rot > bestRot) {
        peakImage = canvasFrame(video, 480).toDataURL('image/jpeg', 0.82);
        bestRot = result.rot;
      }
      if (result.defect > bestDefect) {
        peakDefectImage = canvasFrame(video, 480).toDataURL('image/jpeg', 0.82);
        bestDefect = result.defect;
      }
      thumbnails.push(thumb);
      rows.push({...result, seconds:index*duration/count});
      break;
    }
    if (rows.length !== segment+1) throw Error('这一时段没有足够清晰且有变化的画面，请让单颗苹果缓慢滚动后重拍。');
  }
  return {rows, peakImage, peakDefectImage};
}
