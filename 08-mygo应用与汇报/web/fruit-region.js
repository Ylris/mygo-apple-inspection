// Draft a fruit outline from a connected foreground component. The operator
// confirms or redraws the ellipse before using the photograph for grading.
export function suggestRegion(pixels) {
  const {data,width:w,height:h} = pixels;
  const sw = Math.min(150,w), sh = Math.max(1,Math.round(h*sw/w));
  const grid = new Uint8Array(sw*sh);
  const at = (x,y) => 4*(Math.min(h-1,Math.floor(y*h/sh))*w + Math.min(w-1,Math.floor(x*w/sw)));
  const border = [0,1,2].map(channel => {
    const values = [];
    for (let i=0;i<16;i++) {
      const x=Math.floor((i+.5)*sw/16), y=Math.floor((i+.5)*sh/16);
      for (const [xx,yy] of [[x,0],[x,sh-1],[0,y],[sw-1,y]]) values.push(data[at(xx,yy)+channel]);
    }
    values.sort((a,b)=>a-b); return values[Math.floor(values.length/2)];
  });
  for (let y=0;y<sh;y++) for (let x=0;x<sw;x++) {
    const i=at(x,y), r=data[i],g=data[i+1],b=data[i+2];
    const chroma=Math.max(r,g,b)-Math.min(r,g,b);
    const gap=Math.hypot(r-border[0],g-border[1],b-border[2]);
    grid[y*sw+x] = gap>43 && (chroma>17 || (Math.min(r,g,b)>32 && Math.max(r,g,b)<213)) ? 1:0;
  }
  const queue = new Int32Array(grid.length);
  let best = null, bestScore=0;
  for (let i=0;i<grid.length;i++) {
    if (!grid[i]) continue;
    queue[0]=i;grid[i]=0;
    let read=0, end=1, minx=sw,maxx=0,miny=sh,maxy=0;
    while(read<end) {
      const j=queue[read++], x=j%sw,y=Math.floor(j/sw);
      minx=Math.min(minx,x);maxx=Math.max(maxx,x);miny=Math.min(miny,y);maxy=Math.max(maxy,y);
      for(const next of [x>0?j-1:-1,x+1<sw?j+1:-1,y>0?j-sw:-1,y+1<sh?j+sw:-1]) {
        if (next>=0 && grid[next]) {grid[next]=0;queue[end++]=next;}
      }
    }
    const width=(maxx-minx+1)/sw, height=(maxy-miny+1)/sh;
    const cx=(maxx+minx+1)/(2*sw),cy=(maxy+miny+1)/(2*sh);
    const fill=end/((maxx-minx+1)*(maxy-miny+1));
    const score=end/(1+3*Math.hypot(cx-.5,cy-.5));
    if (end<.028*grid.length || end>.9*grid.length || width<.1 || height<.1 || fill<.32 || score<=bestScore) continue;
    bestScore=score;best={x:cx,y:cy,rx:width/2,ry:height/2};
  }
  return {automatic:!!best, region:best || {x:.5,y:.5,rx:.32,ry:.34}};
}

export function srgbToLab(rgb) {
  const [r,g,b]=rgb.map(v=>{v/=255;return v<=.04045 ? v/12.92:((v+.055)/1.055)**2.4;});
  const f=v=> v>216/24389 ? Math.cbrt(v) : (24389/27*v+16)/116;
  const x=f((.4124564*r+.3575761*g+.1804375*b)/.95047);
  const y=f(.2126729*r+.7151522*g+.072175*b);
  const z=f((.0193339*r+.119192*g+.9503041*b)/1.08883);
  return {L:116*y-16, a:500*(x-y), b:200*(y-z)};
}

export function measureRegion(pixels,region) {
  const {width:w,height:h,data}=pixels;
  const radiusX=.82*region.rx*w,radiusY=.82*region.ry*h;
  const cx=region.x*w,cy=region.y*h;
  const hist=[new Uint32Array(256),new Uint32Array(256),new Uint32Array(256)];
  let count=0;
  for(let y=Math.max(0,Math.floor(cy-radiusY));y<Math.min(h,cy+radiusY);y++)
    for(let x=Math.max(0,Math.floor(cx-radiusX));x<Math.min(w,cx+radiusX);x++) {
      if (((x+.5-cx)/radiusX)**2+((y+.5-cy)/radiusY)**2>1) continue;
      const k=4*(y*w+x),r=data[k],g=data[k+1],b=data[k+2];
      if (Math.min(r,g,b)>244 || Math.max(r,g,b)<14) continue;
      hist[0][r]++;hist[1][g]++;hist[2][b]++;count++;
    }
  if (count<24) return null;
  const rgb=hist.map(channel=>{
    let n=0;for(let v=0;v<256;v++) {n+=channel[v];if(n>=count/2)return v;}
  });
  return {rgb,...srgbToLab(rgb), widthFraction:2*region.rx, count};
}
