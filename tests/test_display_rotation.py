import pathlib,sys,unittest,math
import numpy as np
from PIL import ImageFont
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import ims_core as c

class DisplayGeometryTest(unittest.TestCase):
 def test_anisotropic_plane_corners_and_scale(self):
  old=(c.W,c.H,c.DISPLAY_ROTATION,c.FONT,c.SMALL)
  try:
   c.W,c.H=640,360
   c.FONT=c.SMALL=ImageFont.load_default()
   # All pixels, including corners, are in the source field; no background crop is permitted.
   im=np.full((100,200),175,dtype=np.uint8)
   vox=np.array([4.0,3.0,3.6])
   for angle in (0,17,-23,45):
    c.DISPLAY_ROTATION={'fixture':{'Coronal':angle}}
    arr=np.array(c.render(im,1,0,100,1,vox,'fixture','Coronal','test'))
    assert arr.shape==(360,640,3)
    t=math.radians(angle);rh,rw=400.,720.
    bw=abs(math.cos(t))*rw+abs(math.sin(t))*rh
    bh=abs(math.sin(t))*rw+abs(math.cos(t))*rh
    scale=min((640*.958-(4 if angle else 0))/bw,(360*.88-(4 if angle else 0))/bh)
    iw,ih=round(rw*scale),round(rh*scale)
    # The four source corners must land within the central plane, with correct handedness.
    cx=320.;cy=round(360*.046)+round(360*.88)/2
    for x,y in ((-iw/2+3,-ih/2+3),(iw/2-3,-ih/2+3),(-iw/2+3,ih/2-3),(iw/2-3,ih/2-3)):
     px=round(cx+math.cos(t)*x+math.sin(t)*y)
     py=round(cy-math.sin(t)*x+math.cos(t)*y)
     roi=arr[max(0,py-4):py+5,max(0,px-4):px+5]
     self.assertGreater(roi[:,:,1].max(),100,(angle,px,py))
    # Tissue pixels never overlap title or bottom annotation. Scale calculation uses physical fit.
    tissue=(arr[:,:,1]>100)&(arr[:,:,0]==0)&(arr[:,:,2]==0)
    yy,xx=np.where(tissue);self.assertGreater(yy.min(),10);self.assertLess(yy.max(),round(360*.952))
    self.assertGreaterEqual(xx.min(),0);self.assertLess(xx.max(),640)
    # Use larger physical field in a companion render to keep 1 mm bar inside frame.
    bigger=np.array(c.render(im,1,0,100,1,vox*4,'fixture','Coronal','test'))
    bar_y=round(360*.954);bar_right=round(640*.978);length=round(1000*scale/4)
    self.assertTrue(np.all(bigger[bar_y,bar_right-length:bar_right+1]==255))
    self.assertTrue(np.any(bigger[bar_y,max(0,bar_right-length-5):bar_right-length]!=255))
  finally:
   c.W,c.H,c.DISPLAY_ROTATION,c.FONT,c.SMALL=old

if __name__=='__main__':unittest.main()
