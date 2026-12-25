import math, pathlib, sys, tempfile, unittest, hashlib, json, subprocess
import numpy as np
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from test_smoke import make_fixture
import rotation3d
try:
 import moderngl
 _ctx=moderngl.create_standalone_context(require=330); _ctx.release(); GL=True
except Exception:
 GL=False

@unittest.skipUnless(GL,"OpenGL 3.3 context not available")
class RotationTest(unittest.TestCase):
 def test_geometry(self):
  a=np.zeros((40,60,48),np.uint8);a[5:12,8:16,33:42]=200
  r=rotation3d.Renderer(a,(10,10,10),(640,360),1)
  try:
   images=[r.frame(k*math.pi/2) for k in range(4)]
  finally:r.close()
  self.assertTrue(all(im.max()>=195 for im in images))
  def centroid(im):
   yy,xx=np.where(im>100)
   return np.array([yy.mean(),xx.mean()])
  for im in images:self.assertLess(centroid(im)[0],im.shape[0]/2)
  self.assertGreater(centroid(images[0])[1],images[0].shape[1]/2)
  self.assertLess(centroid(images[2])[1],images[2].shape[1]/2)
  self.assertGreater(centroid(images[1])[1],images[1].shape[1]/2)
  self.assertLess(centroid(images[3])[1],images[3].shape[1]/2)
  r=rotation3d.Renderer(a,(10,10,10),(640,360),-1)
  try: opp=r.frame(0)
  finally:r.close()
  self.assertGreater(centroid(opp)[0],opp.shape[0]/2)
  self.assertLess(centroid(opp)[1],opp.shape[1]/2)
 def test_combined_cli(self):
  with tempfile.TemporaryDirectory() as td:
   d=pathlib.Path(td);p=d/'brain_fixture.ims';make_fixture(p)
   before=hashlib.sha256(p.read_bytes()).hexdigest()
   ori=d/'ori.json';ori.write_text('{"fixture":1}')
   args=[sys.executable,str(ROOT/'imaris_video.py'),str(p),'--output',str(d/'out'),'--scratch',str(d/'scratch'),'--size','640','360','--fps','10','--rotation-level','1','--rotation-seconds','.4','--orientation',str(ori),'--encoder','libx264','--threads','2']
   subprocess.run(args,check=True)
   m=json.loads((d/'out'/'fixture'/'manifest.json').read_text())
   self.assertEqual(len(m['outputs']),4)
   self.assertEqual(m['outputs'][-1]['frames'],4)
   self.assertEqual(m['outputs'][-1]['source_lut_level'],1)
   self.assertEqual(m['outputs'][-1]['rotation_level'],1)
   self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),before)
   rerun=subprocess.run(args,check=True,capture_output=True,text=True)
   self.assertIn('ALREADY_VERIFIED',rerun.stdout)

if __name__=='__main__':unittest.main()
