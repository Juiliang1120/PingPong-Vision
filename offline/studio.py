"""Loopback-only calibration and frame inspector. No upload or path APIs."""
import time
from contextlib import closing
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import threading
import traceback

import av
from display import describe, png

from ball import analyze, arguments, prepare
from decode import identity
from orange import Detector, calibrate, pixels, sample_ball


class Preview:
    """Seek by raw PTS and check the actual packet location, never by rounded FPS."""
    def __init__(self, path, stream, folder):
        self.path = path
        self.initial = identity(path)
        self.db = sqlite3.connect(folder/"preview.sqlite",check_same_thread=False)
        self.db.execute("create table packets (pts integer, pos integer)")
        with self.open() as source:
            videos = [s for s in source.streams.video
                      if not s.disposition & av.stream.Disposition.attached_pic
                      and stream in (None,s.index)]
            if len(videos) != 1:
                raise ValueError("找不到唯一影片軌，請用 --stream 指定視訊軌編號")
            video = videos[0]
            self.stream = video.index
            self.base = str(video.time_base)
            self.db.executemany("insert into packets values (?,?)",
                                ((p.pts,p.pos) for p in source.demux(video) if p.size))
        self.db.execute("create table refs (idx integer primary key, pts integer, pos integer)")
        self.db.execute("insert into refs(pts,pos) select pts,pos from packets order by pts,pos")
        self.count = self.db.execute("select count(*) from refs").fetchone()[0]
        if not self.count:
            raise ValueError("影片沒有可供預覽的影格")
        self.db.commit()
        self.decoder = None
        self.current = self.image = None
        self.get(0)

    def open(self):
        return av.open(str(self.path),format="mov",options={
            "ignore_editlist":"1","protocol_whitelist":"file","enable_drefs":"0"})

    def verify(self):
        if identity(self.path) != self.initial:
            raise ValueError("原始影片已變更，請重新啟動")

    def decode(self, pts):
        with self.open() as source:
            video = source.streams[self.stream]
            video.codec_context.copy_opaque = True
            video.codec_context.thread_count = 2
            if pts is not None:
                source.seek(pts,stream=video,backward=True)
            for p in source.demux(video):
                if p.size:
                    p.opaque = (p.pos,)
                yield from p.decode()

    def get(self,i,ref=None):
        self.verify()
        if ref is None:
            ref = self.db.execute("select pts,pos from refs where idx=?",(i+1,)).fetchone()
        if not ref or None in ref or i < 0:
            raise ValueError("沒有可核對的預覽時間戳或封包位置")
        if self.current == (i,ref):
            return self.image
        forward = self.current and 0 < i-self.current[0] <= 24
        self.current = None
        for mode in (["continue"] if forward else []) + ["seek","linear"]:
            try:
                if mode != "continue":
                    if self.decoder is not None:
                        self.decoder.close()
                    self.decoder = self.decode(ref[0] if mode=="seek" else None)
                for frame in self.decoder:
                    if (frame.pts,(frame.opaque or (None,))[0]) == ref:
                        if frame.is_corrupt or frame.decode_error_flags:
                            raise ValueError("此格解碼異常")
                        self.image = pixels(frame)
                        self.frame = frame
                        self.current = (i,ref)
                        return self.image
                    if frame.pts is not None and frame.pts > ref[0]:
                        break
            except av.FFmpegError:
                continue
        raise ValueError("無法核對此格，已停止疊加")

    def close(self):
        if self.decoder is not None:
            self.decoder.close()
        self.db.close()


class Session:
    def __init__(self, preview, reports, options):
        self.preview = preview
        self.reports = reports
        self.options = options
        self.h,self.w = preview.image.shape[:2]
        self.worker = self.out = self.config = self.summary = self.error = None
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.live = None
        self.next_update = 0

    def snapshot(self, sample, candidates, observed, total):
        # One reference only. Rendering belongs to the HTTP reader, not the audit.
        now = time.monotonic()
        if now < self.next_update:
            return
        self.next_update = now + 1.5
        self.live = (sample.frame, dict(index=sample.index, pts=sample.frame.pts,
                     base=str(sample.frame.time_base), candidates=[vars(c) for c in candidates],
                     observed=observed, observations=total))

    def latest(self, body):
        snapshot = self.live
        if not snapshot:
            return {}
        frame, data = snapshot
        if body.get("index") == data["index"]:
            return {}
        return dict(**data, image=png(frame,body.get("detector",False)), color=describe(frame))

    def busy(self):
        return self.worker is not None and self.worker.is_alive()

    def run(self):
        try:
            self.preview.verify()
            self.summary = analyze(self.preview.path,self.out,self.config,
                                   cancelled=self.stop.is_set,on_frame=self.snapshot,**self.options)
        except Exception as exc:
            traceback.print_exc()
            self.error = "處理失敗，請檢查終端機與儲存空間（"+type(exc).__name__+"）"
        finally:
            self.live = None

    def state(self):
        busy = self.busy()
        report = {}
        if self.out and (self.out/"report.json").is_file():
            report = json.loads((self.out/"report.json").read_text())
        return dict(width=self.w,height=self.h,count=self.preview.count,base=self.preview.base,
                    color=describe(self.preview.frame),running=busy,config=self.config,summary=None if busy else self.summary,
                    error=self.error or report.get("error"),report=report)

    def inspect(self,i,detector_view=False):
        track, trail, ref = None, [], None
        if self.summary:
            with closing(sqlite3.connect(self.out/"tracks.sqlite")) as db:
                db.row_factory = sqlite3.Row
                row = db.execute("select * from tracks where idx=?",(i,)).fetchone()
                if row is None:
                    raise ValueError("此格沒有可核對的分析紀錄")
                track = dict(row)
                ref = track["pts"],track["pos"]
                track["candidates"] = json.loads(track["candidates"])
                trail = [dict(r) for r in db.execute(
                    "select idx,kind,x,y from tracks where segment=? and idx between ? and ? order by idx",
                    (track["segment"],i-23,i))]
        self.preview.get(i,ref)
        return dict(image=png(self.preview.frame,detector_view),pts=self.preview.current[1][0],
                    color=describe(self.preview.frame),track=track,trail=trail)

    def action(self, action, body):
        if action == "state":
            return self.state()
        if action == "live":
            return self.latest(body)
        if action == "cancel":
            self.stop.set()
            return {}
        if self.busy():
            raise ValueError("正在分析，完成後可逐格檢視")
        if action == "frame":
            return self.inspect(int(body["index"]),body.get("detector",False))
        if action == "jump" and self.summary:
            with closing(sqlite3.connect(self.out/"tracks.sqlite")) as db:
                starts = "select min(idx) as start from tracks where kind='observed' group by segment"
                row = db.execute("select start from ("+starts+") order by start<=?,start limit 1",
                                 (int(body["index"]),)).fetchone()
                return dict(index=row[0] if row else 0)
        if action == "sample":
            return sample_ball(self.preview.get(int(body["index"])),body["a"],body["b"])
        if action == "start":
            self.preview.verify()
            config = calibrate(body,self.w,self.h)
            Detector(config)  # validate exclusions before creating a run
            self.out = Path(tempfile.mkdtemp(prefix=datetime.now().strftime("%Y%m%d-%H%M%S-"),dir=self.reports))
            print("報告目錄",self.out,flush=True)
            self.config = config
            self.error = self.summary = None
            self.next_update = 0
            self.stop.clear()
            self.worker = threading.Thread(target=self.run)
            self.worker.start()
            return {}
        if action == "reset":
            self.summary = self.config = self.out = self.error = None
            return {}
        if action == "folder" and self.out:
            if sys.platform == "darwin":
                subprocess.run(["/usr/bin/open",str(self.out)],check=True)
            return {}
        raise ValueError("操作無效")


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def reply(self,code,data,mime="application/json"):
        if mime == "application/json":
            data = json.dumps(data,allow_nan=False).encode()
        self.send_response(code)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            # The user can close or refresh Safari while a PNG is being served.
            self.close_connection = True

    def valid(self):
        return (self.headers.get("Host") == self.server.host and
                self.path.startswith(self.server.prefix))

    def do_GET(self):
        if not self.valid() or self.path != self.server.prefix:
            return self.reply(404,{})
        self.reply(200,Path(__file__).with_name("studio.html").read_bytes(),"text/html; charset=utf-8")

    def do_POST(self):
        if (not self.valid() or self.headers.get("Origin") != "http://"+self.server.host
                or self.headers.get_content_type() != "application/json"):
            return self.reply(403,{})
        session = self.server.session
        try:
            size = int(self.headers.get("Content-Length","0"))
            if not 0 < size <= 16384:
                return self.reply(400,{})
            body = json.loads(self.rfile.read(size))
            with session.lock:
                data = session.action(self.path[len(self.server.prefix):],body)
        except ValueError as exc:
            return self.reply(400,{"error":str(exc)})
        except Exception:
            traceback.print_exc()
            return self.reply(400,{"error":"操作失敗，請檢查校正資料與終端機"})
        self.reply(200,data)


def serve(session, launch):
    with ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
        server.session = session
        server.host = "127.0.0.1:"+str(server.server_port)
        server.prefix = "/"+secrets.token_urlsafe(24)+"/"
        url = "http://"+server.host+server.prefix
        print("請保持終端機開啟，在本機瀏覽器進行校正。結束請按 Control+C。",flush=True)
        print(url,flush=True)
        if launch:
            subprocess.run(["/usr/bin/open",url],check=False)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            session.stop.set()
        finally:
            if session.worker:
                session.worker.join()


if __name__ == "__main__":
    parser = arguments()
    parser.add_argument("--no-browser",action="store_true")
    args = parser.parse_args()
    movie,opts = prepare(args)
    print("準備本機預覽索引，完整時間軸會在分析時另行核對。",flush=True)
    with tempfile.TemporaryDirectory() as temp:
        with closing(Preview(movie,args.stream,Path(temp))) as reader:
            serve(Session(reader,args.reports,opts),sys.platform=="darwin" and not args.no_browser)
