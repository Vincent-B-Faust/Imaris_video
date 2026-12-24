import pathlib,sys,unittest
import numpy as np
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from stripe_display import stripe_gain,correct_plane
class StripeTest(unittest.TestCase):
 def test_shared_shadow_and_local_structure(self):
  a=np.full((120,768),700,np.uint16);a[52:55,128:640]=350;a[10:12,300:320]=350;a[0,0]=0
  g,stats=stripe_gain(a,200)
  self.assertGreater(np.median(g[52:55,256:512]),1.8)
  self.assertEqual(g[10,310],1);self.assertEqual(np.median(g[:5]),1)
  self.assertLessEqual(g.max(),2.5)
  lut=np.minimum(np.arange(65536),255).astype(np.uint8);b,_=correct_plane(a,lut,200)
  self.assertEqual(b[0,0],0)
 def test_flat_small_and_zero(self):
  for shape in ((33,44),(33,768)):
   a=np.full(shape,700,np.uint16);g,_=stripe_gain(a,200)
   self.assertTrue(np.all(g==1))
if __name__=='__main__':unittest.main()
