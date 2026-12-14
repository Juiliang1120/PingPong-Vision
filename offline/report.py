"""Standalone, script-free local verification summary."""
from html import escape


STATUS = {"verified": "逐格核對通過", "review": "需要檢查",
          "interrupted": "已中斷", "failed": "未完成"}


def write_report(out, d, filename=""):
    source = d.get("source", {})
    video = source.get("video", {})
    expected = source.get("raw_declared_frames")
    pct = d["processed_percent"]
    fps = d.get("mean_playback_fps")
    label = STATUS[d["status"]]
    color = "#096446" if d["status"] == "verified" else "#9e470c"
    cards = [
        ("原始軌宣告格數", expected or "未知"),
        ("成功處理", d["processed"]),
        ("對應播放 PTS", d["paired"]),
        ("處理數／宣告數", f"{pct:.4f}%" if pct is not None else "未知"),
    ]
    stats = "".join(f"<div><dt>{name}</dt><dd>{value}</dd></div>" for name, value in cards)
    lo, hi = d.get("min_interval"), d.get("max_interval")
    cadence = "無法確認"
    if lo and hi:
        cadence = f"每格 {lo} 秒" if lo == hi else f"{lo} 至 {hi} 秒，間距有變化"
    rows = [
        ("時間軸核對工具", source.get("reference_engine", "未知")),
        ("原生影像", f"{video.get('width','?')} × {video.get('height','?')}  ·  {video.get('codec_name','?')}  ·  {video.get('pix_fmt','?')}"),
        ("平均播放影格率", f"{fps:.4f} FPS" if fps else "無法確認"),
        ("相鄰播放 PTS 間距", cadence),
        ("原始軌首末 PTS", f"{d.get('first_raw_pts')} → {d.get('last_raw_pts')}　基準 {source.get('raw_base')}" if d.get('first_raw_pts') is not None else "未知"),
        ("播放首末 PTS", f"{d.get('first_pts')} → {d.get('last_pts')}　基準 {video.get('time_base')}" if d.get('first_pts') is not None and d.get('last_pts') is not None else "未知"),
        ("原始軌解碼格數", d["decoded"]),
        ("播放參照格數", source.get("playback_frames", "未知")),
        ("已解碼但處理失敗", d["failed_frames"]),
        ("相對來源宣告短缺", d["missing_raw"] if d["missing_raw"] is not None else "未知"),
        ("音訊", f"{len(source.get('audio',[]))} 條音軌 · {source.get('audio_packets',0)} 個封包" if video else "未知"),
        ("含核對總耗時", f"{d['elapsed_seconds']:.2f} 秒"),
        ("全流程處理速度", f"{d['end_to_end_fps']:.2f} 格／秒"),
    ]
    table = "".join(f"<tr><th>{key}</th><td>{escape(str(value))}</td></tr>" for key,value in rows)
    issues = "、".join(f"{escape(k)} × {n}" for k,n in d["issues"].items())
    if d["status"] == "failed":
        label = escape(d.get("error_stage", "處理")) + "失敗"
        note = escape(d.get("error", "無法完成解碼。"))
        if not d["decoded"]:
            stats = table = ""
            note += "<br>未完成任何影格。請重新執行 Start.command 選取影片。"
    elif d["status"] == "interrupted":
        note = "本次已取消，僅保留中斷前的資料。"
    elif not issues:
        note = "所有原始格均已處理，並成功對上播放參照。"
    else:
        note = "請查看異常紀錄。<br>"+issues
    if source.get("reference_engine") == "PyAV":
        note += "<br>已改用 PyAV 建立播放參照，缺少獨立 FFprobe 核對，未列為通過。"
    if source.get("probe_diagnostic"):
        note += "<br>"+escape(source["probe_diagnostic"])
    details = f"<dl>{stats}</dl><section><h2>影像與時間軸</h2><table>{table}</table></section>" if table else ""
    files = [("frames.csv", "逐格資料"), ("playback.csv", "播放參照"), ("audio.csv", "音訊封包"),
             ("issues.csv", "異常紀錄"), ("report.json", "JSON 報告"), ("結果.txt", "文字摘要")]
    links = "".join(f'<a href="{name}">{title}</a>' for name, title in files if (out/name).is_file())
    html = f"""<!doctype html><html lang="zh-TW"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'">
<title>逐格解碼驗收 · PingPong Vision</title>
<style>
*{{box-sizing:border-box}} body{{margin:0;background:#f3f5f7;color:#16283b;font:16px/1.55 -apple-system,BlinkMacSystemFont,"PingFang TC",sans-serif}}
main{{max-width:940px;margin:auto;padding:5vw 4vw}} header,dt,footer{{color:#496077;font-size:14px}} header{{letter-spacing:1px;font-weight:600}}
h1{{font-size:clamp(26px,4vw,38px);margin:.35em 0;color:{color}}}h2{{font-size:20px;margin:0 0 10px}}
dl{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}}dl div,section{{background:white;border-radius:16px;padding:18px}}
dd{{font-size:clamp(19px,2.2vw,26px);margin:4px 0;font-variant-numeric:tabular-nums;font-weight:650}}
p,td{{overflow-wrap:anywhere}}table{{width:100%;border-collapse:collapse}}th,td{{text-align:left;padding:8px;border-top:1px solid #e2e8ef;font-weight:400}}th{{color:#496077;width:40%}}
footer{{margin:22px 0}}a{{display:inline-block;color:#145990;margin:0 18px 8px 0}}
@media(max-width:760px){{dl{{grid-template-columns:repeat(2,1fr)}}}}@media print{{main{{padding:0}}}}
</style><main><header>PINGPONG VISION　/　PHASE 2A.2</header>
<h1>{label}</h1><p><b>{escape(filename)}</b></p><p>{note}</p>{details}
<p>{d['capture_note']} 全流程處理速度會受電腦效能影響，離線解碼不依播放速度抽格。</p>
<footer>這份報告只核對解碼與時間資料，尚未執行球路、擊球或姿態辨識。</footer>
{links}</main></html>"""
    if d.get("analysis") == "orange":
        html = html.replace("PHASE 2A.2", "PHASE 2B").replace(
            "這份報告只核對解碼與時間資料，尚未執行球路、擊球或姿態辨識。",
            '此處只驗收解碼與時間軸，橘球結果請另見 <a href="ball.json">統計</a><a href="ball.csv">逐格辨識</a>。')
    if d.get("ball_counts"):
        counts = d["ball_counts"]
        text = (f'<section><h2>橘球辨識</h2>觀測 {counts["observed"]} 格　推估 {counts["estimated"]} 格　'
                f'未辨識 {counts["missing"]} 格　失敗 {counts["error"]} 格'
                '<p>觀測格數是演算法選中的格數，可能包含誤判。只有具備標註的影片才能計算辨識準確度。</p></section>')
        html = html.replace("<footer>此處只驗收解碼與時間軸，橘球結果請另見",text+"<footer>橘球結果請另見")
    (out/"驗收報告.html").write_text(html, encoding="utf8")
