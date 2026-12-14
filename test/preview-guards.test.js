import { expect, test } from "bun:test";
import { MotionCheck, globalShift } from "../public/js/scene-motion.js";
import { Pipeline } from "../public/js/pipeline.js";
import { Players } from "../public/js/players.js";
import { focusPlayers, regionalPoses } from "../public/js/player-selection.js";

const w=320, h=180;
function texture(offset=0) {
  const data=new Uint8Array(w*h);
  for(let i=0;i<data.length;i++){
    const x=i%w+offset, y=Math.floor(i/w);
    data[i]=30+((x*37+y*17+x*y*5)%170);
  }
  return data;
}
test("local motion, low texture and exposure alone cannot establish camera shake",()=>{
  const bg=texture();
  const local=bg.slice();
  for(let y=0;y<h;y++) local.fill(235,y*w+90,y*w+205);
  expect(globalShift(bg,local,w,h)).toBe(false);
  expect(globalShift(bg,bg.map(x=>x+35),w,h)).toBe(false);
  expect(globalShift(new Uint8Array(w*h),bg,w,h)).toBe(false);
});
test("8 fps preview requires repeated broad translation and recovers on time",()=>{
  const check=new MotionCheck();
  const f=[texture(),texture(3),texture(6)];
  const step=(a,b,t)=>check.update({prev1:f[b],prev2:f[a],frames:3,w,h},t);
  expect(step(0,1,0)).toBe(false);
  expect(step(1,2,0.125)).toBe(true);
  expect(step(2,2,0.25)).toBe(true);
  expect(step(2,2,0.375)).toBe(false);
  expect(step(0,1,0.5)).toBe(false);
  expect(step(1,2,1.5)).toBe(false);
});
test("over 120 moving bright blobs no longer trigger the preview shake gate",()=>{
  const pipe = new Pipeline({verifyMotion:true,procWidth:w});
  pipe.setVideoSize(w,h);
  pipe.setCalibration([{x:40,y:140},{x:60,y:90},{x:260,y:90},{x:280,y:140}]);
  for (let f=0;f<8;f++) {
    const rgba=new Uint8ClampedArray(w*h*4);
    for(let y=10;y<80;y+=6) for(let x=10+f%3*3;x<w-10;x+=12){
      rgba.fill(250,(y*w+x)*4,(y*w+x+2)*4);
    }
    const {cands}=pipe.processPixels(rgba,f/8);
    if(f>=2) expect(cands.length).toBe(120);
    expect(pipe.snapshot(f/8).calibrationIssue).toBe(null);
  }
});

const anchors=[{x:70,y:70,color:[50,90,45]}, {x:255,y:70,color:[170,175,160]}];
function pose(x,y=70,length=40) {
  const lm=Array.from({length:33},()=>({x,y:y+length*2,v:1}));
  for (const i of [11,12,23,24]) lm[i]={x:x+(i%2?10:-10),y:y+(i<20?-0.25:0.75)*length,v:1};
  return lm;
}
const pixels={w,h,k:1,rgba:new Uint8ClampedArray(w*h*4)};
function paint(x,color) {
  for(let j=65;j<=75;j++) for(let i=x-5;i<=x+5;i++) pixels.rgba.set(color,(j*w+i)*4);
}
test("selected players stay on their sides and ignore neighbours, even after occlusion",()=>{
  const p=new Players();
  p.targets=anchors;
  paint(70,anchors[0].color);
  paint(255,anchors[1].color);
  paint(279,[15,50,170]);
  const a=pose(70), b=pose(255), neighbour=pose(279), ref=pose(160);
  p.update(0,[neighbour,ref,b,a],null,pixels);
  expect(p.near.landmarks).toBe(a);
  expect(p.far.landmarks).toBe(b);
  p.update(0.125,[neighbour,a],null,pixels);
  expect(p.far.landmarks).toBeNull();
  expect(p.state().far.offscreen).toBe(true);
  p.update(2,[ref,pose(255,70,14)],null,pixels);
  expect(p.near.landmarks).toBeNull();
  expect(p.landmarksAt("near",2)).toBeNull();
  expect(p.far.landmarks).toBeNull();
  p.update(2.5,[b,a],null,pixels);
  expect(p.far.landmarks).toBe(b);
  paint(75,anchors[0].color);
  p.update(2.6,[a,pose(75)],null,pixels);
  expect(p.near.landmarks).toBeNull();
  expect(p.landmarksAt("near",2)).toBeNull();
});
test("the pose mask keeps the two selected areas and excludes the middle",()=>{
  const rects=[], source={};
  let draw;
  const ctx={canvas:{width:w,height:h},fillRect(){},save(){},restore(){},beginPath(){},
    rect(x,y,width,height){rects.push([x,x+width]);},clip(){},drawImage(input){draw=input;}};
  focusPlayers(ctx,source,anchors,[{},{}],w,h,0);
  expect(draw).toBe(source);
  const covers=x=>rects.some(([lo,hi])=>x>=lo&&x<hi);
  expect([70,160,255].map(covers)).toEqual([true,false,true]);
});
test("shirt colours follow a change of ends but locations stay fixed",()=>{
  const p=new Players();
  p.targets=anchors.map(a=>({...a}));
  p.swap();
  expect(p.targets[0]).toEqual({...anchors[0],color:anchors[1].color});
  expect(p.targets[1]).toEqual({...anchors[1],color:anchors[0].color});
});
test("regional inference restores coordinates after scaling and edge padding",()=>{
  const ctx={canvas:{width:w/2,height:h/2},fillRect(){},drawImage(){}};
  const model={detect(canvas,time,width,height){
    expect(canvas.width).toBe(Math.round(width/2));
    expect(height).toBe(h);
    return [pose(Math.floor(width/2))];
  }};
  const results=regionalPoses(ctx,model,{},anchors,[{},{}],w,h,0);
  expect(results).toEqual([pose(70),pose(255)]);
});
