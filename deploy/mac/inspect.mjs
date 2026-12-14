// Local input audit only. No access to the browser, app server or network.
import { mkdtempSync, statSync } from "node:fs";
import { join } from "node:path";
const [, , ffprobe, video, reports] = process.argv;
if (!ffprobe || !video || !reports) throw Error("Expected ffprobe path, input and report directory");
const start = performance.now();
const src = statSync(video);
const dir = mkdtempSync(join(reports, new Date().toISOString().replace(/[:.]/g, "-") + "-"));
const base = [ffprobe, "-v", "error", "-protocol_whitelist", "file", "-f", "mov"];
const probe = Bun.spawnSync([...base, "-show_entries",
  "stream=index,codec_type,codec_name,width,height,time_base,start_pts,avg_frame_rate,r_frame_rate,nb_frames,duration:stream_side_data=rotation:format=duration,size",
  "-of", "json", video]);
if (probe.exitCode || probe.stderr.length) throw Error("無法讀取 QuickTime 規格，請檢查來源檔案。");
const info = JSON.parse(probe.stdout.toString());
const v = info.streams.find(s => s.codec_type === "video");
if (!v) throw Error("沒有視訊流");
const [n,d] = v.time_base.split("/").map(Number);
if (!(n > 0 && d > 0)) throw Error("缺少有效時間基準");
const audio = info.streams.filter(s => s.codec_type === "audio").map(s => s.codec_name);
const expected = Number(v.nb_frames) || null;
console.log(v.codec_name, v.width+"×"+v.height, "平均影格率", v.avg_frame_rate, "音訊", audio.join(", ") || "無");
const output = Bun.file(join(dir, "frames.csv")).writer();
output.write("index,pts,time_base,seconds\n");
const child = Bun.spawn([...base, "-select_streams", "v:0", "-show_frames",
  "-show_entries", "frame=pts:frame_side_data=", "-of", "compact=p=1:nk=0", video],
  {stdout:"pipe", stderr:"pipe"});
const errors = (async () => {
  let bytes = 0;
  for await (const chunk of child.stderr) bytes += chunk.length;
  return bytes;
})();
let decoded=0, missing=0, duplicate=0, reversed=0, first=null, last=null, min=null, max=null;
function record(line) {
  if (!line.startsWith("frame|") && line !== "frame") return;
  const raw = /\|pts=(-?\d+)(?:\||$)/.exec(line)?.[1];
  const pts = raw == null ? null : BigInt(raw);
  if (pts === null) missing++;
  else {
    first ??= pts;
    if (last !== null) {
      const delta = Number(pts-last);
      if (delta === 0) duplicate++;
      if (delta < 0) reversed++;
      min = Math.min(min ?? delta, delta);
      max = Math.max(max ?? delta, delta);
    }
    last = pts;
  }
  output.write([decoded++,raw ?? "",v.time_base,pts == null ? "" : (Number(pts)*n/d).toFixed(9)].join(",")+"\n");
  if (decoded%600 === 0) console.log("已解碼", decoded, "/", expected ?? "未知");
}
let pending="";
for await (const chunk of child.stdout) {
  const lines=(pending+Buffer.from(chunk).toString("latin1")).split("\n");
  pending=lines.pop();
  for (const line of lines) record(line);
}
record(pending);
await output.end();
const code=await child.exited, errorBytes=await errors;
const end=statSync(video);
const changed=src.size !== end.size || src.mtimeMs !== end.mtimeMs;
const clean=code===0 && !errorBytes && !changed && decoded>0 && !(missing||duplicate||reversed);
const ok=clean && decoded===expected;
const result=ok ? "影格數與 PTS 順序核對通過" :
  clean && !expected ? "缺少容器影格數，無法確認完整率" : "需檢查解碼、影格數或 PTS 異常";
const elapsed=(performance.now()-start)/1000;
const fps=first!==null && last>first && !missing && !duplicate && !reversed ?
  (decoded-1)*d/(Number(last-first)*n) : null;
const facts={result, declaredCapture:{lens:"1×",fps:120,source:"使用者提供，非中繼資料驗證"},
  video:v,audio,bytes:src.size,expected,decoded,missing,duplicate,reversed,
  firstPTS:first?.toString(),lastPTS:last?.toString(),minDeltaTicks:min,maxDeltaTicks:max,
  playbackFps:fps,changed,exitCode:code,errorBytes,elapsedSeconds:elapsed,decodeFps:decoded/elapsed};
await Bun.write(join(dir,"report.json"), JSON.stringify(facts,null,2)+"\n");
const note=[
  result, "拍攝條件由使用者提供 • 1×、120 FPS",
  "視訊 "+v.codec_name+" "+v.width+"×"+v.height+"　音訊 "+(audio.join(", ") || "無"),
  "容器格數 "+(expected??"未知")+"　已解碼 "+decoded+"　時間基準 "+v.time_base,
  "PTS 缺失 "+missing+"　相鄰相同 "+duplicate+"　倒退 "+reversed,
  "相鄰間距 "+(min??"未知")+" 至 "+(max??"未知")+" ticks",
  "依 PTS 計算的平均播放 FPS "+(fps?.toFixed(3)??"未知"),
  "影片檢查耗時 "+elapsed.toFixed(2)+" 秒　平均解碼 FPS "+(decoded/elapsed).toFixed(2),
  "檢查僅涵蓋首條視訊流與音軌資訊。尚未驗證實拍時鐘、慢動作區間、球速、球路辨識或音畫同步。"
].join("\n");
await Bun.write(join(dir,"結果.txt"), note+"\n");
console.log(note, "\n報告位置", dir);
if (!ok) process.exitCode=2;
