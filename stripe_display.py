"""Conservative display-only illumination correction for horizontal shadow lines.
Estimate locally shared dark residual over long X bands, retain original intensity
variation within each band, keep zero pixels zero. No missing-signal synthesis."""
import numpy as np
from PIL import Image

def stripe_gain(a, black, band=64, max_gain=2.5, strength=1.0):
    h,w=a.shape
    # Subsample X for robust profile, no interpolation into the source image.
    nx=max(1,(w+band-1)//band)
    padded=nx*band
    v=np.pad(a[:,::4],((0,0),(0,padded//4-a[:,::4].shape[1])),mode='edge')
    # Floor only for estimating gain, not the raw signal.
    v=np.log(np.maximum(v.astype(np.float32),max(1.,black*.45)))
    profile=v.reshape(h,nx,band//4).mean(2)
    def med(k):
        return np.median(np.lib.stride_tricks.sliding_window_view(np.pad(profile,((k//2,k//2),(0,0)),mode='edge'),k,axis=0),axis=-1)
    # Narrow and medium dark bands; reject broad shadows / structure.
    reference=np.maximum(med(15),med(45))
    residual=reference-profile
    eligible=(reference>np.log(max(1.,black*1.4)))&(residual>.035)
    # Require continuity across neighboring bands, not an isolated feature.
    p=np.pad(eligible,((0,0),(1,1)),mode='constant')
    support=eligible & (p[:,:-2]|p[:,2:])
    # Require at least three adjacent bands approximately coherent.
    count=p[:,:-2].astype(np.uint8)+p[:,1:-1]+p[:,2:]
    wide=(count==3)
    widepad=np.pad(wide,((0,0),(1,1)),mode='constant')
    support &= widepad[:,:-2]|widepad[:,1:-1]|widepad[:,2:]
    g=np.exp(np.clip(np.where(support,(residual-.025)*strength,0),0,np.log(max_gain))).astype(np.float32)
    gain=np.asarray(Image.fromarray(g).resize((padded,h),Image.Resampling.BILINEAR))[:,:w]
    return gain, {'max_gain':float(g.max()),'corrected_band_fraction':float(np.mean(g>1.01))}

def correct_plane(a, lut, black, **kw):
    gain,stats=stripe_gain(a,black,**kw)
    # Map corrected raw signal with the same histogram LUT; no additive fill.
    b=np.minimum(a.astype(np.float32)*gain,65535).astype(np.uint16)
    return lut[b],stats
