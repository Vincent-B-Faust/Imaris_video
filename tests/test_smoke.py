import hashlib, json, os, pathlib, sys, tempfile, subprocess, unittest, time
import numpy as np, h5py
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import ims_core as c
def make_fixture(p):
 shape=(33,40,44); z,y,x=np.indices(shape); v=(50+13*z+7*y+11*x).astype(np.uint16)
 v[:3]=0; v[10:18,8:20,12:25]+=3000
 with h5py.File(p,'w') as f:
  im=f.create_group('DataSetInfo/Image');im.attrs['Unit']='um'
  for i,k in enumerate('XYZ'):
   im.attrs[k]=str(shape[::-1][i]*2);im.attrs['ExtMin'+str(i)]='0';im.attrs['ExtMax'+str(i)]=str(shape[::-1][i]*2)
  ch=f.create_group('DataSetInfo/Channel 0');ch.attrs['ColorRange']='150 1500'
  g=f.create_group('DataSet/ResolutionLevel 1/TimePoint 0/Channel 0')
  for i,k in enumerate('ZYX'):g.attrs['ImageSize'+k]=str(shape[i])
  pvol=np.zeros((40,48,48),np.uint16);pvol[:33,:40,:44]=v
  g.create_dataset('Data',data=pvol,chunks=(8,12,12))
  hist,_=np.histogram(v,bins=1024,range=(0,65536))
  g.create_dataset('Histogram1024',data=hist);g.attrs['HistogramMin1024']='0';g.attrs['HistogramMax1024']='65536'
 return v
class ExportTest(unittest.TestCase):
 def test_axes_and_cli(self):
  with tempfile.TemporaryDirectory(prefix='ims_video_fixture_') as tmp:
   d=pathlib.Path(tmp); p=d/'brain_fixture.ims';v=make_fixture(p)
   # Network FS may settle sub-millisecond mtime after initial create; hash the tiny fixture.
   with p.open('r+b') as handle: os.fsync(handle.fileno())
   time.sleep(.25)
   before=hashlib.sha256(p.read_bytes()).hexdigest()
   c.LEVEL=1;c.STEP=2;c.SCR=d/'cache_test';c.SCR.mkdir()
   lut=np.arange(65536,dtype=np.uint16).astype(np.uint8)
   paths=c.make_caches(p,'fixture',v.shape,lut,{'test':1})
   for axis,q in enumerate(paths):
    got=np.memmap(q,dtype=np.uint8,mode='r',shape=c.cache_shape(v.shape,axis))
    expected=np.take(lut[v],range(0,v.shape[axis],2),axis=axis)
    expected=np.moveaxis(expected,axis,0)
    self.assertTrue(np.array_equal(got,expected),axis);del got
   out=d/'out';scratch=d/'scratch'; orientation=d/'orientation.json';orientation.write_text('{"fixture":-1}')
   cmd=[sys.executable,str(ROOT/'imaris_video.py'),str(p),'--output',str(out),'--scratch',str(scratch),'--size','640','360','--views','slices','--orientation',str(orientation),'--encoder','libx264','--threads','2']
   subprocess.run(cmd,check=True)
   m=json.loads((out/'batch_manifest.json').read_text());self.assertEqual(len(m['completed']),1);self.assertFalse(m['errors'])
   r=m['completed'][0];self.assertEqual([v['frames'] for v in r['outputs']],[20,17,22])
   self.assertEqual([v['first_index'] for v in r['outputs']],[38,0,42])
   self.assertEqual([v['last_index'] for v in r['outputs']],[0,32,0])
   self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),before)
   rerun=subprocess.run(cmd,check=True,capture_output=True,text=True);self.assertIn('ALREADY_VERIFIED',rerun.stdout)
   revised=cmd.copy();revised[revised.index('--output')+1]=str(d/'out_corrected')
   revised.extend(['--destripe-xy','--clean-direction-labels'])
   subprocess.run(revised,check=True)
   mm=json.loads((d/'out_corrected'/'batch_manifest.json').read_text())['completed'][0]
   self.assertEqual([o['frames'] for o in mm['outputs']],[20,17,22])
   self.assertTrue(mm['display_destripe']['display_only'])
   self.assertTrue(mm['clean_direction_labels'])
   self.assertIn('configured',mm['outputs'][0]['direction'])
   self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),before)
   # A third real CLI export verifies fixed-angle geometry and metadata while source remains untouched.
   rot=d/'rotation.json';rot.write_text('{"fixture":{"Coronal":-11,"Horizontal":7,"Sagittal":0}}')
   aligned=cmd.copy();aligned[aligned.index('--output')+1]=str(d/'out_aligned')
   aligned.extend(['--display-rotation',str(rot),'--clean-direction-labels'])
   subprocess.run(aligned,check=True)
   rr=json.loads((d/'out_aligned'/'batch_manifest.json').read_text())['completed'][0]
   self.assertIsNone(rr['display_destripe'])
   self.assertEqual([o['display_rotation_deg'] for o in rr['outputs']],[-11,7,0])
   self.assertEqual([o['frames'] for o in rr['outputs']],[20,17,22])
   self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),before)

if __name__=='__main__':unittest.main()
