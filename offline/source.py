"""Local MOV/MP4 video source. Pixels never pass through a browser or FPS filter."""
import csv
from dataclasses import dataclass
from fractions import Fraction
import json
import sqlite3
import subprocess
import zlib

import av


@dataclass(frozen=True)
class Sample:
    index: int
    frame: av.VideoFrame
    position: int | None
    playback_pts: int | None
    playback_base: Fraction
    playback_index: int | None

    @property
    def raw_time(self):
        return None if self.frame.pts is None else self.frame.pts * self.frame.time_base

    @property
    def playback_time(self):
        return None if self.playback_pts is None else self.playback_pts * self.playback_base


def native_crc(frame):
    """CRC of active luma bytes only. Never read row padding as pixels."""
    fmt = frame.format
    if not fmt.name.startswith(("yuv", "gray", "nv12", "nv21", "p010", "p016")):
        return None
    plane = frame.planes[0]
    row = frame.width * (2 if fmt.components[0].bits > 8 else 1)
    stride = plane.line_size
    if stride < row or plane.height != frame.height:
        return None
    view = memoryview(plane)
    if stride == row:
        value = zlib.crc32(view[:row * frame.height])
    else:
        value = 0
        for start in range(0, stride * frame.height, stride):
            value = zlib.crc32(view[start:start+row], value)
    return f"{value:08x}"


class Source:
    """Disk-backed playback index, one decoded native frame per yield, in display order."""
    def __init__(self, path, out, probe, stream, threads, issue):
        self.path, self.out, self.threads, self.issue = path, out, threads, issue
        self.cmd = [probe, "-v", "error", "-protocol_whitelist", "file",
                    "-f", "mov", "-threads", str(threads)]
        self.stream = stream
        self.info = {}
        self.db = None

    def __enter__(self):
        self.db = sqlite3.connect(self.out / ".playback.sqlite")
        self.db.execute("pragma cache_size=-4096")
        self.db.execute("create table ref (pos integer, seq integer primary key, pts integer)")
        self.db.execute("create index by_pos on ref(pos)")
        return self

    def __exit__(self, *args):
        self.db.close()
        (self.out / ".playback.sqlite").unlink(missing_ok=True)

    def _playback(self):
        # Keep the normal edit list for the reference, even on the fallback path.
        return av.open(str(self.path), format="mov", options={
            "protocol_whitelist": "file", "enable_drefs": "0", "ignore_editlist": "0"})

    def _pyav_metadata(self):
        items = []
        with self._playback() as container:
            for s in container.streams:
                if s.type not in ("audio", "video"):
                    continue
                ctx = s.codec_context
                row = dict(index=s.index, codec_type=s.type, codec_name=ctx.name,
                           time_base=str(s.time_base), start_pts=s.start_time,
                           duration_ts=s.duration, nb_frames=s.frames or None)
                if s.type == "video":
                    row.update(width=ctx.width, height=ctx.height, pix_fmt=ctx.pix_fmt,
                               avg_frame_rate=str(s.average_rate) if s.average_rate else None,
                               disposition={"attached_pic": bool(s.disposition & av.stream.Disposition.attached_pic)})
                else:
                    row.update(sample_rate=ctx.sample_rate, channels=ctx.channels)
                items.append(row)
        return items

    def _pyav_records(self, kind):
        with self._playback() as container:
            if kind == "packet":
                for p in container.demux(audio=tuple(range(len(container.streams.audio)))):
                    if p.size:
                        yield dict(stream_index=p.stream.index, pts=p.pts, dts=p.dts,
                                   duration=p.duration, pos=p.pos, size=p.size)
                return
            video = container.streams[self.stream]
            video.codec_context.copy_opaque = True
            video.codec_context.thread_count = self.threads
            video.codec_context.options = {"err_detect": "explode"}
            for p in container.demux(video):
                if p.size:
                    p.opaque = (p.pos,)
                for frame in p.decode():
                    if frame.is_corrupt or frame.decode_error_flags:
                        self.issue("corrupt_reference_frame", pos=(frame.opaque or (None,))[0])
                    yield dict(pts=frame.pts, pkt_pos=(frame.opaque or (None,))[0])

    def _fallback(self, reason):
        self.info.update(reference_engine="PyAV", probe_diagnostic=reason)
        self.issue("ffprobe_fallback")
        print("FFprobe 無法建立參照，改用 PyAV 核對播放與原始軌。", reason, flush=True)
        return self._pyav_metadata()

    def metadata(self):
        # FFprobe 4.4.1 lacks the stream_side_data section name. Rotation is
        # recorded directly from each decoded frame instead.
        fields = ("stream=index,codec_type,codec_name,width,height,pix_fmt,color_range,color_space,"
                  "color_transfer,color_primaries,time_base,start_pts,duration_ts,avg_frame_rate,"
                  "r_frame_rate,nb_frames,sample_rate,channels:stream_disposition=attached_pic")
        self.info["reference_engine"] = "FFprobe"
        try:
            proc = subprocess.run(self.cmd + ["-show_entries", fields, "-of", "json", str(self.path)],
                                  capture_output=True)
        except OSError as exc:
            streams = self._fallback(f"FFprobe 無法啟動（{type(exc).__name__}）")
        else:
            diagnostic = proc.stderr.decode("utf8", "replace").strip().replace(str(self.path), "<影片>")
            if proc.returncode:
                streams = self._fallback(f"FFprobe 結束碼 {proc.returncode}　{diagnostic[:500]}")
            else:
                if diagnostic:
                    self.info["probe_diagnostic"] = diagnostic[:500]
                    self.issue("probe_metadata_error")
                try:
                    streams = json.loads(proc.stdout)["streams"]
                except (KeyError, ValueError, TypeError):
                    streams = self._fallback("FFprobe 沒有傳回可讀取的媒體規格。")
        videos = [s for s in streams if s["codec_type"] == "video"
                  and not s.get("disposition", {}).get("attached_pic")]
        if not videos:
            raise ValueError("找不到可解碼的視訊軌。請確認所選檔案為完整的 MOV 或 MP4 影片。")
        if self.stream is None and len(videos) != 1:
            raise ValueError(f"請用 --stream 選擇一條視訊軌，可用編號 {[s['index'] for s in videos]}")
        video = next((s for s in videos if self.stream in (None, s["index"])), None)
        if not video:
            raise ValueError("視訊軌編號無效")
        self.stream = video["index"]
        self.base = Fraction(video["time_base"])
        if self.base <= 0:
            raise ValueError("播放時間基準無效")
        self.info.update(video=video, audio=[s for s in streams if s["codec_type"] == "audio"],
                         playback_frames=0, audio_packets=0, raw_packets=0,
                         raw_declared_frames=None, reference_complete=False)

    def _records(self, kind, selector, fields):
        if self.info["reference_engine"] == "PyAV":
            yield from self._pyav_records(kind)
            return
        # Stderr goes to disk, never blocks a pipe or floods memory on damaged files.
        args = self.cmd + ["-select_streams", selector, "-show_entries",
                           f"{kind}={fields}", "-of", "default=nw=0:nk=0", str(self.path)]
        with (self.out / f"ffprobe-{kind}.log").open("wb") as log:
            p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=log, text=True)
            try:
                # Old compact writers can attach "side_data" to the last number.
                # Section markers keep packet positions separate from that metadata.
                begin, end = f"[{kind.upper()}]", f"[/{kind.upper()}]"
                record = None
                for line in p.stdout:
                    text = line.strip()
                    if text == begin:
                        record = {}
                    elif text == end and record is not None:
                        yield record
                        record = None
                    elif record is not None and "=" in text:
                        key, value = text.split("=", 1)
                        record[key] = value
                if p.wait() or log.tell() or record is not None:
                    self.info["probe_error"] = True
                    self.issue("probe_"+kind+"_error")
            finally:
                p.stdout.close()
                if p.poll() is None:
                    p.kill()
                    p.wait()

    def index_playback(self, progress):
        audio = {a["index"]: a for a in self.info["audio"]}
        with (self.out / "audio.csv").open("w", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(["stream", "pts", "dts", "duration", "time_base", "offset", "bytes"])
            if audio:
                for p in self._records("packet", "a", "stream_index,pts,dts,duration,pos,size"):
                    i = int(p["stream_index"])
                    writer.writerow([i, p.get("pts"), p.get("dts"), p.get("duration"),
                                     audio[i]["time_base"], p.get("pos"), p.get("size")])
                    self.info["audio_packets"] += 1
        with (self.out / "playback.csv").open("w", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(["playback_index", "pts", "time_base", "offset"])
            for i, record in enumerate(self._records("frame", str(self.stream), "pts,pkt_pts,pkt_pos")):
                pos = integer(record.get("pkt_pos"))
                # FFprobe 4.x calls the decoded frame PTS pkt_pts. Never use
                # DTS or best_effort_timestamp as a substitute for missing PTS.
                pts = integer(record.get("pts"))
                if pts is None:
                    pts = integer(record.get("pkt_pts"))
                if pos is None or pos < 0 or pts is None:
                    self.issue("reference_missing_field", ref=i, pos=pos)
                writer.writerow([i, pts, str(self.base), pos])
                self.db.execute("insert into ref values (?,?,?)", (pos, i, pts))
                self.info["playback_frames"] = i+1
                progress(i+1)
        self.db.commit()
        self.info["reference_complete"] = not self.info.get("probe_error", False)

    def frames(self):
        # Decode physical samples even when an edit list trims or repeats part of the track.
        # copy_opaque carries the packet location across reordering and decoder drain.
        with av.open(str(self.path), format="mov", options={
                "protocol_whitelist": "file", "enable_drefs": "0", "ignore_editlist": "1"}) as c:
            video = c.streams[self.stream]
            if video.type != "video" or video.index != self.stream:
                raise ValueError("兩個解碼器的視訊軌不一致")
            self.info.update(raw_declared_frames=video.frames or None,
                             raw_base=str(video.time_base), raw_start=video.start_time)
            ctx = video.codec_context
            ctx.thread_count = self.threads
            ctx.copy_opaque = True
            ctx.options = {"err_detect": "explode"}
            index = 0
            for packet in c.demux(video):  # includes the final empty drain packet
                if packet.size:
                    self.info["raw_packets"] += 1
                    packet.opaque = (packet.pos, packet.pts)
                    if packet.is_corrupt:
                        self.issue("corrupt_packet", pos=packet.pos)
                try:
                    decoded = packet.decode()
                except av.FFmpegError as exc:
                    self.issue("decode_error", pos=packet.pos, detail=type(exc).__name__)
                    continue
                for frame in decoded:
                    pos, pts = frame.opaque or (None, None)
                    if frame.pts != pts or frame.time_base != video.time_base:
                        self.issue("packet_time_mismatch", index, pos)
                    hits = self.db.execute("select seq,pts from ref where pos=? limit 2", (pos,)).fetchall()
                    if len(hits) != 1:
                        self.issue("ambiguous_playback" if hits else "no_playback", index, pos)
                        seq, playback = None, None
                    else:
                        seq, playback = hits[0]
                        if seq != index:
                            self.issue("playback_order", index, pos, seq)
                    yield Sample(index, frame, pos, playback, self.base, seq)
                    index += 1


def integer(value):
    return None if value in (None, "N/A") else int(value)
