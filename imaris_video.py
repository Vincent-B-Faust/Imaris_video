"""Portable CLI for the single-channel IMS exporter. Uses only selected IMS input."""
import argparse, hashlib, json, os, pathlib, sys, traceback, math
import imageio_ffmpeg
from PIL import ImageFont
import ims_core as c
def font(size):
 for f in ('C:/Windows/Fonts/arial.ttf','/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf','DejaVuSans.ttf'):
  try:return ImageFont.truetype(f,size)
  except OSError:pass
 return ImageFont.load_default(size=size)
def main(argv=None):
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('inputs',nargs='+',type=pathlib.Path,help='IMS files or sample root directories')
 p.add_argument('--glob',default='*/*.ims')
 p.add_argument('--output',type=pathlib.Path,required=True)
 p.add_argument('--scratch',type=pathlib.Path,required=True,help='dedicated fast temporary storage')
 p.add_argument('--level',type=int,default=1)
 p.add_argument('--step',type=int,choices=[1,2,4,8,16],default=2)
 p.add_argument('--fps',type=float,default=30)
 p.add_argument('--size',type=int,nargs=2,default=[3840,2160])
 p.add_argument('--orientation',type=pathlib.Path,help='JSON sample -> AP sign (+1 or -1); axes Y/AP Z/DV X/LR')
 p.add_argument('--encoder',choices=['auto','libx264','h264_qsv'],default='auto')
 p.add_argument('--threads',type=int,default=6)
 p.add_argument('--ffmpeg',help='FFmpeg path (otherwise bundled)')
 p.add_argument('--destripe-xy',action='store_true',help='Display-only conservative suppression of horizontal shadow lines in source XY planes; validate stripe direction before enabling')
 p.add_argument('--clean-direction-labels',action='store_true',help='Remove qualification suffix in overlay for configured orientation only; keep metadata')
 p.add_argument('--display-rotation',type=pathlib.Path,help='Optional JSON sample -> view name -> fixed counterclockwise display degrees, fit whole plane; no change to slice axis')
 p.add_argument('--views',choices=['all','slices','rotation'],default='all',help='All three real slice sweeps plus independent rotation, slices only, or rotation only')
 p.add_argument('--rotation-level',type=int,default=3,help='IMS pyramid level used by 3D renderer; brightness LUT still uses --level')
 p.add_argument('--rotation-seconds',type=float,default=20.,help='Duration of one complete uniform 360 degree orbit')
 p.add_argument('--rotation-backend',choices=['egl'],help='Optional EGL headless OpenGL backend')
 p.add_argument('--inspect-only',action='store_true')
 a=p.parse_args(argv)
 assert a.level>=0 and a.rotation_level>=0 and math.isfinite(a.rotation_seconds) and a.rotation_seconds>0 and a.fps>0 and a.threads>0 and a.size[0]>=640 and a.size[1]>=360 and all(v%2==0 for v in a.size)
 files=[]
 for q in a.inputs:
  if q.is_dir():files.extend(q.glob(a.glob))
  elif q.is_file() and q.suffix.lower()=='.ims':files.append(q)
  else:p.error(f'Not an IMS file or directory: {q}')
 files=sorted(set(q.resolve() for q in files if q.is_file() and q.suffix.lower()=='.ims'))
 assert files and len({q.stem.removeprefix('brain_') for q in files})==len(files),'No IMS inputs or duplicate sample keys'
 ori=json.loads(a.orientation.read_text(encoding='utf-8-sig')) if a.orientation else {}
 assert isinstance(ori,dict) and all(v in (-1,1) for v in ori.values())
 rotation=json.loads(a.display_rotation.read_text(encoding='utf-8-sig')) if a.display_rotation else {}
 names={'Coronal','Horizontal','Sagittal','AxisX','AxisY','AxisZ'}
 samples={q.stem.removeprefix('brain_') for q in files}
 assert isinstance(rotation,dict) and set(rotation)<=samples
 for sample,views in rotation.items():
  assert isinstance(views,dict) and set(views)<=names and all(isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) and abs(v)<=45 for v in views.values())
  assert set(views)<=({'Coronal','Horizontal','Sagittal'} if sample in ori else {'AxisX','AxisY','AxisZ'}), 'View labels must match orientation configuration'
 c.LEVEL=a.level;c.STEP=a.step;c.FPS=a.fps;c.W,c.H=a.size;c.THREADS=a.threads;c.ENCODER=a.encoder;c.ORIENT=ori;c.DESTRIPE_XY=a.destripe_xy;c.CLEAN_LABELS=a.clean_direction_labels;c.DISPLAY_ROTATION=rotation;c.VIEWS=a.views;c.ROT_LEVEL=a.rotation_level;c.ROT_SECONDS=a.rotation_seconds;c.ROT_BACKEND=a.rotation_backend
 if a.inspect_only:
  for q in files:
   n,v,lo,hi=c.metadata(q);print(json.dumps(dict(file=str(q),shape_zyx=n,voxel_um_zyx=v.tolist(),display_range=[lo,hi])))
  return 0
 c.OUT=a.output.resolve(); scratch=a.scratch.resolve()
 assert c.OUT!=scratch and all(q.parent not in (c.OUT,scratch) for q in files),'Use separate output and scratch locations'
 conf={'views':a.views,'rotation_level':a.rotation_level,'rotation_seconds':a.rotation_seconds,'rotation_backend':a.rotation_backend,'level':a.level,'step':a.step,'fps':a.fps,'size':a.size,'orientation':ori,'encoder':a.encoder,'threads':a.threads,'ffmpeg':a.ffmpeg,'source':[{'file':str(q),'size':q.stat().st_size,'mtime_ns':q.stat().st_mtime_ns} for q in files],'destripe_xy':a.destripe_xy,'clean_direction_labels':a.clean_direction_labels,'display_rotation_degrees_ccw':rotation,'code_sha256':hashlib.sha256(pathlib.Path(c.__file__).read_bytes()+(pathlib.Path(c.__file__).parent/'stripe_display.py').read_bytes()+(pathlib.Path(c.__file__).parent/'rotation3d.py').read_bytes()+pathlib.Path(__file__).read_bytes()).hexdigest()}
 runid=hashlib.sha256(json.dumps(conf,sort_keys=True).encode()).hexdigest()[:16]
 c.SCR=scratch/runid;c.OUT.mkdir(parents=True,exist_ok=True);c.SCR.mkdir(parents=True,exist_ok=True)
 cfg=c.OUT/'run_config.json'
 if cfg.exists():assert json.loads(cfg.read_text(encoding='utf8'))==conf,'Different run config or source changed: choose new output'
 else:
  assert not list(c.OUT.glob('*/*.mp4')),'Existing output lacks provenance: choose new output folder'
  cfg.write_text(json.dumps(conf,indent=2),encoding='utf8')
 lock=c.OUT/'RUNNING.lock'; fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.write(fd,str(os.getpid()).encode());os.close(fd)
 c.FF=a.ffmpeg or imageio_ffmpeg.get_ffmpeg_exe();c.FONT=font(max(12,round(c.W*44/3840)));c.SMALL=font(max(10,round(c.W*34/3840)))
 results=[]; errors=[]
 try:
  for q in files:
   try:
    mp=c.OUT/q.stem.removeprefix('brain_')/'manifest.json'
    if mp.exists():
     m=json.loads(mp.read_text(encoding='utf8'))
     assert m['source_mtime_ns']==q.stat().st_mtime_ns and m['input_size_bytes']==q.stat().st_size
     if len(m['outputs'])=={'all':4,'slices':3,'rotation':1}[a.views] and all((mp.parent/o['file']).exists() and (mp.parent/o['file']).stat().st_size==o['bytes'] and c.decode_count(mp.parent/o['file'])==o['frames'] for o in m['outputs']):
      results.append(m);print('ALREADY_VERIFIED',q.name,flush=True);continue
    results.append(c.export(q))
   except Exception as e:errors.append({'file':str(q),'error':str(e)});traceback.print_exc()
   finally:(c.OUT/'batch_manifest.json').write_text(json.dumps({'completed':results,'errors':errors},indent=2),encoding='utf8')
 finally:lock.unlink()
 print('DONE',len(results),'samples,',len(errors),'errors',flush=True);return int(bool(errors))
if __name__=='__main__':sys.exit(main())
