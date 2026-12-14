// Target colours are local, coarse shirt samples. Never persisted to disk.
import { mid, dist } from "./geom.js";

export function shirt(rgba,w,h,x,y) {
  const channels=[[],[],[]];
  const step = Math.max(1,Math.round(Math.min(w,h)/180));
  for (let j=-2;j<=2;j++) for (let i=-2;i<=2;i++) {
    const u=Math.round(x)+step*i, v=Math.round(y)+step*j;
    if (u<0 || v<0 || u>=w || v>=h) continue;
    const k=(v*w+u)*4;
    channels.forEach((c,index)=>c.push(rgba[k+index]));
  }
  if (!channels[0].length) return null;
  return channels.map(c=>c.sort((a,b)=>a-b)[c.length>>1]);
}

export function samplePlayer(source,point,w,h) {
  const canvas=document.createElement("canvas");
  canvas.width=25;
  canvas.height=25;
  const r=Math.min(w,h)*0.035;
  const ctx=canvas.getContext("2d");
  ctx.drawImage(source,point.x-r,point.y-r,2*r,2*r,0,0,25,25);
  return {...point, color:shirt(ctx.getImageData(0,0,25,25).data,25,25,12,12)};
}

// Separate views give each player their own detection candidates. Pad the
// edges instead of stretching the crop, then undo the offset in source pixels.
export function regionalPoses(ctx, model, source, targets, players, w, h, t) {
  const width = Math.max(1,Math.round(Math.min(w*0.45,dist(...targets)*0.76)));
  const scale = ctx.canvas.height/h;
  const outWidth = Math.max(1,Math.round(width*scale));
  if (ctx.canvas.width !== outWidth) ctx.canvas.width = outWidth;
  return targets.flatMap((home,i)=>{
    const p = players[i];
    const live = p.targetCenter && t>=p.seenT && t-p.seenT<0.65;
    const center = live ? p.targetCenter.x*0.7+home.x*0.3 : home.x;
    const left = Math.round(center-width/2);
    ctx.fillStyle = "#252525";
    ctx.fillRect(0,0,outWidth,ctx.canvas.height);
    ctx.drawImage(source,-left*outWidth/width,0,w*outWidth/width,ctx.canvas.height);
    return model.detect(ctx.canvas,t*1000,width,h).map(lm =>
      lm.map(pt => ({...pt,x:pt.x+left})));
  });
}

// Mask only the pose input. The ball detector continues to see the entire frame.
// This keeps background players from consuming both MediaPipe slots.
export function focusPlayers(ctx,source,targets,players,w,h,t) {
  const scale = ctx.canvas.width/w;
  ctx.fillStyle="#252525";
  ctx.fillRect(0,0,ctx.canvas.width,ctx.canvas.height);
  ctx.save();
  ctx.beginPath();
  for (let i=0;i<2;i++) {
    const p=players[i], home=targets[i];
    const live=p.targetCenter && t-p.seenT < 0.65;
    const c=live ? p.targetCenter : home;
    const radius=Math.min(w*0.23,dist(...targets)*0.38);
    const x=(c.x*0.7+home.x*0.3)*scale;
    ctx.rect(x-radius*scale,0,2*radius*scale,ctx.canvas.height);
  }
  ctx.clip();
  ctx.drawImage(source,0,0,ctx.canvas.width,ctx.canvas.height);
  ctx.restore();
  return ctx.canvas;
}

function appearance(a,b) {
  if (!a || !b) return 0;
  const delta=a.map((v,i)=>v-b[i]);
  const light=(delta[0]+delta[1]+delta[2])/3;
  return Math.hypot(...delta.map(d=>d-light),0.65*light);
}

export function selectPlayers(poses,targets,players,t,pixels) {
  const spacing=dist(...targets);
  const result=[null,null];
  const choices=[[],[]];
  for (const lm of poses) {
    if (![11,12,23,24].every(i=>lm[i]?.v>=0.6)) continue;
    const shoulders=mid(lm[11],lm[12]), hips=mid(lm[23],lm[24]);
    const torso=dist(shoulders,hips);
    const chest=mid(shoulders,mid(shoulders,hips));
    const {rgba,w,h,k}=pixels;
    const color=shirt(rgba,w,h,chest.x/k,chest.y/k);
    for (let i=0;i<2;i++) {
      const home=targets[i], p=players[i], age=t-p.seenT;
      const recent=p.targetCenter && age>=0 && age<0.7;
      const anchor=recent ? p.targetCenter : home;
      const displacement=dist(anchor,chest)/spacing;
      const shade=appearance(home.color,color);
      // Require a close initial match or reacquisition, then follow the torso.
      if (torso<0.06*h*k || dist(home,chest)>spacing*0.48 ||
          displacement>(recent ? Math.min(0.36,0.13+age*0.55) : 0.26) ||
          shade>85 || (p.targetSize && (torso<p.targetSize*0.62 || torso>p.targetSize*1.65))) continue;
      choices[i].push({lm,chest,torso,cost:displacement+shade/350});
    }
  }
  choices.forEach((list,i)=>{
    list.sort((a,b)=>a.cost-b.cost);
    // Ambiguous detections stay empty instead of switching identity.
    if (!list.length || (list[1] && list[1].cost-list[0].cost<0.04)) return;
    const best=list[0];
    players[i].targetCenter=best.chest;
    players[i].targetSize ??= best.torso;
    result[i]=best.lm;
  });
  return result;
}
