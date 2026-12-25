import h5py,numpy as np,pathlib,json,subprocess,sys,time,os,traceback,gc,math
from PIL import Image,ImageDraw,ImageFont
import imageio_ffmpeg
from concurrent.futures import ThreadPoolExecutor
from stripe_display import correct_plane
# Configured by the CLI. Importing this module does not read files or write directories.
OUT=SCR=FF=FONT=SMALL=None
W,H=3840,2160
FPS=30; LEVEL=1; STEP=2; ORIENT={}; THREADS=6; ENCODER='auto'; DESTRIPE_XY=False; CLEAN_LABELS=False; DISPLAY_ROTATION={}; VIEWS='all'; ROT_LEVEL=3; ROT_SECONDS=20.; ROT_BACKEND=None
def attr(g,k):
 a=g.attrs[k]
 return (b''.join(a.flat).decode().rstrip('\x00') if isinstance(a,np.ndarray) else a.decode() if isinstance(a,bytes) else str(a))
def metadata(path):
 with h5py.File(path,'r') as f:
  im=f['DataSetInfo/Image']; ch=f[f'DataSet/ResolutionLevel {LEVEL}/TimePoint 0/Channel 0']
  assert list(f[f'DataSet/ResolutionLevel {LEVEL}/TimePoint 0'].keys())==['Channel 0']
  assert attr(im,'Unit')=='um'
  shape=tuple(int(attr(ch,'ImageSize'+a)) for a in 'ZYX')
  lo,hi=map(float,attr(f['DataSetInfo/Channel 0'],'ColorRange').split())
  ext=np.array([float(attr(im,'ExtMax'+str(i)))-float(attr(im,'ExtMin'+str(i))) for i in [2,1,0]])
  sz0=np.array([int(attr(im,a)) for a in 'ZYX']); assert np.all(np.abs(sz0/2**LEVEL-np.asarray(shape))<1.01)
  return shape,ext/sz0*2**LEVEL,lo,hi
def decode_count(p):
 r=subprocess.run([FF,'-hide_banner','-v','error','-progress','pipe:1','-nostats','-i',str(p),'-map','0:v:0','-an','-f','null','-'],capture_output=True,text=True,check=True)
 fs=[int(l.split('=')[1]) for l in r.stdout.splitlines() if l.startswith('frame=')]
 assert fs and 'progress=end' in r.stdout
 return fs[-1]
def render(im,axis,i,n,ap,vox,sample,name,direction):
 if axis==0 and ap<0: im=im[::-1,::-1]
 elif axis in (1,2) and ap<0: im=im[:,::-1]
 axes=[k for k in range(3) if k!=axis]; real_h,real_w=np.array(im.shape)*vox[axes]
 angle=float(DISPLAY_ROTATION.get(sample,{}).get(name,0.0))
 # Rotate only the in-plane display after physical aspect correction, never the source volume.
 # Fit the complete rotated source rectangle (including empty margins), with rounding guard.
 if angle:
  theta=math.radians(angle); cc,ss=abs(math.cos(theta)),abs(math.sin(theta))
  bbox_w=cc*real_w+ss*real_h; bbox_h=ss*real_w+cc*real_h
  scale=min((W*.958-4)/bbox_w,(H*.88-4)/bbox_h)
 else: scale=min((W*.958)/real_w,(H*.88)/real_h)
 iw,ih=max(1,round(real_w*scale)),max(1,round(real_h*scale))
 # Antialias when reducing a native image plane; fixed angle applied identically to all slices.
 src=Image.fromarray(np.ascontiguousarray(im)).resize((iw,ih),Image.Resampling.LANCZOS)
 if angle: src=src.rotate(angle,resample=Image.Resampling.BICUBIC,expand=True,fillcolor=0)
 iw,ih=src.size
 assert iw<=math.ceil(W*.958) and ih<=math.ceil(H*.88),(iw,ih)
 fr=Image.new('RGB',(W,H),(0,0,0)); x=(W-iw)//2;y=round(H*.046)+(round(H*.88)-ih)//2
 fr.paste((0,255,0),(x,y,x+iw,y+ih),src)
 d=ImageDraw.Draw(fr);d.text((round(W*.017),round(H*.012)),sample+'  |  '+name,fill='white',font=FONT)
 d.text((round(W*.983),round(H*.016)),direction,fill='white',font=SMALL,anchor='ra')
 d.text((round(W*.017),round(H*.952)),f'IMS {["Z","Y","X"][axis]} index {i+1}/{n} | {(i+.5)*vox[axis]/1000:.3f} mm from file origin',fill=(210,210,210),font=SMALL)
 bar=round(1000*scale);d.line((round(W*.978)-bar,round(H*.954),round(W*.978),round(H*.954)),fill='white',width=6)
 d.text((round(W*.978)-bar/2,round(H*.962)),'1 mm',font=SMALL,fill='white',anchor='mt')
 return fr
def cache_shape(shape,axis):
 return ((shape[axis]+STEP-1)//STEP,)+tuple(shape[j] for j in range(3) if j!=axis)
def make_caches(path,sample,shape,lut,source_desc):
 paths=[SCR/(sample+'_'+k+'.u8') for k in 'ZYX']; ready=SCR/(sample+'_ready.json')
 if ready.exists() and json.loads(ready.read_text())==source_desc and all(p.exists() and p.stat().st_size==int(np.prod(cache_shape(shape,a))) for a,p in enumerate(paths)):
  print(sample,'reuse verified scratch',flush=True);return paths
 if ready.exists():ready.unlink()
 mm=[np.memmap(p,dtype='uint8',mode='w+',shape=cache_shape(shape,a)) for a,p in enumerate(paths)]
 z,y,x=shape
 with h5py.File(path,'r',rdcc_nbytes=64*1024*1024) as f:
  d=f[f'DataSet/ResolutionLevel {LEVEL}/TimePoint 0/Channel 0/Data']
  # one sequential stage read, bounded Z slab, write three temporary plane-major stores
  for start in range(0,z,32):
   stop=min(start+32,z); blk=np.empty((stop-start,y,x),np.uint8)
   if DESTRIPE_XY:
    raw=np.empty((stop-start,y,x),np.uint16)
    for ys in range(0,y,256):
     ye=min(ys+256,y); raw[:,ys:ye,:]=d[start:stop,ys:ye,:x]
    with ThreadPoolExecutor(max_workers=2) as pool:
     for zi,(plane,stats) in enumerate(pool.map(lambda a:correct_plane(a,lut,source_desc['black']),raw)):
      blk[zi]=plane
    del raw
   else:
    for ys in range(0,y,256):
     ye=min(ys+256,y); blk[:,ys:ye,:]=lut[d[start:stop,ys:ye,:x]]
   k0=start//STEP;k1=(stop+STEP-1)//STEP
   mm[0][k0:k1]=blk[::STEP]
   mm[1][:,start:stop,:]=blk[:,::STEP,:].transpose(1,0,2)
   mm[2][:,start:stop,:]=blk[:,:,::STEP].transpose(2,0,1)
   del blk
   if start%64==0 or stop==z: print(sample,'stage Z',stop,'/',z,flush=True)
 for a in mm:a.flush()
 del a,mm;gc.collect()
 ready.write_text(json.dumps(source_desc),encoding='utf8')
 return paths
def encode(path,axis,shape,cache,ap,vox,sample,name,direction,sign):
 final=path/(sample+'_'+name+'.mp4'); tmp=path/(sample+'_'+name+'.partial.mp4')
 n=cache.shape[0]; order=range(n) if sign>0 else range(n-1,-1,-1)
 if final.exists() and decode_count(final)==n:return final,'reused'
 for codec,opts in ([('h264_qsv',['-global_quality','14','-preset','medium']),('libx264',['-threads',str(THREADS),'-preset','veryfast','-crf','14'])] if ENCODER=='auto' else [(ENCODER, ['-global_quality','14','-preset','medium'] if ENCODER=='h264_qsv' else ['-threads',str(THREADS),'-preset','veryfast','-crf','14'])]):
  print(sample,name,'encoding',n,'frames',codec,flush=True)
  cmd=[FF,'-hide_banner','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-an','-c:v',codec,*opts,'-pix_fmt','yuv420p','-movflags','+faststart',str(tmp)]
  proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=subprocess.PIPE)
  try:
   for j,k in enumerate(order):
    fr=render(cache[k],axis,k*STEP,shape[axis],ap,vox,sample,name,direction)
    if j==n//2:fr.resize((min(W,1920),round(H*min(W,1920)/W))).save(path/(name+'_preview.jpg'),quality=94)
    proc.stdin.write(fr.tobytes())
    if j%240==0:print(sample,name,j,'/',n,flush=True)
   proc.stdin.close();err=proc.stderr.read().decode(errors='replace');rc=proc.wait()
   if rc:raise RuntimeError(err)
   assert decode_count(tmp)==n
   os.replace(tmp,final); return final,codec
  except Exception as e:
   proc.kill();proc.wait()
   print('ENCODER_ERROR',codec,str(e),flush=True)
   if codec=='libx264' or ENCODER!='auto':raise
 raise RuntimeError('no encoder')
def export(p):
 sample=p.stem.removeprefix('brain_'); shape,vox,lo,hi=metadata(p);ap=ORIENT.get(sample,1)
 # Stored 1024-bin per-sample volume histogram at the rendering level.
 # Exclude the dominant near-zero/background bin when estimating a tissue intensity mode.
 with h5py.File(p,'r') as f:
  ch=f[f'DataSet/ResolutionLevel {LEVEL}/TimePoint 0/Channel 0']
  hn='Histogram1024' if 'Histogram1024' in ch else 'Histogram'; suffix=hn.removeprefix('Histogram'); h=ch[hn][:].ravel().astype(np.float64)
  a=float(attr(ch,'HistogramMin'+suffix)); b=float(attr(ch,'HistogramMax'+suffix))
  edges=np.linspace(a,b,len(h)+1)
  assert h.sum()==np.prod(shape), (h.sum(),shape)
  mode_bin=1+int(np.argmax(h[1:]))
  mode_center=float((edges[mode_bin]+edges[mode_bin+1])/2)
  white_bin=int(np.searchsorted(np.cumsum(h),.9999*h.sum()))
  black=max(0.,.60*mode_center); white=float(edges[min(white_bin+1,len(h))])
  assert white>black
  hist_info={'histogram_bins':len(h),'histogram_counts':h.astype(np.int64).tolist(),'histogram_range':[a,b],'nonzero_bin_mode_center':mode_center,'black_rule':'0.60 * center of highest count bin excluding bin 0','white_rule':'upper edge of 99.99th percentile bin','upper_tail_fraction_above_white_bin':float(h[white_bin+1:].sum()/h.sum())}
 gamma=.60
 print(sample,'HISTOGRAM LUT',black,white,'gamma',gamma,flush=True)
 lut=(np.power(np.clip((np.arange(65536,dtype=np.float32)-black)/(white-black),0,1),gamma)*255+.5).astype(np.uint8)
 dest=OUT/sample;dest.mkdir(exist_ok=True); mpath=dest/'manifest.json'
 info={'input_file':str(p),'input_size_bytes':p.stat().st_size,'source_mtime_ns':p.stat().st_mtime_ns,'sample':sample,'level':LEVEL,'shape_zyx':shape,'voxel_um_zyx':vox.tolist(),'channel':0,'source_display_range':[lo,hi],'display_range':[black,white],'histogram':hist_info,'gamma_exponent':gamma,'color':'green','fps':FPS,'video_size':[W,H],'slice_index_step':STEP,'ap_sign_inferred':ap,'laterality':'Unverified; X sweep uses assumed consistent handedness and AP mounting rotation.','display_destripe':{'method':'xy_local_gain_v1','bands_px':64,'vertical_median_windows_px':[15,45],'max_gain':2.5,'zero_fill':False,'display_only':True} if DESTRIPE_XY else None,'clean_direction_labels':CLEAN_LABELS,'display_rotation':{'method':'fixed_in_plane_display_only','degrees_ccw':DISPLAY_ROTATION.get(sample,{}),'full_plane_fit':True,'resample':'BICUBIC after physical aspect correction','source_planes_unchanged':True},'mode':{'all':'three optical slice sweeps and independent 3-D MIP rotation','slices':'individual optical slices, not MIP','rotation':'3-D orthographic MIP rotation'}[VIEWS],'outputs':[]}
 desc={'size':p.stat().st_size,'mtime':p.stat().st_mtime_ns,'level':LEVEL,'shape':list(shape),'step':STEP,'black':black,'white':white,'gamma':gamma,'destripe_xy':DESTRIPE_XY}
 paths=[]
 if VIEWS!='rotation':
  paths=make_caches(p,sample,shape,lut,desc)
  for axis,name,direction,sign in ([(1,'Coronal','Anterior to posterior (configured)',ap),(0,'Horizontal','Dorsal to ventral (configured)',1),(2,'Sagittal','Left to right (assumed; confirm)',ap)] if sample in ORIENT else [(1,'AxisY','Y increasing (orientation unverified)',1),(0,'AxisZ','Z increasing (orientation unverified)',1),(2,'AxisX','X increasing (orientation unverified)',1)]):
   c=np.memmap(paths[axis],dtype='uint8',mode='r',shape=cache_shape(shape,axis));n=c.shape[0]
   label=direction.split(' (')[0] if CLEAN_LABELS and sample in ORIENT else direction
   final,codec=encode(dest,axis,shape,c,ap,vox,sample,name,label,sign); del c; gc.collect()
   first,last=(0,(n-1)*STEP) if sign>0 else ((n-1)*STEP,0)
   info['outputs'].append({'file':final.name,'frames':n,'duration_s':n/FPS,'axis':'ZYX'[axis],'direction':direction,'first_index':first,'last_index':last,'step_um':float(vox[axis]*STEP),'display_rotation_deg':float(DISPLAY_ROTATION.get(sample,{}).get(name,0.0)),'bytes':final.stat().st_size,'codec':codec})
   mpath.write_text(json.dumps(info,indent=2),encoding='utf8'); print('VERIFIED',sample,name,n,final.stat().st_size,flush=True)
 # remove only known temporary cache files for this fully verified sample
 for q in (paths+[SCR/(sample+'_ready.json')]) if paths else []:
  assert q.parent.resolve()==SCR.resolve() and q.name.startswith(sample+'_')
  q.unlink()
 if VIEWS!='slices':
  import rotation3d
  info['outputs'].append(rotation3d.export(p,dest,sample,lut,ORIENT.get(sample),ROT_LEVEL,ROT_SECONDS,ROT_BACKEND))
  mpath.write_text(json.dumps(info,indent=2),encoding='utf8')
  print('VERIFIED',sample,'Rotation3D',info['outputs'][-1]['frames'],info['outputs'][-1]['bytes'],flush=True)
 return info
