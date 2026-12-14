"""Native-grid orange candidates and short, raw-PTS-based track segments."""
from dataclasses import dataclass
import math

import cv2 as cv
import numpy as np

cv.setNumThreads(1)
cv.ocl.setUseOpenCL(False)


def pixels(frame):
    """One display-oriented pixel per source pixel. HSV operates on an 8-bit copy."""
    angle = frame.rotation
    if angle % 90:
        raise ValueError("僅支援 90 度倍數的畫面旋轉")
    bgr = frame.to_ndarray(format="bgr24")
    return np.ascontiguousarray(np.rot90(bgr, int(angle // 90)))


def sample_ball(image, a, b):
    """Click the centre, then the rim. Sample the inner disc, avoiding the edge."""
    x, y = map(round, a)
    r = math.dist((x, y), b)
    h, w = image.shape[:2]
    if not (2 <= r <= min(w, h)/10 and r <= x < w-r and r <= y < h-r):
        raise ValueError("請選擇完整球體，從球心拖到球緣，半徑至少 2 px")
    k = max(1, int(.65*r))
    patch = cv.cvtColor(image[y-k:y+k+1, x-k:x+k+1], cv.COLOR_BGR2HSV)
    yy, xx = np.ogrid[-k:k+1, -k:k+1]
    patch = patch[(xx*xx+yy*yy <= k*k) & (patch[:,:,1] >= 55) & (patch[:,:,2] >= 55)]
    if len(patch) < max(3, .7*k*k):
        raise ValueError("取樣顏色太淡，請選擇清楚的橘球")
    hue, sat, val = map(int, np.median(patch, axis=0))
    if not 2 <= hue <= 32:
        raise ValueError("取樣偏離橘色，請重新選取球心")
    return dict(hsv=[hue, sat, val], diameter=round(2*r, 2))


def calibrate(config, w, h):
    def point(p):
        x, y = map(round, p)
        if not 0 <= x < w or not 0 <= y < h:
            raise ValueError("校正點超出畫面")
        return [x, y]

    def rect(pair):
        (x, y), (u, v) = map(point, pair)
        if min(abs(u-x), abs(v-y)) < 4:
            raise ValueError("選取範圍太小，請重新拖曳")
        return [[min(x,u), min(y,v)], [max(x,u), max(y,v)]]

    hue, sat, val = map(int, config["hsv"])
    diameter = float(config["diameter"])
    if not (2 <= hue <= 32 and 55 <= sat <= 255 and 55 <= val <= 255
            and 4 <= diameter <= min(w,h)/5):
        raise ValueError("請先取樣球色和直徑")
    table = [point(p) for p in config["table"]]
    poly = np.array(table, np.int32)
    if (len(table) != 4 or not cv.isContourConvex(poly)
            or cv.contourArea(poly) < .002*w*h):
        raise ValueError("請沿桌緣依序點四角，避免交叉或過度扁平")
    roi = rect(config.get("roi") or [[0,0], [w-1,h-1]])
    exclude = [rect(r) for r in config.get("exclude", [])]
    if len(exclude) > 32:
        raise ValueError("最多 32 個排除區")
    return dict(width=w, height=h, hsv=[hue,sat,val], diameter=diameter,
                table=table, roi=roi, exclude=exclude)


@dataclass(frozen=True)
class Candidate:
    x: float
    y: float
    score: float
    width: int
    height: int

    core: bool = True

    @property
    def xy(self):
        return self.x, self.y


class Detector:
    def __init__(self, config):
        self.c = config
        self.d = config["diameter"]
        self.poly = np.array(config["table"], np.int32)
        _, _, width, _ = cv.boundingRect(self.poly)
        self.scale = max(width, 10*self.d)
        (x,y),(u,v) = config["roi"]
        self.origin = (x,y)
        self.crop = np.s_[y:v+1,x:u+1]
        self.mask = np.full((v-y+1,u-x+1),255,np.uint8)
        for (ax,ay),(bx,by) in config["exclude"]:
            cv.rectangle(self.mask,(ax-x,ay-y),(bx-x,by-y),0,-1)
        if not cv.countNonZero(self.mask):
            raise ValueError("排除區覆蓋了整個搜尋範圍")
        self.bg = self.prev = None

    def reset(self):
        self.bg = self.prev = None

    def detect(self, image):
        if image.shape[:2] != (self.c["height"], self.c["width"]):
            raise ValueError("影片尺寸與校正資料不符")
        bgr = image[self.crop]
        if self.bg is None:
            self.bg = bgr.astype(np.float32)
            self.prev = bgr.copy()
            return []
        hue,sat,val = self.c["hsv"]
        hsv = cv.cvtColor(bgr, cv.COLOR_BGR2HSV)
        mask = cv.inRange(hsv,(max(0,hue-9), max(46,int(.35*sat)), max(45,int(.36*val))),
                          (hue+9,255,255))
        mask = cv.bitwise_and(mask, self.mask)
        # Update only after scoring so the current pixels cannot explain themselves.
        contours = cv.findContours(mask, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)[0]
        candidates = []
        d = self.d
        for contour in contours:
            x,y,w,h = cv.boundingRect(contour)
            short, long = sorted((w,h))
            if not (.27*d <= short <= 1.85*d and .48*d <= long <= 3.6*d and long <= 4*short):
                continue
            area = cv.contourArea(contour)
            if area < max(2,.09*d*d) or area < .27*w*h:
                continue
            region = np.s_[y:y+h,x:x+w]
            m = mask[region]
            diff = cv.absdiff(bgr[region],cv.convertScaleAbs(self.bg[region]))
            motion = max(cv.mean(diff,mask=m)[:3])
            change = max(cv.mean(cv.absdiff(bgr[region], self.prev[region]),mask=m)[:3])
            if motion < 16 or change < 3:
                continue
            cx = self.origin[0]+x+(w-1)/2
            cy = self.origin[1]+y+(h-1)/2
            # Table proximity is a soft prior. Lobs and off-table returns stay eligible.
            dist = max(0, -cv.pointPolygonTest(self.poly,(cx,cy),True))
            location = math.exp(-3*dist/self.scale)
            mean = cv.mean(hsv[region],mask=m)
            # Hands, wood and print often have orange edges, but lack a
            # compact island of saturated pixels near the sampled ball colour.
            strong = cv.inRange(hsv[region], (max(0,hue-6),max(55,int(sat*.68)),max(55,int(val*.60))),
                                (hue+6,255,255))
            pad = max(2,round(d*.4))
            surround = mask[max(y-pad,0):y+h+pad, max(x-pad,0):x+w+pad]
            density = (cv.countNonZero(surround)-cv.countNonZero(m))/max(1,surround.size-m.size)
            core = cv.countNonZero(cv.bitwise_and(strong,m)) >= .16*w*h and density < .24
            if density > .50:
                continue
            color = math.exp(-abs(mean[0]-hue)/9 - abs(mean[1]-sat)/300)
            size = math.exp(-abs(math.log(math.sqrt(w*h)/d)))
            shape = min(1,area/(.65*w*h))*math.sqrt(short/long)
            score = (.28*color + .22*size + .15*shape + .16*min(1,motion/75)
                     + .08*min(1,change/45) + .11*location)
            if score >= .49:
                candidates.append(Candidate(cx,cy,round(score,4),w,h,core))
        cv.accumulateWeighted(bgr, self.bg, .018)
        self.prev = bgr.copy()
        return sorted(candidates,key=lambda c:(-c.score,c.x,c.y))[:12]


class Tracker:
    """Require a moving pair to acquire. Bridge only confirmed, short internal gaps."""
    def __init__(self, config):
        self.d = config["diameter"]
        self.config = config
        self.segment = 0
        self.reset()

    def reset(self):
        self.last = self.prev = self.seed = None
        self.velocity = (0.,0.)

    def allowed(self, x, y):
        def inside(rect):
            (a,b),(c,d) = rect
            return a <= x <= c and b <= y <= d
        return inside(self.config["roi"]) and not any(map(inside,self.config["exclude"]))

    def step(self, i, time, candidates):
        """Emit (frame, segment, kind, x, y, score) patches over initially missing rows."""
        if time is None:
            self.reset()
            return []
        if self.prev and (i != self.prev[0]+1 or not 0 < time-self.prev[1] <= .075):
            self.reset()
        self.prev = (i,time)
        d = self.d
        candidates = [p for p in candidates if self.allowed(*p.xy)]
        if self.last:
            j,t,old = self.last
            dt = float(time-t)
            if i-j > 4 or dt > .075:
                self.last = None
            else:
                pred = tuple(a+v*dt for a,v in zip(old.xy,self.velocity))
                radius = d*(1.5 + 155*dt)
                choices = []
                for p in candidates:
                    error = math.dist(pred,p.xy)
                    if error <= radius and math.dist(old.xy,p.xy) <= d*(1+540*dt):
                        score = .62*p.score + .38*math.exp(-2*error/radius)
                        choices.append((score,p))
                choices.sort(key=lambda pair:-pair[0])
                if (not choices or choices[0][0] < .54 or
                        (len(choices)>1 and choices[0][0]-choices[1][0] < .045)):
                    return []
                score,p = choices[0]
                self.velocity = tuple((b-a)/dt for a,b in zip(old.xy,p.xy))
                self.last = (i,time,p)
                return [(i,self.segment,"observed",p.x,p.y,round(score,4))]
        if self.seed:
            j,t,pool = self.seed
            dt = float(time-t)
            pairs = []
            for a in pool:
                for b in candidates:
                    if not (a.core and b.core):
                        continue
                    dist = math.dist(a.xy,b.xy)
                    if .12*d <= dist <= d*(1+540*dt):
                        pairs.append(((a.score+b.score)/2-.012*dist/d,a,b))
            pairs.sort(key=lambda pair:-pair[0])
            if pairs and pairs[0][0] >= .61 and (len(pairs)==1 or pairs[0][0]-pairs[1][0] >= .035):
                score,a,b = pairs[0]
                self.segment += 1
                self.velocity = tuple((v-u)/dt for u,v in zip(a.xy,b.xy))
                self.last = (i,time,b)
                self.seed = None
                return [(k,self.segment,"observed",p.x,p.y,round(score,4)) for k,p in [(j,a),(i,b)]]
        self.seed = (i,time,candidates)
        return []
