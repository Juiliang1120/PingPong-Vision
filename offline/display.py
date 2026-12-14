"""Display-only conversion. Never use the tone-mapped image for detection or sampling."""
import base64
from functools import lru_cache
import struct
import zlib

import cv2 as cv
import numpy as np

from orange import pixels

# Linear light D65 RGB -> linear sRGB, rows are output channels.
PRIMARIES = {
    9: np.float32([[1.66049,-.58764,-.07285],[-.12455,1.13290,-.00835],[-.01815,-.10058,1.11873]]),
    12: np.float32([[1.22494,-.22494,0],[-.04206,1.04206,0],[-.01964,-.07864,1.09828]]),
}
TRANSFER = {1:"BT.709",6:"BT.601",13:"sRGB",14:"BT.2020",15:"BT.2020",16:"PQ",18:"HLG"}


def describe(frame):
    trc = frame.color_trc
    gamut = {1:"BT.709",9:"BT.2020",12:"Display P3"}.get(frame.color_primaries)
    transfer = TRANSFER.get(trc)
    matrix = {1:"BT.709",5:"BT.601",6:"BT.601",9:"BT.2020"}.get(frame.colorspace)
    levels = {1:"有限範圍",2:"全範圍"}.get(frame.color_range)
    return dict(format=frame.format.name, gamut=gamut, transfer=transfer,
                matrix=matrix, levels=levels, hdr=trc in (16,18))


@lru_cache(maxsize=8)
def linear_lut(trc):
    v = np.linspace(0,1,65536,dtype=np.float64)
    if trc == 18:  # BT.2100 HLG inverse OETF. Display OOTF follows below.
        v = np.where(v <= .5, v*v/3, (np.exp((v-.55991073)/.17883277)+.28466892)/12)
    elif trc == 16:  # ST 2084 in units of 203-nit diffuse white
        p = v**(32/2523)
        v = (10000/203)*(np.maximum(p-3424/4096,0)/(2413/128-2392/128*p))**(16384/2610)
    elif trc == 13:
        v = np.where(v <= .04045,v/12.92,((v+.055)/1.055)**2.4)
    else:
        v = v**2.4
    return v.astype(np.float32)


def srgb_lut():
    v = np.linspace(0,1,65536)
    return np.rint(255*np.where(v<=.0031308,12.92*v,1.055*v**(1/2.4)-.055)).astype(np.uint8)


SRGB = srgb_lut()


def render(frame, detector_view=False):
    """Map labelled HDR to SDR, keeping full dimensions. Bound float scratch to 128 rows."""
    if detector_view:
        return pixels(frame)
    kwargs = {"dst_color_range":2}
    if not frame.format.is_rgb:
        if frame.colorspace in (1,4,5,6,7,9):
            kwargs["src_colorspace"] = frame.colorspace
        if frame.color_range in (1,2):
            kwargs["src_color_range"] = frame.color_range
    trc = frame.color_trc
    matrix = PRIMARIES.get(frame.color_primaries)
    hdr = trc in (16,18)
    if hdr or (matrix is not None and trc in TRANSFER):
        encoded = frame.to_ndarray(format="rgb48le",**kwargs)
        bgr = np.empty(encoded.shape,dtype=np.uint8)
        lut = linear_lut(trc)
        for start in range(0,frame.height,128):
            part = slice(start,start+128)
            rgb = lut[encoded[part]]
            if trc == 18:
                y = cv.transform(rgb,np.float32([[.2627,.678,.0593]]))
                rgb *= ((1000/203)*np.maximum(y,0)**.2)[:,:,None]
            if matrix is not None:
                rgb = cv.transform(rgb,matrix)
            if hdr:
                # Shared gain above the knee avoids independent channel clipping.
                peak = np.max(rgb,axis=2)
                excess = np.maximum(peak-.6,0)
                rgb *= (1-excess**2/((excess+.4)*np.maximum(peak,1e-6)))[:,:,None]
            np.clip(rgb,0,1,out=rgb)
            bgr[part] = SRGB[np.rint(rgb*65535).astype(np.uint16)][:,:,::-1]
    else:
        # Missing labels are not evidence of HDR, even for 10-bit HEVC.
        bgr = frame.to_ndarray(format="bgr24",**kwargs)
    return np.ascontiguousarray(np.rot90(bgr,int(frame.rotation//90)))


def png(frame, detector_view=False):
    ok, data = cv.imencode(".png",render(frame,detector_view),[cv.IMWRITE_PNG_COMPRESSION,1])
    if not ok:
        raise ValueError("預覽轉換失敗")
    # Explicit perceptual sRGB chunk immediately after IHDR.
    chunk = b"sRGB\x00"
    tag = struct.pack(">I",1)+chunk+struct.pack(">I",zlib.crc32(chunk))
    return base64.b64encode(data[:33].tobytes()+tag+data[33:].tobytes()).decode("ascii")
