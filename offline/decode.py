"""Phase 2A local audit. No network, server, sampling, resizing or playback clock."""
import argparse
from collections import Counter
import csv
from datetime import datetime
import json
from pathlib import Path
import platform
import resource
import sys
import tempfile
import time

import av
from source import Source, native_crc
from report import write_report


def seconds(t):
    return "" if t is None else f"{float(t):.12f}"


def identity(path):
    s = path.stat()
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns


def audit(path, out, *, probe="ffprobe", stream=None, threads=2, visit=None, ball=False, cancelled=None):
    """visit(sample) receives a native PyAV VideoFrame and its two clocks synchronously."""
    start = time.monotonic()
    initial = identity(path)
    errors = Counter()
    data = dict(status="running", bytes=initial[2], decoded=0, processed=0, failed_frames=0,
                paired=0, missing_raw=0, issues=errors, capture_clock=None, threads=threads,
                capture_note="PTS 表示媒體時間。未驗證實際拍攝時鐘或慢動作區間，禁止據此換算真實球速。",
                system=platform.system(), machine=platform.machine(), pyav=av.__version__,
                libavcodec=av.library_versions["libavcodec"])
    if ball:
        data["analysis"] = "orange"
    last_progress = start

    def save():
        tmp = out / ".report.tmp"
        tmp.write_text(json.dumps(data, ensure_ascii=True, indent=2)+"\n", encoding="utf8")
        tmp.replace(out / "report.json")

    def progress(stage, n, total, since, phase):
        nonlocal last_progress
        if cancelled and cancelled():
            raise KeyboardInterrupt
        now = time.monotonic()
        if n == 1 or now-last_progress >= 2:
            if ball:
                data.update(phase=phase, stage=stage, progress=n, progress_total=total, stage_fps=n/max(now-since, 1e-6))
            last_progress = now
            print(f"{stage} {n:,} / {total or '未知'} 格　{n/max(now-since, 1e-6):.1f} 格/秒", flush=True)
            save()

    save()
    with (out / "issues.csv").open("w", newline="") as log, (out / "frames.csv").open("w", newline="") as f:
        issues = csv.writer(log)
        issues.writerow(["issue", "index", "offset", "playback_index", "detail"])

        def issue(name, index=None, pos=None, ref=None, detail=None):
            errors[name] += 1
            issues.writerow([name, index, pos, ref, detail])

        csvout = csv.writer(f)
        csvout.writerow(["index", "pts", "time_base", "seconds", "raw_pts", "raw_time_base",
                         "raw_seconds", "raw_duration", "offset", "playback_index", "width", "height",
                         "pixel_format", "rotation", "key_frame", "luma_crc32", "status"])
        first = prev = prev_raw = offset = None
        min_step = max_step = None
        finished = False
        stage = "建立本機索引"
        try:
            with Source(path, out, probe, stream, threads, issue) as src:
                data["source"] = src.info
                stage = "讀取影片規格"
                src.metadata()
                video = src.info["video"]
                declared = int(video.get("nb_frames") or 0) or None
                print(f"{video['codec_name']} {video['width']}×{video['height']}　"
                      f"平均播放率 {video.get('avg_frame_rate')}　音軌 {len(src.info['audio'])} 條")
                stage = "建立播放參照"
                src.index_playback(lambda n: progress("① 核對播放時間軸", n, declared, start, 1))
                stage = "原尺寸逐格解碼"
                begin = time.monotonic()
                data["index_seconds"] = begin-start
                for sample in src.frames():
                    i, frame, pos = sample.index, sample.frame, sample.position
                    data["decoded"] += 1
                    raw, pts = sample.raw_time, sample.playback_time
                    if i == 0:
                        data["rotation"] = frame.rotation
                        data["first_raw_pts"] = frame.pts
                        data["first_pts"] = sample.playback_pts
                    data.update(last_pts=sample.playback_pts, last_raw_pts=frame.pts)
                    if raw is None:
                        issue("missing_raw_pts", i, pos)
                    elif prev_raw is not None and raw <= prev_raw:
                        issue("duplicate_raw_pts" if raw == prev_raw else "reversed_raw_pts", i, pos)
                    if pts is None:
                        issue("missing_playback_pts", i, pos)
                    else:
                        data["paired"] += 1
                        if first is None:
                            first = pts
                        if prev is not None:
                            step = pts-prev
                            if step <= 0:
                                issue("duplicate_pts" if step == 0 else "reversed_pts", i, pos)
                            min_step = step if min_step is None else min(step, min_step)
                            max_step = step if max_step is None else max(step, max_step)
                        if raw is not None:
                            if offset is None:
                                offset = pts-raw
                            if pts-raw != offset:
                                issue("timeline_change", i, pos)
                    prev, prev_raw = pts, raw
                    status = "ok"
                    crc = None
                    if frame.is_corrupt or frame.decode_error_flags:
                        status = "corrupt_frame"
                        issue(status, i, pos, detail=frame.decode_error_flags)
                    else:
                        try:
                            crc = native_crc(frame)
                            if visit:
                                visit(sample)
                        except Exception as exc:
                            status = "processing_error"
                            issue(status, i, pos, detail=type(exc).__name__)
                    data["processed" if status == "ok" else "failed_frames"] += 1
                    csvout.writerow([i, sample.playback_pts, sample.playback_base, seconds(pts), frame.pts,
                                     frame.time_base, seconds(raw), frame.duration, pos, sample.playback_index,
                                     frame.width, frame.height, frame.format.name, frame.rotation,
                                     int(frame.key_frame), crc, status])
                    progress("② 原尺寸逐格搜尋橘球" if ball else "② 原尺寸逐格解碼", i+1, src.info["raw_declared_frames"], begin, 2)
                data["decode_seconds"] = time.monotonic()-begin
                data["decode_fps"] = data["decoded"]/max(1e-6, data["decode_seconds"])
                expected = src.info["raw_declared_frames"]
                counts = [expected, src.info["raw_packets"], src.info["playback_frames"],
                          data["decoded"], data["processed"], data["paired"]]
                if declared:
                    counts.append(declared)
                if not expected or len(set(counts)) != 1:
                    issue("count_unverified", detail="/".join(map(str, counts)))
                finished = True
        except KeyboardInterrupt:
            issue("interrupted")
        except Exception as exc:
            issue("fatal", detail=type(exc).__name__)
            data["error_stage"] = stage
            reason = str(exc).replace(str(path), "<影片>").replace(str(out), "<報告目錄>")
            if isinstance(exc, PermissionError):
                reason = "無法讀取檔案，請確認終端機有權讀取影片所在的資料夾。"
            elif isinstance(exc, av.error.InvalidDataError):
                reason = "無法辨識影片資料，請確認檔案已完整下載，並可在 QuickTime 中播放。"
            data["error"] = f"{type(exc).__name__}　{reason[:500]}"
        try:
            if identity(path) != initial:
                issue("source_changed")
        except OSError:
            issue("source_unavailable")
    info = data.get("source", {})
    expected = info.get("raw_declared_frames")
    data["missing_raw"] = max(0, expected-data["decoded"]) if expected and finished else None
    data["processed_percent"] = (100*data["processed"]/expected
                                 if expected and data["processed"] <= expected else None)
    data["elapsed_seconds"] = time.monotonic()-start
    data["end_to_end_fps"] = data["processed"]/data["elapsed_seconds"]
    usage = resource.getrusage(resource.RUSAGE_SELF)
    data["python_peak_mib"] = usage.ru_maxrss/(1048576 if sys.platform == "darwin" else 1024)
    data["min_interval"] = str(min_step) if min_step is not None else None
    data["max_interval"] = str(max_step) if max_step is not None else None
    data["initial_playback_offset"] = str(offset) if offset is not None else None
    if first is not None and prev is not None and prev>first and data["paired"] == data["decoded"] and min_step>0:
        data["mean_playback_fps"] = float((data["decoded"]-1)/(prev-first))
    data["status"] = ("interrupted" if errors.get("interrupted") else "failed" if not finished
                      else "review" if errors else "verified")
    for key in ("phase","stage","progress","progress_total","stage_fps"):
        data.pop(key, None)
    save()
    result = {"verified":"通過逐格解碼與雙時間軸核對", "review":"需檢查，未通過完整核對",
              "interrupted":"使用者已中斷，報告不完整", "failed":"讀取或解碼失敗，報告不完整"}
    pct = data["processed_percent"]
    speed = data.get("mean_playback_fps")
    summary = [
        ("PingPong Vision • Phase 2B　" if ball else "PingPong Vision • Phase 2A.2　")+result[data["status"]],
        f"來源宣告 {expected or '未知'} 格　播放參照 {info.get('playback_frames',0)} 格",
        f"已解碼 {data['decoded']} 格　處理成功 {data['processed']} 格　對上播放 PTS {data['paired']} 格",
        f"已解碼但處理失敗 {data['failed_frames']} 格　來源短缺 {data['missing_raw'] if data['missing_raw'] is not None else '未知'} 格",
        "處理數／宣告數 "+(f"{pct:.4f}%" if pct is not None else "無法判定"),
        "依 PTS 的平均播放 FPS "+(f"{speed:.4f}" if speed else "無法判定"),
        f"含核對耗時 {data['elapsed_seconds']:.2f} 秒　全流程平均 {data['end_to_end_fps']:.2f} 格/秒",
        f"音軌 {len(info.get('audio',[]))} 條　音訊封包 {info.get('audio_packets',0)} 個，原檔保留",
        data["capture_note"], "橘球結果另見 ball.json 和 ball.csv。核對通過只代表解碼與時間資料完整。" if ball else "本次僅驗收解碼與時間軸。未執行桌球或姿態辨識。",
    ]
    if errors:
        summary.append("異常項目見 issues.csv　"+str(dict(errors)))
    if "error" in data:
        summary.append(data["error_stage"]+"失敗　"+data["error"])
    if info.get("probe_diagnostic"):
        summary.append(info["probe_diagnostic"])
    text = "\n".join(summary)+"\n"
    (out/"結果.txt").write_text(text, encoding="utf8")
    write_report(out, data, path.name)
    print(text, flush=True)
    return data


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("movie", type=Path)
    ap.add_argument("--reports", type=Path, default=Path.home()/"PingPong-Vision-Reports")
    ap.add_argument("--open-report", action="store_true", help="macOS: open the local HTML report")
    ap.add_argument("--ffprobe", default="ffprobe")
    ap.add_argument("--stream", type=int, help="absolute video stream index")
    ap.add_argument("--threads", type=int, choices=range(1, 9), default=2)
    args = ap.parse_args()
    path = args.movie.expanduser().resolve()
    if not path.is_file() or path.suffix.lower() not in (".mov", ".mp4"):
        ap.error("請選擇本機 MOV 或 MP4 檔案")
    args.reports.mkdir(exist_ok=True, parents=True)
    out = Path(tempfile.mkdtemp(prefix=datetime.now().strftime("%Y%m%d-%H%M%S-"), dir=args.reports))
    print("報告目錄", out, flush=True)
    result = audit(path, out, probe=args.ffprobe, stream=args.stream, threads=args.threads)
    if args.open_report and sys.platform == "darwin" and result["status"] != "interrupted":
        import subprocess
        subprocess.run(["/usr/bin/open", str(out/"驗收報告.html")], check=False)
    return {"verified":0, "interrupted":130}.get(result["status"], 2)


if __name__ == "__main__":
    sys.exit(main())
