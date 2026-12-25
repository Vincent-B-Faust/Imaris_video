"""Orthographic, rotating 3-D fluorescence MIP from one IMS channel.
Same fixed voxel LUT as the slice workflow; never frame-normalize or change source.
"""
import math, os, pathlib, subprocess, json, time
import numpy as np
import h5py
from PIL import Image, ImageDraw
import ims_core as c

VERTEX = """
#version 330
void main() {
 vec2 pos=vec2((gl_VertexID==1)?3.0:-1.0,(gl_VertexID==2)?3.0:-1.0);
 gl_Position=vec4(pos,0,1);
}
"""
FRAGMENT = """
#version 330
uniform sampler3D volume;
uniform vec3 physical_size;
uniform vec2 canvas_size;
uniform vec2 physical_canvas;
uniform float angle;
uniform float ap_sign;
uniform float step_um;
out float value;
void main(){
 vec2 p=(gl_FragCoord.xy/canvas_size-vec2(0.5))*physical_canvas;
 float cs=cos(angle), sn=sin(angle);
 vec3 ro=vec3(ap_sign*cs*p.x,-ap_sign*p.y,-sn*p.x);
 vec3 rd=vec3(ap_sign*sn,0.0,cs);
 vec3 extent=physical_size*0.5;
 if(abs(ro.y)>extent.y){value=0.;return;}
 float near_t=-1e20,far_t=1e20;
 for(int i=0;i<3;i+=2){
  if(abs(rd[i])<1e-7){
   if(abs(ro[i])>extent[i]){value=0.;return;}
  }else{
   float a=(-extent[i]-ro[i])/rd[i];
   float b=(extent[i]-ro[i])/rd[i];
   near_t=max(near_t,min(a,b));far_t=min(far_t,max(a,b));
  }
 }
 if(far_t<=near_t){value=0.;return;}
 int n=int(ceil((far_t-near_t)/step_um));
 float dt=(far_t-near_t)/float(n);
 vec3 delta=rd*dt/physical_size;
 vec3 uv=(ro+rd*(near_t+0.5*dt))/physical_size+vec3(0.5);
 float m=0.;
 for(int i=0;i<n;i++){
  m=max(m,texture(volume,uv).r);
  if(m>=0.9999)break;
  uv+=delta;
 }
 value=m;
}
"""

class Renderer:
 def __init__(self, volume, spacing, size, ap=1, backend=None):
  import moderngl
  # Explicit backend may be egl on a headless Linux GPU. WGL default works on Windows.
  kw={'backend':backend} if backend else {}
  self.ctx=moderngl.create_standalone_context(require=330,**kw)
  self.renderer=self.ctx.info.get('GL_RENDERER','unknown')
  z,y,x=volume.shape
  assert max(z,y,x)<=self.ctx.info['GL_MAX_3D_TEXTURE_SIZE'], 'Volume exceeds GPU texture dimension'
  self.tex=self.ctx.texture3d((x,y,z),1,np.ascontiguousarray(volume).tobytes(),dtype='f1')
  self.tex.filter=(moderngl.LINEAR,moderngl.LINEAR)
  self.tex.repeat_x=self.tex.repeat_y=self.tex.repeat_z=False
  sx,sy,sz=np.asarray(spacing)[::-1]
  physical=np.array([x*sx,y*sy,z*sz])
  diameter=math.hypot(physical[0],physical[2])
  # One physical scale for all angles; fit complete rotated box and leave a fixed margin.
  self.realw=diameter*1.02; self.realh=physical[1]*1.02
  self.scale=min((size[0]*.958-4)/self.realw,(size[1]*.88-4)/self.realh)
  # Raycast at source-native physical sampling, never pretend 4K implies 4K voxel data.
  rs=min(self.scale,1/min(spacing))
  self.rw=max(1,round(self.realw*rs)); self.rh=max(1,round(self.realh*rs))
  self.iw=max(1,round(self.realw*self.scale)); self.ih=max(1,round(self.realh*self.scale))
  self.prog=self.ctx.program(vertex_shader=VERTEX,fragment_shader=FRAGMENT)
  self.vao=self.ctx.vertex_array(self.prog,[])
  self.buf=self.ctx.texture((self.rw,self.rh),1,dtype='f1')
  self.fbo=self.ctx.framebuffer(color_attachments=[self.buf])
  self.prog['volume']=0; self.prog['physical_size']=tuple(physical)
  self.prog['canvas_size']=(self.rw,self.rh); self.prog['physical_canvas']=(self.realw,self.realh)
  self.prog['ap_sign']=float(ap); self.prog['step_um']=float(min(spacing))
  self.tex.use(0)
 def frame(self,angle):
  self.fbo.use(); self.prog['angle']=float(angle); self.tex.use(0)
  # Render bounded vertical strips to avoid a single long-running driver command.
  for start in range(0,self.rh,128):
   self.ctx.viewport=(0,start,self.rw,min(128,self.rh-start))
   self.vao.render(vertices=3)
  b=self.fbo.read(components=1,alignment=1)
  a=np.frombuffer(b,np.uint8).reshape(self.rh,self.rw)[::-1]
  return a
 def close(self):
  for obj in (self.vao,self.prog,self.fbo,self.buf,self.tex):obj.release()
  self.ctx.release()

def load_volume(path, level, lut, sample):
 old=c.LEVEL
 try:
  c.LEVEL=level
  shape,vox,_,_=c.metadata(path)
 finally:c.LEVEL=old
 z,y,x=shape
 if int(np.prod(shape))>1_000_000_000:
  raise RuntimeError('3-D texture exceeds 1 GB; increase rotation-level (source slice level is unchanged)')
 arr=np.empty(shape,np.uint8)
 with h5py.File(path,'r',rdcc_nbytes=64*1024*1024) as f:
  d=f[f'DataSet/ResolutionLevel {level}/TimePoint 0/Channel 0/Data']
  for i in range(0,z,16):
   j=min(z,i+16)
   arr[i:j]=lut[d[i:j,:y,:x]]
   if i%64==0 or j==z:print(sample,'rotation volume Z',j,'/',z,flush=True)
 return arr,vox

def label_frame(a,r,sample,phase,ap):
 im=Image.fromarray(np.ascontiguousarray(a)).resize((r.iw,r.ih),Image.Resampling.LANCZOS)
 fr=Image.new('RGB',(c.W,c.H),(0,0,0))
 x=(c.W-r.iw)//2;y=round(c.H*.046)+(round(c.H*.88)-r.ih)//2
 fr.paste((0,255,0),(x,y,x+r.iw,y+r.ih),im)
 d=ImageDraw.Draw(fr)
 d.text((round(c.W*.017),round(c.H*.012)),sample+'  |  3D rotation',fill='white',font=c.FONT)
 d.text((round(c.W*.983),round(c.H*.016)),('AP axis vertical' if ap else 'File Y axis vertical')+'  |  MIP',fill='white',font=c.SMALL,anchor='ra')
 d.text((round(c.W*.017),round(c.H*.952)),f'{phase:06.1f} deg | 360-degree orthographic rotation',fill=(210,210,210),font=c.SMALL)
 bar=min(round(1000*r.scale),round(c.W*.4))
 # Only label actual 1 mm if it fits. Small synthetic volumes may use a shorter bar.
 um=1000 if round(1000*r.scale)<=round(c.W*.4) else 100
 bar=round(um*r.scale)
 if bar<=round(c.W*.4):
  d.line((round(c.W*.978)-bar,round(c.H*.954),round(c.W*.978),round(c.H*.954)),fill='white',width=max(2,round(c.W/640)))
  d.text((round(c.W*.978)-bar/2,round(c.H*.962)),('1 mm' if um==1000 else '100 um'),font=c.SMALL,fill='white',anchor='mt')
 return fr

def export(path,dest,sample,lut,ap,level,seconds,backend=None):
 n=max(4,round(c.FPS*seconds))
 final=dest/(sample+'_Rotation3D.mp4'); tmp=dest/(sample+'_Rotation3D.partial.mp4')
 arr,vox=load_volume(path,level,lut,sample)
 r=Renderer(arr,vox,(c.W,c.H),ap or 1,backend); shape=arr.shape; del arr
 print(sample,'rotation renderer',r.renderer,'ray raster',r.rw,r.rh,'frames',n,flush=True)
 try:
  for codec,opts in ([('h264_qsv',['-global_quality','14','-preset','medium']),('libx264',['-threads',str(c.THREADS),'-preset','veryfast','-crf','14'])] if c.ENCODER=='auto' else [(c.ENCODER,['-global_quality','14','-preset','medium'] if c.ENCODER=='h264_qsv' else ['-threads',str(c.THREADS),'-preset','veryfast','-crf','14'])]):
   cmd=[c.FF,'-hide_banner','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{c.W}x{c.H}','-r',str(c.FPS),'-i','-','-an','-c:v',codec,*opts,'-pix_fmt','yuv420p','-movflags','+faststart',str(tmp)]
   proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=subprocess.PIPE)
   t=time.monotonic()
   try:
    for j in range(n):
     phase=360*j/n
     fr=label_frame(r.frame(math.radians(phase)),r,sample,phase,ap)
     if j in {0,n//4,n//2,3*n//4}:
      fr.resize((min(c.W,1920),round(c.H*min(c.W,1920)/c.W))).save(dest/f'Rotation3D_{round(phase):03d}_preview.jpg',quality=95)
     proc.stdin.write(fr.tobytes())
     if j%30==0 or j==n-1:print(sample,'Rotation3D',j+1,'/',n,'elapsed',round(time.monotonic()-t,1),'s',flush=True)
    proc.stdin.close(); err=proc.stderr.read().decode(errors='replace');rc=proc.wait()
    if rc:raise RuntimeError(err)
    assert c.decode_count(tmp)==n
    os.replace(tmp,final)
    return {'file':final.name,'frames':n,'duration_s':n/c.FPS,'axis':'Y','mode':'rotating 3-D orthographic maximum intensity projection','angle_step_deg':360/n,'rotation_degrees':360,'ap_vertical':bool(ap),'ap_sign':ap,'rotation_level':level,'volume_shape_zyx':list(shape),'voxel_um_zyx':vox.tolist(),'ray_raster':[r.rw,r.rh],'ray_step_um':float(min(vox)),'fixed_physical_fit':True,'source_lut_level':c.LEVEL,'display_destripe':False,'bytes':final.stat().st_size,'codec':codec,'renderer':r.renderer}
   except Exception as e:
    if proc.poll() is None:proc.kill()
    proc.wait()
    print('ROTATION_ENCODER_ERROR',codec,str(e),flush=True)
    if codec=='libx264' or c.ENCODER!='auto':raise
 finally:r.close()
 raise RuntimeError('no encoder')
