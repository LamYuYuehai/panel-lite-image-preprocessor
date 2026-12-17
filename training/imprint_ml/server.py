"""Local annotation HTTP service. Standard library only; ML runs in a CLI subprocess.

Run: python -m imprint_ml.server --store PATH --photo-root PATH
No account, cloud service, external upload or Classic-result modification.
"""
from __future__ import annotations
import argparse
import copy
import datetime
import hashlib
import gzip
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import math
import mimetypes
import os
from pathlib import Path
import re
import signal
import socket
import subprocess
import sys
import threading
import time
from urllib.parse import parse_qs, unquote, urlsplit
import uuid
import zipfile
import zlib

from .contracts.annotations import AnnotationError, blank_annotation, validate_annotation, VERIFIED_SOURCES

HERE=Path(__file__).resolve().parent
PROJECT=HERE.parent
HEADS=('center','foreground','boundary')
class ExclusiveThreadingHTTPServer(ThreadingHTTPServer):
 """Let the kernel reject a second Windows listener on this endpoint."""
 allow_reuse_address=False
 allow_reuse_port=False
 def server_bind(self):
  if sys.platform=='win32':self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
  return super().server_bind()

OPERATIONS={
 'prepare_dataset':{'--manifest','--annotations','--output','--policy','--patch-size'},
 'train':{'--dataset','--run-dir','--steps','--patch-size','--batch-size','--seed','--threads','--resume','--init-checkpoint','--learning-rate','--device','--no-augment','--loss-style'},
 'predict':{'--checkpoint','--image','--out-dir','--tile-size','--overlap','--batch-size','--threads'},
 'evaluate':{'--dataset','--checkpoint','--output','--threads'},
 'export_onnx':{'--checkpoint','--out-dir','--image','--tile-size','--threads'},
 'export_segmentation_review':{'--checkpoint','--image','--output','--tile-size','--overlap','--threads','--expected-image-sha256'},
 'compare_runs':{'--reports','--output'},
 'model_select':{'--registry','--checkpoint','--classic','--rollback'},
 'fixed_compare':{'--case','--out','--probabilities','--neural-weight','--classic-image-weight'},
 'evaluate_instances':{'--predictions','--annotation','--manifest','--training-manifest','--matching-rules','--output'},
 'native_process':{'--image','--out-dir','--checkpoint','--probabilities','--classic-source','--parameters-json','--strict-model','--threads','--tile-size','--overlap','--batch-size','--engine','--neural-weight','--classic-image-weight'},
 'prepare_classifier':{'--manifest','--annotations','--output','--crop-size','--context-scale','--policy'},
 'train_classifier':{'--dataset','--run-dir','--steps','--batch-size','--threads','--init-checkpoint','--resume','--learning-rate','--architecture'},
 'predict_classifier':{'--checkpoint','--image','--instances','--output','--threads'},
 'export_classifier':{'--checkpoint','--dataset','--out-dir','--threads'},
 'classifier_select':{'--registry','--checkpoint','--disable','--rollback'},
 'source_search':{'--image','--output','--scales','--max-candidates','--threshold-mad'},
}

def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def digest(data):return hashlib.sha256(data).hexdigest()
def backend_fingerprint():
 """Captured at Store startup; never advertises newer disk code as loaded."""
 files={'server.py':Path(__file__),'workspace.py':HERE/'workspace.py','batch_review.py':HERE/'batch_review.py','workspace_io.py':HERE/'workspace_io.py','annotation_exports.py':HERE/'annotation_exports.py','__main__.py':HERE/'__main__.py','source_proposals.py':HERE/'source_proposals.py','manual_refinement.py':HERE/'manual_refinement.py','contracts/annotations.py':HERE/'contracts/annotations.py','contracts/learning_workspace.py':HERE/'contracts/learning_workspace.py','contracts/class_references.py':HERE/'contracts/class_references.py'}
 files['candidate_archive.py']=HERE/'candidate_archive.py'
 files['classification.py']=HERE/'classification.py'
 files['export_segmentation_review.py']=HERE/'export_segmentation_review.py'
 if (HERE/'residual_classifier.py').exists():files['residual_classifier.py']=HERE/'residual_classifier.py'
 files['spatial_review.py']=HERE/'spatial_review.py'
 files['readonly_source_cache.py']=HERE/'readonly_source_cache.py'
 hashes={name:digest(path.read_bytes())for name,path in files.items()}
 return {'protocol':'imprint-local-workspaces-v1','files':hashes,'sha256':digest(json.dumps(hashes,sort_keys=True).encode())}
class WindowsOwnedJob:
 """A private kernel job: attach a suspended launcher before it can spawn.

 Uses only standard-library ctypes. Handles, not process-name or PID searches,
 determine termination ownership. Toolhelp is used solely to resume the initial
 thread of the not-yet-running launcher we just created.
 """
 def __init__(self):
  import ctypes
  from ctypes import wintypes as w
  self.c=ctypes;self.w=w;self.k=ctypes.WinDLL('kernel32',use_last_error=True);self.handle=None
  class Basic(ctypes.Structure):
   _fields_=[('PerProcessUserTimeLimit',ctypes.c_int64),('PerJobUserTimeLimit',ctypes.c_int64),('LimitFlags',w.DWORD),('MinimumWorkingSetSize',ctypes.c_size_t),('MaximumWorkingSetSize',ctypes.c_size_t),('ActiveProcessLimit',w.DWORD),('Affinity',ctypes.c_size_t),('PriorityClass',w.DWORD),('SchedulingClass',w.DWORD)]
  class IO(ctypes.Structure):_fields_=[(x,ctypes.c_uint64)for x in ('ReadOperationCount','WriteOperationCount','OtherOperationCount','ReadTransferCount','WriteTransferCount','OtherTransferCount')]
  class Extended(ctypes.Structure):_fields_=[('BasicLimitInformation',Basic),('IoInfo',IO),('ProcessMemoryLimit',ctypes.c_size_t),('JobMemoryLimit',ctypes.c_size_t),('PeakProcessMemoryUsed',ctypes.c_size_t),('PeakJobMemoryUsed',ctypes.c_size_t)]
  class Accounting(ctypes.Structure):_fields_=[(x,ctypes.c_int64)for x in ('TotalUserTime','TotalKernelTime','ThisPeriodTotalUserTime','ThisPeriodTotalKernelTime')]+[(x,w.DWORD)for x in ('TotalPageFaultCount','TotalProcesses','ActiveProcesses','TotalTerminatedProcesses')]
  class Thread(ctypes.Structure):_fields_=[('dwSize',w.DWORD),('cntUsage',w.DWORD),('th32ThreadID',w.DWORD),('th32OwnerProcessID',w.DWORD),('tpBasePri',w.LONG),('tpDeltaPri',w.LONG),('dwFlags',w.DWORD)]
  self.Accounting=Accounting;self.Thread=Thread;k=self.k
  k.CreateJobObjectW.argtypes=[ctypes.c_void_p,w.LPCWSTR];k.CreateJobObjectW.restype=w.HANDLE
  k.SetInformationJobObject.argtypes=[w.HANDLE,ctypes.c_int,ctypes.c_void_p,w.DWORD];k.SetInformationJobObject.restype=w.BOOL
  k.AssignProcessToJobObject.argtypes=[w.HANDLE,w.HANDLE];k.AssignProcessToJobObject.restype=w.BOOL
  k.QueryInformationJobObject.argtypes=[w.HANDLE,ctypes.c_int,ctypes.c_void_p,w.DWORD,ctypes.c_void_p];k.QueryInformationJobObject.restype=w.BOOL
  k.TerminateJobObject.argtypes=[w.HANDLE,w.UINT];k.TerminateJobObject.restype=w.BOOL
  k.CloseHandle.argtypes=[w.HANDLE];k.CloseHandle.restype=w.BOOL
  k.CreateToolhelp32Snapshot.argtypes=[w.DWORD,w.DWORD];k.CreateToolhelp32Snapshot.restype=w.HANDLE
  k.Thread32First.argtypes=[w.HANDLE,ctypes.POINTER(Thread)];k.Thread32Next.argtypes=[w.HANDLE,ctypes.POINTER(Thread)]
  k.OpenThread.argtypes=[w.DWORD,w.BOOL,w.DWORD];k.OpenThread.restype=w.HANDLE
  k.ResumeThread.argtypes=[w.HANDLE];k.ResumeThread.restype=w.DWORD
  self.handle=k.CreateJobObjectW(None,None)
  if not self.handle:raise ctypes.WinError(ctypes.get_last_error())
  info=Extended();info.BasicLimitInformation.LimitFlags=0x2000 # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
  if not k.SetInformationJobObject(self.handle,9,ctypes.byref(info),ctypes.sizeof(info)):
   error=ctypes.WinError(ctypes.get_last_error());self.close();raise error
 def attach_and_resume(self,process):
  c=self.c;k=self.k
  if not k.AssignProcessToJobObject(self.handle,int(process._handle)):raise c.WinError(c.get_last_error())
  snap=k.CreateToolhelp32Snapshot(4,0)
  if snap==c.c_void_p(-1).value:raise c.WinError(c.get_last_error())
  ids=[];entry=self.Thread();entry.dwSize=c.sizeof(entry)
  try:
   more=k.Thread32First(snap,c.byref(entry))
   while more:
    if entry.th32OwnerProcessID==process.pid:ids.append(entry.th32ThreadID)
    more=k.Thread32Next(snap,c.byref(entry))
  finally:k.CloseHandle(snap)
  if len(ids)!=1:raise OSError('Suspended owned launcher must have exactly one initial thread')
  handle=k.OpenThread(2,False,ids[0]) # THREAD_SUSPEND_RESUME
  if not handle:raise c.WinError(c.get_last_error())
  try:
   if k.ResumeThread(handle)==0xffffffff:raise c.WinError(c.get_last_error())
  finally:k.CloseHandle(handle)
 def active_processes(self):
  value=self.Accounting()
  if not self.k.QueryInformationJobObject(self.handle,1,self.c.byref(value),self.c.sizeof(value),None):raise self.c.WinError(self.c.get_last_error())
  return value.ActiveProcesses
 def terminate(self):
  if not self.k.TerminateJobObject(self.handle,1):raise self.c.WinError(self.c.get_last_error())
  deadline=time.monotonic()+10
  while self.active_processes():
   if time.monotonic()>deadline:raise TimeoutError('Owned job still has active processes after termination')
   time.sleep(.01)
 def close(self):
  if self.handle:self.k.CloseHandle(self.handle);self.handle=None

def terminate_owned_tree(process,tree=None):
 """Stop only a live Popen owned by this Store, including venv redirector children.

 Windows termination uses the private job handle assigned before launch execution;
 no user-supplied PID, shell command, process-name lookup or system-wide kill.
 """
 if process.poll()is not None:raise ValueError('Owned job already exited; no process will be terminated')
 if os.name=='nt':
  if tree is None:raise OSError('Live owned job has no private kernel job handle; refusing an unscoped termination')
  before=tree.active_processes();tree.terminate();process.wait(timeout=10)
  receipt={'method':'windows_private_job_object','launcher_pid':process.pid,'active_processes_before':before,'active_processes_after':tree.active_processes(),'tree_termination_succeeded':True}
 else:
  # Every job starts its own session below. Refuse a shared process group.
  if os.getpgid(process.pid)!=process.pid:raise OSError('Owned job is not an isolated process group; refusing group termination')
  os.killpg(process.pid,signal.SIGKILL);process.wait(timeout=10)
  receipt={'method':'posix_owned_session_killpg','launcher_pid':process.pid,'signal':'SIGKILL','tree_termination_succeeded':True}
 receipt['launcher_exit_code']=process.returncode
 return receipt
def load_json(path):
 from .workspace_io import read_json
 return read_json(path)
def inside(path,root):
 path=Path(path).resolve()
 if not path.is_relative_to(Path(root).resolve()):raise ValueError('Path is outside the configured local directory')
 return path
def safe_id(value):
 if not isinstance(value,str)or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',value):raise ValueError('Invalid local record ID')
 return value
def draft(actor='local-ui-draft',source='unresolved'):
 return {'source':source,'actor':actor,'version':'annotation-v1-local'}
def same_content(a,b):
 def strip(v):
  if isinstance(v,dict):return {k:strip(x)for k,x in v.items()if k not in ('provenance','review_ready')}
  if isinstance(v,list):return [strip(x)for x in v]
  return v
 return strip(a)==strip(b)

PNG_DECODER='stdlib-png-raster-v1/Pillow-RGB-convention/EXIF-upright/no-canvas-readback'
def _png_parts(data):
 """Static PNG chunks with CRC/size checks. W3C PNG3, no color transform."""
 if not data.startswith(b'\x89PNG\r\n\x1a\n'):raise ValueError('Not a PNG original')
 chunks=[];pos=8;ended=False
 while pos+12<=len(data):
  size=int.from_bytes(data[pos:pos+4],'big');kind=data[pos+4:pos+8];end=pos+12+size
  if end>len(data):raise ValueError('Truncated PNG chunk')
  body=memoryview(data)[pos+8:pos+8+size]
  crc=zlib.crc32(body,zlib.crc32(kind))&0xffffffff
  if crc!=int.from_bytes(data[pos+8+size:end],'big'):raise ValueError('PNG chunk CRC mismatch')
  if kind==b'acTL':raise ValueError('Animated PNG is not a static original photo')
  if kind not in (b'IHDR',b'PLTE',b'IDAT',b'IEND')and kind[0]&32==0:raise ValueError('Unsupported critical PNG chunk')
  chunks.append((kind,body));pos=end
  if kind==b'IEND':ended=True;break
 if not ended or not chunks or chunks[0][0]!=b'IHDR' or len(chunks[0][1])!=13:raise ValueError('Invalid PNG header/end')
 if sum(k==b'IHDR'for k,_ in chunks)!=1 or chunks[-1][1]:raise ValueError('Duplicate PNG header or nonempty end chunk')
 if sum(k==b'PLTE'for k,_ in chunks)>1 or sum(k==b'eXIf'for k,_ in chunks)>1:raise ValueError('Ambiguous duplicate PNG palette/EXIF')
 idat=[i for i,(k,_)in enumerate(chunks)if k==b'IDAT']
 if not idat or idat!=list(range(idat[0],idat[-1]+1)):raise ValueError('PNG IDAT chunks must be consecutive')
 if any(k==b'PLTE'and i>idat[0]for i,(k,_)in enumerate(chunks)):raise ValueError('PNG palette follows image data')
 head=chunks[0][1];w=int.from_bytes(head[:4],'big');h=int.from_bytes(head[4:8],'big');depth,color,compression,filtering,interlace=head[8:13]
 valid={0:(1,2,4,8,16),2:(8,16),3:(1,2,4,8),4:(8,16),6:(8,16)}
 if color not in valid or depth not in valid[color]or compression or filtering or interlace not in(0,1):raise ValueError('Unsupported PNG sample/filter mode')
 if not 1<=w<=20000 or not 1<=h<=20000 or w*h>36_000_000:raise ValueError('PNG original exceeds36MP or supported dimensions')
 orientation=1
 for kind,body in chunks:
  if kind!=b'eXIf':continue
  b=bytes(body);b=b[6:]if b.startswith(b'Exif\0\0')else b
  if len(b)<8 or b[:2]not in(b'II',b'MM'):raise ValueError('Invalid PNG EXIF metadata')
  order='little'if b[:2]==b'II'else'big'
  def number(p,n):
   if p<0 or p+n>len(b):raise ValueError('Invalid PNG EXIF offset')
   return int.from_bytes(b[p:p+n],order)
  if number(2,2)!=42:raise ValueError('Invalid PNG EXIF TIFF marker')
  at=number(4,4);count=number(at,2)
  if count>4096:raise ValueError('PNG EXIF directory is too large')
  for i in range(count):
   e=at+2+i*12
   if number(e,2)==274 and number(e+2,2)==3 and number(e+4,4)==1:
    value=number(e+8,2)
    if not 1<=value<=8:raise ValueError('Invalid PNG EXIF orientation')
    orientation=value
 return chunks,w,h,depth,color,interlace,orientation

def decode_png_rgb(data):
 """Lossless sample reconstruction; RGB conversion matches native Pillow.

 Alpha is discarded, not composited/premultiplied; gamma/ICC are not applied.
 RGB16 uses its high byte, while Pillow's I;16 gray→RGB clips integer values.
 The browser never reads pixels from a privacy/color-managed canvas.
 """
 chunks,w,h,depth,color,interlace,orientation=_png_parts(data)
 channels={0:1,2:3,3:1,4:2,6:4}[color];bpp=max(1,(channels*depth+7)//8)
 passes=[(0,0,1,1)]if interlace==0 else[(0,0,8,8),(4,0,8,8),(0,4,4,8),(2,0,4,4),(0,2,2,4),(1,0,2,2),(0,1,1,2)]
 plan=[];expected=0
 for x0,y0,dx,dy in passes:
  pw=max(0,(w-x0+dx-1)//dx);ph=max(0,(h-y0+dy-1)//dy)
  if not pw or not ph:continue
  stride=(pw*channels*depth+7)//8;plan.append((x0,y0,dx,dy,pw,ph,stride));expected+=(stride+1)*ph
 compressed=b''.join(body for kind,body in chunks if kind==b'IDAT')
 try:
  inflator=zlib.decompressobj();raw=inflator.decompress(compressed,expected+1)
 except zlib.error as error:raise ValueError('PNG compressed raster is corrupt')from error
 if len(raw)!=expected or not inflator.eof or inflator.unconsumed_tail or inflator.unused_data:raise ValueError('PNG raster length/end differs from header')
 palette=next((bytes(body)for kind,body in chunks if kind==b'PLTE'),None)
 if color==3 and(palette is None or not 3<=len(palette)<=768 or len(palette)%3):raise ValueError('PNG indexed image has no valid palette')
 output=bytearray(w*h*3);at=0
 def paeth(a,b,c):
  p=a+b-c;aa=abs(p-a);bb=abs(p-b);cc=abs(p-c)
  return a if aa<=bb and aa<=cc else b if bb<=cc else c
 for x0,y0,dx,dy,pw,ph,stride in plan:
  previous=bytearray(stride)
  for row_index in range(ph):
   mode=raw[at];at+=1;row=bytearray(raw[at:at+stride]);at+=stride
   if mode>4:raise ValueError('Invalid PNG row filter')
   if mode:
    for i in range(stride):
     left=row[i-bpp]if i>=bpp else 0;up=previous[i];corner=previous[i-bpp]if i>=bpp else 0
     predictor=left if mode==1 else up if mode==2 else(left+up)//2 if mode==3 else paeth(left,up,corner)
     row[i]=(row[i]+predictor)&255
   yy=y0+row_index*dy
   if color==2 and depth==8 and dx==1:
    start=(yy*w+x0)*3;output[start:start+pw*3]=row
   elif color==6 and depth==8 and dx==1:
    start=(yy*w+x0)*3;end=start+pw*3;output[start:end:3]=row[0::4];output[start+1:end:3]=row[1::4];output[start+2:end:3]=row[2::4]
   else:
    for x in range(pw):
     if depth<8:
      bit=x*depth;value=(row[bit//8]>>(8-depth-bit%8))&((1<<depth)-1)
      if color==0:value=value*255//((1<<depth)-1);pixel=bytes((value,value,value))
      else:
       if value*3+3>len(palette):raise ValueError('PNG palette index is outside PLTE')
       pixel=palette[value*3:value*3+3]
     elif color==3:
      value=row[x]
      if value*3+3>len(palette):raise ValueError('PNG palette index is outside PLTE')
      pixel=palette[value*3:value*3+3]
     elif color in(0,4):
      p=x*channels*(depth//8);value=min(255,int.from_bytes(row[p:p+2],'big'))if depth==16 and color==0 else row[p]
      pixel=bytes((value,value,value))
     else:
      p=x*channels*(depth//8);step=depth//8;pixel=bytes((row[p],row[p+step],row[p+2*step]))
     dest=(yy*w+x0+x*dx)*3;output[dest:dest+3]=pixel
   previous=row
 if orientation!=1:
  ow,oh=(h,w)if orientation in(5,6,7,8)else(w,h);oriented=bytearray(len(output))
  for y in range(h):
   for x in range(w):
    xx,yy=(w-1-x,y)if orientation==2 else(w-1-x,h-1-y)if orientation==3 else(x,h-1-y)if orientation==4 else(y,x)if orientation==5 else(h-1-y,x)if orientation==6 else(h-1-y,w-1-x)if orientation==7 else(y,w-1-x)
    a=(y*w+x)*3;b=(yy*ow+xx)*3;oriented[b:b+3]=output[a:a+3]
  output=oriented;w,h=ow,oh
 return bytes(output),w,h

def image_metadata(data):
 """Read dimensions/EXIF, never decode or modify image pixels."""
 if data.startswith(b'\x89PNG\r\n\x1a\n')and len(data)>=24:
  _,w,h,_,_,_,orientation=_png_parts(data);kind='png'
 elif data[:2]==b'\xff\xd8':
  w=h=0;kind='jpg';orientation=1;offset=2
  while offset+4<=len(data):
   if data[offset]!=255:break
   while offset<len(data)and data[offset]==255:offset+=1
   if offset>=len(data):break
   marker=data[offset];offset+=1
   if marker in (217,218):break
   if marker==1 or 208<=marker<=215:continue
   size=int.from_bytes(data[offset:offset+2],'big');start=offset+2;end=offset+size
   if size<2 or end>len(data):raise ValueError('Invalid JPEG metadata')
   if marker in (192,193,194,195,197,198,199,201,202,203,205,206,207)and size>=7:
    h=int.from_bytes(data[start+1:start+3],'big');w=int.from_bytes(data[start+3:start+5],'big')
   if marker==225 and data[start:start+6]==b'Exif\x00\x00':
    t=start+6
    if t+8<=end:
     order='little'if data[t:t+2]==b'II'else'big'
     def number(p,n):return int.from_bytes(data[p:p+n],order)
     table=t+number(t+4,4)
     if t<=table and table+2<=end:
      for i in range(min(number(table,2),4096)):
       entry=table+2+i*12
       if entry+12>end:break
       if number(entry,2)==274 and number(entry+2,2)==3 and number(entry+4,4)==1:
        value=number(entry+8,2)
        if 1<=value<=8:orientation=value
   offset=end
  if not w or not h:raise ValueError('JPEG dimensions not found')
 else:raise ValueError('Import an original JPEG or PNG')
 if not 1<=w<=20000 or not 1<=h<=20000 or w*h>36_000_000:raise ValueError('Original image exceeds 36 MP or supported dimensions')
 return {'encoded_width':w,'encoded_height':h,'width':h if orientation in (5,6,7,8)else w,
         'height':w if orientation in (5,6,7,8)else h,'exif_orientation':orientation,'extension':kind,
         'coordinate_space':'source','orientation_convention':'EXIF-upright original pixel centers'}

class Store:
 def __init__(self,path,photo_roots=(),ml_python=None,classic_source=None,review_mode='human'):
  if review_mode not in('human','agent_diagnostic'):raise ValueError('Invalid local review mode')
  self.review_mode=review_mode;self.backend_fingerprint=backend_fingerprint()
  self.root=Path(path).resolve();self.root.mkdir(parents=True,exist_ok=True)
  for name in ('images','photos','annotations','audits','jobs','exports'):(self.root/name).mkdir(exist_ok=True)
  self.photo_roots=[Path(p).resolve()for p in photo_roots]
  self.ml_python=Path(ml_python).resolve()if ml_python else None
  self.classic_source=Path(classic_source).resolve()if classic_source else HERE/'classic_reference'
  self.lock=threading.RLock();self.running={};self.job_records={};self.job_trees={}
  from .readonly_source_cache import ReadonlySourceCache
  self.readonly_sources=ReadonlySourceCache()
  from .workspace import Workspace
  self.workspace=Workspace(self)
  from .batch_review import BatchReview
  self.batch_review=BatchReview(self)
 def write(self,path,value,compact=False):
  path=inside(path,self.root);path.parent.mkdir(parents=True,exist_ok=True)
  tmp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
  with tmp.open('x',encoding='utf8')as f:json.dump(value,f,indent=None if compact else 2,separators=(',',':')if compact else None,ensure_ascii=False,allow_nan=False);f.flush();os.fsync(f.fileno())
  for delay in (.01,.03,.1,.2,.4):
   try:os.replace(tmp,path);self.readonly_sources.invalidate(path);return
   except PermissionError:time.sleep(delay)
  raise OSError('Local save is locked; prior version remains intact. Completed temporary JSON retained: '+str(tmp))
 def photo(self,ident):
  from .batch_review import reject_practice
  reject_practice(dict(photo_id=ident));return load_json(self.root/'photos'/(safe_id(ident)+'.json'))
 def photos(self):return [load_json(p)for p in sorted((self.root/'photos').glob('*.json'))]
 def image_path(self,photo):return inside(self.root/photo['local_image_path'],self.root/'images')
 def import_image(self,data,filename,pixel_sha=None,decoder=None):
  meta=image_metadata(data);sha=digest(data);ident='photo-'+sha[:24]
  if pixel_sha is not None and not re.fullmatch('[0-9a-f]{64}',pixel_sha):raise ValueError('Invalid decoded RGB SHA256')
  with self.lock:
   existing=self.root/'photos'/(ident+'.json')
   if existing.exists():
    photo=load_json(existing)
    if pixel_sha and photo.get('source_pixel_sha256')not in (None,pixel_sha):raise ValueError('Decoded source pixel hash differs from this saved original')
    if pixel_sha and not photo.get('source_pixel_sha256'):return self.bind_pixels(ident,pixel_sha,decoder)
    return photo
   target=self.root/'images'/(sha+'.'+meta['extension'])
   if not target.exists():
    with target.open('xb')as f:f.write(data)
   if digest(target.read_bytes())!=sha:raise OSError('Original image bytes failed local readback')
   photo={'photo_id':ident,'filename':Path(filename).name,'image_file_sha256':sha,'source_pixel_sha256':pixel_sha,
    'pixel_hash_status':'client_reported_pending_dataset_verification'if pixel_sha else'not_decoded',
    'decoder_provenance':decoder,'local_image_path':target.relative_to(self.root).as_posix(),
    'panel_id':'unassigned_conservative_group','capture_session_id':'unknown','split':'development',
    'conditions':[],'H':[[1,0,0],[0,1,0],[0,0,1]],'H_inverse':[[1,0,0],[0,1,0],[0,0,1]],'ROI':None,
    'created_at':utc(),**meta}
   self.write(existing,photo)
   if pixel_sha:self._initial(photo)
   return photo
 def import_local(self,path,pixel_sha=None,decoder=None):
  path=Path(path).resolve()
  if not any(path.is_relative_to(root)for root in self.photo_roots):raise ValueError('Image path is not under a configured --photo-root')
  if not path.is_file()or path.suffix.lower()not in ('.jpg','.jpeg','.png'):raise ValueError('Original JPEG/PNG path required')
  return self.import_image(path.read_bytes(),path.name,pixel_sha,decoder)
 def bind_pixels(self,ident,pixel_sha,decoder):
  if not re.fullmatch('[0-9a-f]{64}',str(pixel_sha)):raise ValueError('Invalid decoded RGB SHA256')
  with self.lock:
   photo=self.photo(ident)
   if photo.get('source_pixel_sha256')not in (None,pixel_sha):raise ValueError('Source RGB changed; use a different original photo record')
   photo.update(source_pixel_sha256=pixel_sha,pixel_hash_status='client_reported_pending_dataset_verification',decoder_provenance=decoder)
   self.write(self.root/'photos'/(ident+'.json'),photo);self._initial(photo)
   return photo
 def _initial(self,photo):
  folder=self.root/'annotations'/photo['photo_id'];folder.mkdir(exist_ok=True)
  if not (folder/'current.json').exists():
   doc=blank_annotation(photo['photo_id'],photo['source_pixel_sha256'])
   self._commit(photo,doc,'original_import')
 def annotation(self,ident,revision=None):
  photo=self.photo(ident)
  if not photo.get('source_pixel_sha256'):raise ValueError('Decode and bind the original source RGB first')
  folder=self.root/'annotations'/ident
  return load_json(folder/('current.json'if revision is None else f'revision_{int(revision):06d}.json'))
 def versions(self,ident):
  return [{'revision':x['revision'],'saved_at':x.get('saved_at'),'annotation_status':x.get('annotation_status'),
           'action':x.get('save_action'),'provenance':x['provenance']}for x in (load_json(p)for p in sorted((self.root/'annotations'/safe_id(ident)).glob('revision_*.json')))]
 def _commit(self,photo,doc,action):
  from .batch_review import reject_practice
  reject_practice(doc)
  # Workspace performs the extended validator (including the original base
  # validator), original bounds and manual-controls consistency exactly once.
  self.workspace.validate_document(doc,photo)
  folder=self.root/'annotations'/photo['photo_id'];folder.mkdir(exist_ok=True)
  revision=doc['revision'];target=folder/f'revision_{revision:06d}.json'
  if target.exists():raise ValueError('Annotation revision already exists; reload before saving')
  doc.update(saved_at=utc(),save_action=action)
  self.write(target,doc);self.write(folder/'current.json',doc)
  return doc
 def _bounds(self,doc,photo):
  def points(value):
   if isinstance(value,dict):
    for k,v in value.items():
     if k in ('xy','polygon','points','observed_source_polygon')and v is not None:
      seq=[v]if k=='xy'else v
      for p in seq:
       low=0 if k=='xy'else-.5000001;hi=.0 if k=='xy'else.5000001
       if not(low<=p[0]<=photo['width']-1+hi and low<=p[1]<=photo['height']-1+hi):raise ValueError('Annotation point is outside the upright original image')
     elif k not in ('candidate_reference','imported_provenance_claim'):points(v)
   elif isinstance(value,list):
    for item in value:points(item)
  points(doc)
 def sanitize(self,value,previous=None):
  if isinstance(value,list):
   key='instance_id'if any(isinstance(x,dict)and'instance_id'in x for x in value)else'region_id'
   old={x.get(key):x for x in previous or[]if isinstance(x,dict)}if isinstance(previous,list)else{}
   return [self.sanitize(v,old.get(v.get(key))if isinstance(v,dict)and key in v else(previous[i]if isinstance(previous,list)and i<len(previous)else None))for i,v in enumerate(value)]
  if not isinstance(value,dict):return value
  out={k:self.sanitize(v,previous.get(k)if isinstance(previous,dict)else None)for k,v in value.items()}
  if 'provenance'in value:
   supplied=value['provenance'];prior=previous.get('provenance',{})if isinstance(previous,dict)else{}
   if supplied.get('source')in VERIFIED_SOURCES:
    if prior.get('source')in VERIFIED_SOURCES and same_content(value,previous):out['provenance']=copy.deepcopy(prior)
    else:
     out['imported_provenance_claim']=copy.deepcopy(supplied);out['provenance']=draft()
     if out.get('state')=='confirmed':out['state']='candidate'
     if out.get('state')=='complete':out['state']='candidate_complete'
  if out.get('missing_kind')=='true_missing'and out.get('presence',{}).get('provenance',{}).get('source')not in VERIFIED_SOURCES:
   out['candidate_missing_kind']='true_missing';out['missing_kind']='none';out['presence']['state']='unknown'
  return out
 def save_annotation(self,ident,doc,base_revision):
  with self.lock:
   if doc.get('editing_scope',{}).get('partial_document'):raise ValueError('Partial review documents must use annotation-items; unseen source records cannot be replaced')
   photo=self.photo(ident);previous=self.annotation(ident)
   if base_revision!=previous['revision']:raise ValueError('Revision conflict; reload before saving to avoid losing another local edit')
   if doc.get('photo_id')!=ident or doc.get('source_pixel_sha256')!=photo['source_pixel_sha256']:raise ValueError('Annotation import/source identity mismatch')
   doc=self.sanitize(copy.deepcopy(doc),previous);doc['photo_id']=ident;doc['source_pixel_sha256']=photo['source_pixel_sha256']
   old_instances={x['instance_id']:x for x in previous['instances']}
   for item in doc.get('instances',[]):
    old=old_instances.get(item.get('instance_id'),{})
    for head,block in [('center','center'),('foreground','outer'),('boundary','outer')]:
     if item.get('supervision',{}).get(head)and not old.get('supervision',{}).get(head):
      item[block]['provenance']=draft()
      if item[block].get('state')=='confirmed':item[block]['state']='candidate'
      if item[block].get('state')=='complete':item[block]['state']='candidate_complete'
      for arc in item[block].get('arcs',[]):arc['provenance']=draft()
   doc.update(revision=previous['revision']+1,parent_revision=previous['revision'],annotation_status='draft',provenance=draft())
   return self._commit(photo,doc,'draft_save')
 def confirm(self,ident,payload):
  from .batch_review import reject_practice
  reject_practice(payload)
  with self.lock:
   photo=self.photo(ident);doc=self.annotation(ident)
   if payload.get('base_revision')!=doc['revision']:raise ValueError('Revision conflict; save/reload before confirmation')
   reviewer=str(payload.get('reviewer','')).strip()
   if not reviewer or payload.get('acknowledgement')is not True:raise ValueError('Explicit human confirmation and a reviewer name are required')
   source='agent_reviewed'if self.review_mode=='agent_diagnostic'else payload.get('source','human_verified')
   if self.review_mode=='human'and source not in VERIFIED_SOURCES:raise ValueError('Confirmation source must be human_verified or user_accepted')
   verified=source in VERIFIED_SOURCES
   selected={key:set(payload.get(key,[]))for key in ('instance_ids','region_ids','ignore_region_ids','inner_body_instance_ids','class_instance_ids','reference_instance_ids','presence_instance_ids','center_instance_ids','foreground_instance_ids','boundary_instance_ids')}
   scoped=set.union(set(),*(selected[k]for k in('presence_instance_ids','center_instance_ids','foreground_instance_ids','boundary_instance_ids')))
   if selected['instance_ids']&scoped:raise ValueError('Choose full-object confirmation or explicit fields for an instance, not both')
   if not any(selected.values()):raise ValueError('Mark the reviewed objects/regions before confirming')
   action_id='confirm-'+uuid.uuid4().hex;stamp=utc();audit_ref='audits/'+action_id+'.json'
   provenance={'source':source,'actor':reviewer,'reviewer':reviewer,'confirmed_at':stamp,'version':doc['revision']+1,
    'confirmation':{'kind':'explicit_user_action'if verified else'agent_diagnostic_action','action_id':action_id,'audit_ref':audit_ref},
    'identity_basis':'self_declared_local_reviewer; no account authentication'if verified else'server_fixed_agent_diagnostic_mode; not human truth'}
   geometry=self.workspace.geometry(photo,doc)
   geometry_selected=selected['instance_ids']|selected['foreground_instance_ids']|selected['boundary_instance_ids']
   conflicts=[e for e in geometry['overlaps']if set(e['instance_ids'])&geometry_selected]
   if geometry_selected and(not geometry['overlap_check_available']or geometry['errors']or conflicts):raise ValueError('Resolve invalid/overlapping outline drafts before confirmation; neighbors are never modified')
   found=set()
   for instance in doc['instances']:
    if instance['instance_id']not in selected['instance_ids']:continue
    found.add(instance['instance_id'])
    if not instance.get('review_ready'):raise ValueError('An object was not explicitly marked reviewed')
    if instance.get('candidate_missing_kind')=='true_missing':
     if not str(instance.get('absence_evidence','')).strip():raise ValueError('True missing needs a recorded independent absence evidence note')
     instance['missing_kind']='true_missing';instance['presence']['state']='absent'
    instance['presence']['provenance']=copy.deepcopy(provenance)
    instance['center']['provenance']=copy.deepcopy(provenance)
    if instance['center'].get('xy')is not None and instance.get('supervision',{}).get('center')and instance['presence']['state']=='present':instance['center']['state']='confirmed'if verified else'candidate'
    instance['outer']['provenance']=copy.deepcopy(provenance)
    if instance['outer']['state']=='candidate_complete':instance['outer']['state']='complete'if verified else'candidate_complete'
    for arc in instance['outer'].get('arcs',[]):arc['provenance']=copy.deepcopy(provenance)
    instance['review_ready']=False
   # New explicit scopes leave unrelated blocks and supervision flags intact.
   # A closed outline has one provenance in annotation-v1, so single-head
   # confirmation cannot implicitly promote an enabled, unreviewed other head.
   for instance in doc['instances']:
    identity=instance['instance_id']
    fields=[name for name in('presence','center','foreground','boundary')if identity in selected[name+'_instance_ids']]
    if not fields:continue
    found.add(identity);outer=instance['outer'];supervision=instance.get('supervision',{})
    if not instance.get('review_ready')and not all((instance.get('center',{})if f=='center'else instance.get('presence',{})if f=='presence'else outer).get('review_ready')for f in fields):raise ValueError('Each selected field must be explicitly marked reviewed')
    closed=outer['state']in('candidate_complete','complete')
    for chosen,other in(('foreground','boundary'),('boundary','foreground')):
     if chosen in fields and other not in fields and closed and supervision.get(other)and outer.get('provenance',{}).get('source')not in VERIFIED_SOURCES:raise ValueError('Closed foreground/boundary share provenance: select both enabled heads or explicitly disable the unselected head before confirming')
    if'foreground'in fields and not closed:raise ValueError('Foreground confirmation requires an actual closed outer annotation, never a partial footprint')
    if'boundary'in fields and not closed and not outer.get('arcs'):raise ValueError('Boundary confirmation requires an actual closed path or explicit open arcs')
    if'presence'in fields:
     if instance.get('candidate_missing_kind')=='true_missing':
      if not str(instance.get('absence_evidence','')).strip():raise ValueError('True missing requires independent absence evidence')
      instance['missing_kind']='true_missing';instance['presence']['state']='absent'
     instance['presence']['provenance']=copy.deepcopy(provenance);instance['presence']['review_ready']=False
    if'center'in fields:
     instance['center']['provenance']=copy.deepcopy(provenance)
     if instance['center'].get('xy')is not None and supervision.get('center')and instance['presence']['state']=='present':instance['center']['state']='confirmed'if verified else'candidate'
     instance['center']['review_ready']=False
    if'foreground'in fields or('boundary'in fields and closed):
     outer['provenance']=copy.deepcopy(provenance)
     if outer['state']=='candidate_complete':outer['state']='complete'if verified else'candidate_complete'
    if'boundary'in fields:
     for arc in outer.get('arcs',[]):arc['provenance']=copy.deepcopy(provenance)
    if'foreground'in fields or'boundary'in fields:outer['review_ready']=False
    instance['review_ready']=False
   for instance in doc['instances']:
    if instance['instance_id']not in selected['inner_body_instance_ids']:continue
    body=instance.get('inner_body')
    if not isinstance(body,dict)or not body.get('review_ready'):raise ValueError('An inner body was not explicitly marked reviewed')
    found.add(instance['instance_id']);body['provenance']=copy.deepcopy(provenance)
    if body['state']=='candidate_complete':body['state']='complete'if verified else'candidate_complete'
    body['review_ready']=False
   for instance in doc['instances']:
    if instance['instance_id']in selected['class_instance_ids']:
     label=instance.get('physical_role_annotation')
     if not isinstance(label,dict)or label.get('label')not in('Jet','Drain')or label.get('label')!=instance.get('physical_role'):raise ValueError('Select an explicit Jet/Drain label before class confirmation')
     if label.get('review_ready')is not True:raise ValueError('The class was not explicitly marked reviewed')
     label.update(state='confirmed'if verified else'candidate',provenance=copy.deepcopy(provenance),review_ready=False);found.add(instance['instance_id'])
    if instance['instance_id']in selected['reference_instance_ids']:
     label=instance.get('physical_role_annotation',{});reference=label.get('reference_sample',{})
     if not reference.get('enabled')or reference.get('review_ready')is not True:raise ValueError('The class reference was not explicitly reviewed')
     reference.update(provenance=copy.deepcopy(provenance),review_ready=False);found.add(instance['instance_id'])
   for key,selected_key in [('regions','region_ids'),('ignore_regions','ignore_region_ids')]:
    for region in doc.get(key,[]):
     if region['region_id']not in selected[selected_key]:continue
     found.add(region['region_id'])
     if not region.get('review_ready'):raise ValueError('A region was not explicitly marked reviewed')
     region['provenance']=copy.deepcopy(provenance);region['review_ready']=False
   if found!=set.union(set(),*selected.values()):raise ValueError('Confirmation contains unknown record IDs')
   prior=doc['revision'];doc.update(revision=prior+1,parent_revision=prior,provenance=copy.deepcopy(provenance),annotation_status='partially_confirmed'if verified else'agent_reviewed_diagnostic')
   validate_annotation(doc,ident,photo['source_pixel_sha256'])
   self.write(self.root/audit_ref,{'action_id':action_id,'photo_id':ident,'reviewer':reviewer,'confirmed_at':stamp,
    'action':'confirm_marked_annotations'if verified else'agent_review_marked_annotations','selected':{k:sorted(v)for k,v in selected.items()},
    'previous_revision':prior,'new_revision':doc['revision'],'acknowledgement':True,'source':source,'identity_basis':'self_declared_local_human_action'if verified else'server_fixed_agent_diagnostic_mode'})
   return self._commit(photo,doc,'explicit_user_confirmation'if verified else'agent_diagnostic_review')
 def restore(self,ident,revision,base_revision):
  with self.lock:
   current=self.annotation(ident)
   if current['revision']!=base_revision:raise ValueError('Revision conflict')
   old=self.annotation(ident,revision);old.update(revision=current['revision']+1,parent_revision=current['revision'],restored_from_revision=revision)
   return self._commit(self.photo(ident),old,'restore_local_version')
 def candidate_item(self,photo,c):
  """Quarantine annotation-invalid geometry, never repair source coordinates.

  The conservative stdlib label gate can reject a nearly touching path that
  another geometry library accepts. This is not proof of physical invalidity.
  Rejected source fields remain archival evidence, with every head disabled.
  """
  raw=json.dumps(c,ensure_ascii=False,separators=(',',':'),allow_nan=True)
  if not isinstance(c,dict):c={}
  ident=str(c.get('instanceId',c.get('stableInstanceId','candidate-'+str(c.get('id',digest(raw.encode('utf8'))[:24])))))
  p=draft('imported-candidate','algorithm_pseudo');rejections=[]
  def reject(scope,reason):rejections.append({'scope':scope,'reason':str(reason),'interpretation':'Rejected by conservative annotation gate, not proof of physical absence or exact mathematical crossing','repair_applied':False})
  def points(value,n,center=False):
   if not isinstance(value,(list,tuple))or len(value)<n:return False
   for point in value:
    if not isinstance(point,(list,tuple))or len(point)!=2 or any(isinstance(x,bool)or not isinstance(x,(int,float))or not math.isfinite(x)for x in point):return False
    low=0 if center else-.5000001;hi=0 if center else.5000001
    if not(low<=point[0]<=photo['width']-1+hi and low<=point[1]<=photo['height']-1+hi):return False
   return True
  position_only=c.get('kind')=='source_position_review'or c.get('outerTargetStatus')=='source_position_review'
  # An explicitly measured first-fall/inner-body footprint is source evidence,
  # not an outer boundary. Do not relabel it as an outer arc even if a legacy
  # transport also contains contourPoints or stale sourcePartialOuterArcs.
  # Historical partial-outer reviews also used the generic measurementRole;
  # that alone must not discard their independently supported open outer arcs.
  footprint_only=not position_only and(c.get('sourceBoundaryRole')in('inner_body','source_footprint')or c.get('sourceObservationRole')=='inner_body_source_footprint_not_confirmed_outer'or(c.get('measurementRole')=='visible_source_footprint_not_final_outer'and c.get('sourceTraceIsConfirmedOuter')is False and c.get('eligibleForOuterBoundarySupervision')is False))
  xy=c.get('sourceReviewCenter',c.get('sourceFittedCenter',[c.get('x'),c.get('y')]if position_only else[c.get('centroidX'),c.get('centroidY')]))
  if not points([xy],1,True):reject('center','Missing, nonfinite or outside-original source center retained in archival source fields');xy=None
  review=position_only or footprint_only or c.get('outerTargetStatus')=='partial_outer_unresolved'or c.get('filledInstance')is False
  polygon=c.get('contourPoints')if not review else None
  if polygon is not None and not points(polygon,3):reject('outer.polygon','Invalid point structure or outside-original boundary');polygon=None
  arcs=[]
  raw_arcs=[]if position_only or footprint_only else c.get('sourcePartialOuterArcs',[])
  if not isinstance(raw_arcs,list):reject('outer.arcs','Open arc array is malformed');raw_arcs=[]
  for index,a in enumerate(raw_arcs):
   if not isinstance(a,dict)or a.get('closed',False)or not points(a.get('points'),2):reject(f'outer.arcs[{index}]','Not a finite in-bounds open source arc');continue
   arcs.append({'points':copy.deepcopy(a['points']),'closed':False,'provenance':copy.deepcopy(p)})
  state='candidate_complete'if polygon is not None else'partial'if arcs else'unknown'
  item={'instance_id':ident,'visual_class':c.get('visualClass','unknown'),'physical_role':'unknown',
   'presence':{'state':'unknown','provenance':copy.deepcopy(p)},'center':{'xy':copy.deepcopy(xy),'state':'candidate'if xy is not None else'unknown','provenance':copy.deepcopy(p)},
   'outer':{'state':state,'polygon':copy.deepcopy(polygon),'arcs':arcs,'provenance':copy.deepcopy(p)},
   'supervision':{h:False for h in HEADS},'review_ready':False,
   'candidate_reference':{'original_id':c.get('id'),'status':c.get('status'),'origin':'imported_algorithm_not_truth'}}
  observed=None if position_only else c.get('sourceReviewPoints',c.get('contourPoints'))
  if points(observed,3):item['observed_source_polygon']=copy.deepcopy(observed)
  elif observed is not None:reject('observed_source_polygon','Malformed/nonfinite/outside-original footprint retained only as archival source fields')
  if footprint_only:
   item['observed_source_polygon_role']='inner_body_source_footprint_not_confirmed_outer'
   item['candidate_reference'].update(measurement_role='visible_source_footprint_not_final_outer',source_boundary_role=c.get('sourceBoundaryRole','source_footprint'),source_observation_role=c.get('sourceObservationRole'),source_trace_is_confirmed_outer=False,eligible_for_outer_boundary_supervision=False,original_source_json=raw,original_source_sha256=digest(raw.encode('utf8')))
  inner=c.get('inner_body')
  if inner is not None:
   inner_polygon=inner.get('polygon')if isinstance(inner,dict)else None
   if isinstance(inner,dict)and inner.get('state')in ('candidate_complete','complete')and points(inner_polygon,3):
    item['inner_body']={'state':'candidate_complete','polygon':copy.deepcopy(inner_polygon),'provenance':copy.deepcopy(p),'review_ready':False}
   else:
    item['inner_body']={'state':'unknown','polygon':None,'provenance':copy.deepcopy(p),'review_ready':False}
    if inner_polygon is not None:reject('inner_body','Invalid or unknown inner-body candidate is not promoted to a complete polygon')
  def validate():
   probe=blank_annotation(photo['photo_id'],photo['source_pixel_sha256']);probe['instances']=[item]
   validate_annotation(probe,photo['photo_id'],photo['source_pixel_sha256']);self._bounds(probe,photo)
  # Outer and inner are independent: a failed inner cannot discard valid outer.
  for _ in range(3):
   try:validate();break
   except AnnotationError as error:
    message=str(error)
    if '.inner_body'in message:
     body=item['inner_body'];old=body.get('polygon')
     if points(old,3):body['observed_source_polygon']=copy.deepcopy(old)
     body.update(state='unknown',polygon=None);reject('inner_body',message)
    elif '.outer.'in message:
     old=item['outer'].get('polygon')
     if points(old,3):item['observed_source_polygon']=copy.deepcopy(old)
     item['outer'].update(state='unknown',polygon=None,arcs=[]);reject('outer',message)
    else:raise
  validate()
  if rejections:
   item['candidate_import_rejections']=rejections
   item['candidate_reference'].update(quarantined_original_json=raw,quarantined_original_sha256=digest(raw.encode('utf8')),source_coordinates_modified=False,annotation_geometry_authority=False)
  if position_only:
   trace=c.get('sourceObservedTracePoints')
   if points(trace,2):item['observed_source_trace']={'points':copy.deepcopy(trace),'closed':False,'annotation_geometry_authority':False}
   item['candidate_reference'].update(kind='source_position_review',sourcePresenceState=c.get('sourcePresenceState'),canRecoverVisible=False,source_role=c.get('physicalRole','unknown'),original_source_json=raw,original_source_sha256=digest(raw.encode('utf8')),annotation_geometry_authority=False)
  return item
 def proposal_fingerprint(self,item):
  body={k:v for k,v in item.items()if k!='candidate_reference'}
  return digest(json.dumps(body,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode('utf8'))
 def candidate_refresh_allowed(self,item):
  reference=item.get('candidate_reference',{});fingerprint=reference.get('proposal_fingerprint')
  if not fingerprint:return False,'Legacy proposal has no immutable untouched fingerprint; preserve for review'
  if fingerprint!=self.proposal_fingerprint(item):return False,'Annotation changed since imported proposal; preserve local edits'
  if reference.get('frame_unbound'):return False,'Old proposal frame is unbound; preserve for source review'
  if item.get('review_ready')or any(item.get('supervision',{}).values()):return False,'Reviewed or supervised annotation is never automatically replaced'
  if any(item.get(k)for k in ('note','absence_evidence','review_notes','annotation_action')):return False,'Local annotation notes/actions are preserved'
  def untouched(value):
   if isinstance(value,dict):
    if value.get('review_ready'):return False
    if 'provenance'in value and value['provenance'].get('source')!='algorithm_pseudo':return False
    return all(untouched(v)for k,v in value.items()if k!='candidate_reference')
   if isinstance(value,list):return all(untouched(v)for v in value)
   return True
  if not untouched(item):return False,'Human, user, agent or local-draft provenance is preserved'
  return True,'Untouched bound algorithm proposal'
 def legacy_teacher_refresh_allowed(self,item,photo):
  """Eligibility only; Workspace separately requires explicit current-byte pins.

  No fingerprint is manufactured. Unknown local drafts, edited fields, class
  decisions and reviewed data remain protected even with a caller's opt-in.
  """
  reference=item.get('candidate_reference',{})
  if reference.get('proposal_fingerprint'):return False,'Fingerprint-bearing candidates use the normal untouched-proposal guard'
  if reference.get('origin')!='imported_algorithm_not_truth'or reference.get('original_id')is None:return False,'Not an explicitly imported legacy algorithm proposal'
  if reference.get('frame_unbound')or reference.get('source_pixel_sha256')!=photo['source_pixel_sha256']:return False,'Legacy imported frame is not bound to this original RGB'
  allowed={'instance_id','visual_class','physical_role','presence','center','outer','supervision','review_ready','candidate_reference','observed_source_polygon','inner_body','candidate_import_rejections','observed_source_polygon_role','observed_source_trace'}
  if set(item)-allowed:return False,'Extra local, class, teacher or editing fields are preserved'
  if item.get('physical_role','unknown')!='unknown'or item.get('presence',{}).get('state')!='unknown':return False,'Legacy migration only refreshes unknown presence and unknown physical class'
  if any(item.get('supervision',{}).values())or item.get('review_ready'):return False,'Reviewed or supervised annotations are protected'
  if item.get('center',{}).get('state')not in ('candidate','unknown')or item.get('outer',{}).get('state')not in ('candidate_complete','partial','unknown'):return False,'Confirmed or special source states are protected'
  body=item.get('inner_body')
  if body is not None and body.get('state')not in ('candidate_complete','unknown'):return False,'Confirmed inner-body geometry is protected'
  def plain(value):
   if isinstance(value,dict):
    if any(value.get(k)for k in ('note','review_note','review_notes','annotation_action','annotation_history','editing_actions','manual_geometry')):return False
    if value.get('review_ready'):return False
    if 'provenance'in value:
     p=value['provenance']
     if p.get('source')!='algorithm_pseudo'or p.get('actor')!='imported-candidate'or any(k in p for k in ('reviewer','confirmed_at','confirmation','teacher_run_id')):return False
    return all(plain(v)for k,v in value.items()if k not in ('candidate_reference','candidate_import_rejections'))
   if isinstance(value,list):return all(plain(v)for v in value)
   return True
  if not plain(item):return False,'Human, user, agent or unresolved draft evidence remains protected'
  return True,'Explicitly authorized source-bound legacy AI proposal; no human authority'
 def candidates(self,ident,value,base_revision,origin=None):
  from .batch_review import reject_practice
  from .candidate_archive import archive_candidates
  reject_practice(value)
  photo=self.photo(ident);doc=self.annotation(ident)
  if not isinstance(value,dict)or any(not isinstance(value.get(key,[]),list)for key in ('contours','outerBoundaryReviews','sourcePositionReviews')):raise ValueError('Candidate JSON must contain contour/review arrays')
  if value.get('sourcePixelSHA256')and value['sourcePixelSHA256']!=photo['source_pixel_sha256']:raise ValueError('Candidate JSON belongs to different source pixels')
  if value.get('sourceWidth',photo['width'])!=photo['width']or value.get('sourceHeight',photo['height'])!=photo['height']:raise ValueError('Candidate source dimensions differ from this original')
  frame_bound=value.get('sourcePixelSHA256')==photo['source_pixel_sha256']
  imported=[];existing={c['instance_id']:i for i,c in enumerate(doc['instances'])};incoming=set();quarantined=[];duplicates=0;refreshed=0;preserved=[]
  from .contracts.learning_workspace import deleted_instance_ids
  pending=doc.setdefault('candidate_pending_proposals',[]);tombstones=deleted_instance_ids(doc)
  draft_path=self.root/'drafts'/ident/'current.json';editing=load_json(draft_path)if draft_path.exists()else None
  current_rows={x['instance_id']:x for x in doc['instances']}
  edited_ids={a['instance_id']for a in(editing or{}).get('annotation',{}).get('instances',[])if current_rows.get(a['instance_id'])!=a}
  if editing:edited_ids|=deleted_instance_ids(editing.get('annotation',{}))
  def hold(item,reason):
   pending[:]=[x for x in pending if x.get('instance_id')!=item['instance_id']]
   pending.append({'instance_id':item['instance_id'],'reason':reason,'received_at':utc(),'annotation_revision':doc['revision']+1,'candidate':copy.deepcopy(item),'supervision_authority':False})
   preserved.append({'instance_id':item['instance_id'],'reason':reason})
  source_rows=value.get('contours',[])+value.get('outerBoundaryReviews',[])+value.get('sourcePositionReviews',[])
  references=archive_candidates(self,photo,source_rows,copy.deepcopy(origin),source_frame_bound=frame_bound)
  for c,source_reference in zip(source_rows,references):
   item=self.candidate_item(photo,c);ident_c=item['instance_id']
   reference=item['candidate_reference'];reference['source_reference']=source_reference
   for field in('original_source_json','quarantined_original_json'):reference.pop(field,None)
   if item.get('observed_source_polygon')is not None and item.get('outer',{}).get('polygon')==item['observed_source_polygon']:
    item['observed_source_polygon_ref']=dict(kind='outer.polygon',sha256=digest(json.dumps(item['observed_source_polygon'],ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()),lossless_equal=True)
    item.pop('observed_source_polygon')
   if ident_c in incoming:duplicates+=1;continue
   incoming.add(ident_c);item['candidate_reference'].update(version=value.get('version'),source_pixel_sha256=value.get('sourcePixelSHA256'),frame_unbound=not frame_bound,frame_binding='source_pixel_sha256_exact'if frame_bound else'unbound_legacy_coordinates',proposal_origin=copy.deepcopy(origin or{'kind':'manual_candidate_json'}))
   if not frame_bound:
    def unbind(v):
     if isinstance(v,dict):
      if 'provenance'in v:v['provenance']=draft('imported-frame-unbound-candidate')
      for k,x in v.items():
       if k!='candidate_reference':unbind(x)
     elif isinstance(v,list):
      for x in v:unbind(x)
    unbind(item)
   item['candidate_reference']['proposal_fingerprint']=self.proposal_fingerprint(item)
   if item.get('candidate_import_rejections'):quarantined.append({'instance_id':ident_c,'reasons':item['candidate_import_rejections']})
   if ident_c in tombstones:hold(item,'Locally deleted annotation is not silently restored');continue
   if ident_c in edited_ids:hold(item,'An editing draft or draft deletion is preserved; merge explicitly after source review');continue
   if ident_c in existing:
    index=existing[ident_c];old=doc['instances'][index];allowed,reason=self.candidate_refresh_allowed(old)
    if allowed and frame_bound:
     item['candidate_reference']['history']=copy.deepcopy(old['candidate_reference'].get('history',[]))+[{'previous_annotation_revision':doc['revision'],'previous_origin':copy.deepcopy(old['candidate_reference'].get('proposal_origin')),'previous_proposal_fingerprint':old['candidate_reference']['proposal_fingerprint']}]
     doc['instances'][index]=item;pending[:]=[x for x in pending if x.get('instance_id')!=ident_c];refreshed+=1
    else:hold(item,reason if not allowed else'Unbound new frame cannot replace a bound proposal')
   else:imported.append(item)
  doc['instances']+=imported
  not_seen=[x['instance_id']for x in doc['instances']if x.get('candidate_reference')and x['instance_id']not in incoming]
  doc['candidate_import_report']={'imported':len(imported),'refreshed_untouched':refreshed,'preserved_existing':preserved,'pending_proposals':len(preserved),'not_seen_in_new_proposal':not_seen,'not_seen_is_physical_absence':False,'frame_bound':frame_bound,'duplicate_ids_skipped':duplicates,'quarantined':quarantined,'policy':'Only untouched bound algorithm proposals may refresh; preserve local review/history; missing IDs are never true missing','imported_at':utc()}
  return self.save_annotation(ident,doc,base_revision)
 def candidate_source(self,ident,instance_id):
  from .candidate_archive import resolve_reference
  photo=self.photo(ident);doc=self.annotation(ident);item=next((a for a in doc['instances']if a['instance_id']==instance_id),None)
  if item is None:raise ValueError('Unknown source instance')
  reference=item.get('candidate_reference',{});source=reference.get('source_reference')
  if source:return dict(photo_id=ident,instance_id=instance_id,**resolve_reference(self,photo,source))
  if reference.get('source_pixel_sha256')!=photo['source_pixel_sha256']:raise ValueError('Legacy source archive is not bound to this original RGB')
  raw=reference.get('original_source_json',reference.get('quarantined_original_json'))
  if raw is None:raise ValueError('This legacy candidate has no original raw payload; saved measured geometry is retained')
  expected=reference.get('original_source_sha256',reference.get('quarantined_original_sha256'))
  if expected and digest(raw.encode('utf8'))!=expected:raise ValueError('Archived source row hash differs')
  return dict(photo_id=ident,instance_id=instance_id,raw_json=raw,source_bound=True,legacy_inline=True,annotation_truth=False)
 def metadata(self,ident,payload):
  with self.lock:
   p=self.photo(ident)
   for k in ('panel_id','capture_session_id','split','conditions','ROI','H','H_inverse'):
    if k in payload:p[k]=payload[k]
   if p['split']not in ('development','train','validation','test'):raise ValueError('Invalid dataset split')
   if not str(p['panel_id']).strip()or not str(p['capture_session_id']).strip():raise ValueError('Panel/capture group must be explicit or use the conservative unknown group')
   for old in self.photos():
    if old['photo_id']!=ident and old['panel_id']==p['panel_id']and old['split']!=p['split']:raise ValueError('The same panel cannot cross train/validation/test groups')
   self.write(self.root/'photos'/(ident+'.json'),p);return p
 def dataset(self):
  photos=[]
  for p in self.photos():
   if not p.get('source_pixel_sha256'):continue
   photos.append({**p,'image_space':'source','image_path':str(self.image_path(p)),'image_pixel_sha256':p['source_pixel_sha256'],'image_dimensions':[p['width'],p['height']],
    'source':{'pixel_sha256':p['source_pixel_sha256'],'encoded_path':str(self.image_path(p)),'encoded_sha256':p['image_file_sha256'],'upright_dimensions':[p['width'],p['height']],'width':p['width'],'height':p['height'],'orientation':'upright'},
    'annotation_path':str(self.root/'annotations'/p['photo_id']/'current.json')})
  return {'schema_version':'imprint-dataset-v1','photos':photos,'annotation_files':[p['annotation_path']for p in photos],'independent_test_available':False,
    'scope':'Local annotation manifest. Pixel hashes must be independently verified by prepare_dataset; development sources are not blind tests.'}
 def export_package(self,ids,include_images=False):
  stream=io.BytesIO();manifest={'format':'imprint-local-annotation-package-v1','created_at':utc(),'photos':[]}
  with zipfile.ZipFile(stream,'w',zipfile.ZIP_DEFLATED)as z:
   for ident in ids:
    photo=self.photo(ident);doc=self.annotation(ident);entry=copy.deepcopy(photo)
    entry['annotation_entry']='annotations/'+ident+'.json';z.writestr(entry['annotation_entry'],json.dumps(doc,ensure_ascii=False,indent=2))
    if include_images:
     entry['image_entry']='images/'+self.image_path(photo).name;z.writestr(entry['image_entry'],self.image_path(photo).read_bytes())
    manifest['photos'].append(entry)
   z.writestr('manifest.json',json.dumps(manifest,ensure_ascii=False,indent=2))
  return stream.getvalue()
 def import_package(self,data):
  with self.lock,zipfile.ZipFile(io.BytesIO(data))as z:
   info=z.infolist()
   if len(info)>2000 or sum(x.file_size for x in info)>500_000_000:raise ValueError('Annotation package is too large')
   if any('..'in Path(x.filename).parts or x.filename.startswith(('/','\\'))or'\\'in x.filename for x in info):raise ValueError('Unsafe package entry')
   manifest=json.loads(z.read('manifest.json'))
   from .batch_review import reject_practice
   reject_practice(manifest)
   if manifest.get('format')!='imprint-local-annotation-package-v1':raise ValueError('Unsupported local annotation package')
   documents={item['annotation_entry']:json.loads(z.read(item['annotation_entry']))for item in manifest['photos']}
   for document in documents.values():reject_practice(document)
   result=[]
   for item in manifest['photos']:
    if item.get('image_entry'):
     raw=z.read(item['image_entry'])
     if digest(raw)!=item['image_file_sha256']:raise ValueError('Package original image hash mismatch')
     photo=self.import_image(raw,item['filename'],item.get('source_pixel_sha256'),item.get('decoder_provenance'))
    else:
     photo=self.photo(item['photo_id'])
     if photo['image_file_sha256']!=item['image_file_sha256']:raise ValueError('Package source does not match local photo')
    doc=documents[item['annotation_entry']];current=self.annotation(photo['photo_id'])
    # An imported human claim is not a new local human action. Preserve it as
    # metadata, downgrade supervision provenance until a real local confirmation.
    doc=self.sanitize(doc,None)
    for bucket in ('instances','regions','ignore_regions'):
     for item in doc.get(bucket,[]):
      item['review_ready']=False
      if isinstance(item.get('inner_body'),dict):item['inner_body']['review_ready']=False
    self.save_annotation(photo['photo_id'],doc,current['revision']);result.append(photo['photo_id'])
   return result
 def job(self,operation,args,request_context=None,owner_run_id=None):
  if operation not in OPERATIONS:raise ValueError('Operation is not in the fixed ML CLI whitelist')
  if self.ml_python is None or not self.ml_python.is_file():raise ValueError('Configure --ml-python with the separate ML environment before running a real job')
  if not isinstance(args,list)or len(args)>80 or any(not isinstance(x,str)or'\x00'in x or len(x)>4096 for x in args):raise ValueError('CLI args must be a short string list')
  for token in args:
   if token.startswith('-')and token.split('=',1)[0]not in OPERATIONS[operation]:raise ValueError('CLI flag is not allowed for this operation: '+token)
  with self.lock:
   if self.workspace_reservation is not None and self.workspace_reservation!=owner_run_id:raise ValueError('A reserved local learning workflow is running')
   if any(p.poll()is None for p in self.running.values()):raise ValueError('A local ML job is already running')
   ident='job-'+uuid.uuid4().hex;folder=self.root/'jobs'/ident;folder.mkdir()
   command=[str(self.ml_python),'-m','imprint_ml',operation,*args]
   record={'job_id':ident,'operation':operation,'command':command,'created_at':utc(),'status':'starting','exit_code':None,'log_path':str(folder/'stdout.log')}
   if request_context is not None:record['requestContext']=copy.deepcopy(request_context)
   self.write(folder/'job.json',record)
   stream=(folder/'stdout.log').open('wb')
   tree=None;process=None
   try:
    tree=WindowsOwnedJob()if os.name=='nt'else None
    process=subprocess.Popen(command,cwd=PROJECT,stdout=stream,stderr=subprocess.STDOUT,shell=False,
     creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)|(4 if tree else 0),start_new_session=os.name!='nt') # CREATE_SUSPENDED on Windows
    if tree:tree.attach_and_resume(process)
   except OSError as error:
    if process is not None and process.poll()is None:process.terminate();process.wait(10)
    if tree:tree.close()
    stream.write(str(error).encode('utf8'));stream.close();record.update(status='failed_to_start',error=str(error),finished_at=utc());self.write(folder/'job.json',record);raise
   self.running[ident]=process;self.job_records[ident]=record;self.job_trees[ident]=tree;record.update(status='running',actual_pid=process.pid,launcher_pid=process.pid,pid_scope='Popen launcher; Windows venv may execute a child worker',process_ownership='private_windows_job'if tree else'private_posix_session');self.write(folder/'job.json',record)
   def wait():
    code=process.wait();stream.close()
    with self.lock:
     cancelled=code!=0 and record.get('cancellation',{}).get('tree_termination_succeeded',False)
     record.update(exit_code=code,status='cancelled'if cancelled else'completed'if code==0 else'failed',finished_at=utc())
     if operation=='native_process'and '--out-dir'in args:
      summary=Path(args[args.index('--out-dir')+1])/'summary.json'
      if summary.is_file():
       try:record['nativeSummary']=load_json(summary)
       except (ValueError,OSError)as error:record['nativeSummaryError']=str(error)
     self.write(folder/'job.json',record)
     if tree:tree.close()
   threading.Thread(target=wait,daemon=True).start();return record
 def cancel_job(self,ident):
  ident=safe_id(ident)
  with self.lock:
   process=self.running.get(ident);record=self.job_records.get(ident)
   if process is None or record is None or process.poll()is not None:raise ValueError('No live owned job to cancel')
   if record.get('actual_pid')!=process.pid:raise ValueError('Owned launcher identity differs; refusing cancellation')
   request={'requested_at':utc(),'launcher_pid':process.pid,'tree_termination_succeeded':False}
   record.update(status='cancelling',cancellation=request);path=self.root/'jobs'/ident/'job.json';self.write(path,record)
   try:receipt=terminate_owned_tree(process,self.job_trees.get(ident))
   except (OSError,subprocess.TimeoutExpired,TimeoutError)as error:
    request.update(error=str(error),finished_at=utc());record.update(status='running'if process.poll()is None else'failed');self.write(path,record);raise OSError('Could not confirm owned task-tree cancellation: '+str(error))from error
   request.update(receipt,finished_at=utc());self.write(path,record)
   return {'ok':True,'job_id':ident,'status':'cancellation_requested'if receipt['tree_termination_succeeded']else'already_exited','cancellation':copy.deepcopy(request)}
 def jobs(self):return [load_json(p)for p in sorted((self.root/'jobs').glob('*/job.json'))]
 def job_detail(self,ident,offset=None):
  """Legacy-compatible detail with the actual current/last child log.

  A composite workflow has no stdout stream of its own. Missing historical
  log files are reported as unavailable without inventing bytes or changing
  the durable task status, so one saved task cannot block app initialization.
  """
  ident=safe_id(ident);folder=self.root/'jobs'/ident;job=load_json(folder/'job.json');child=None;log_ident=ident;notice=None
  if job.get('is_workspace_workflow'):
   log_ident=job.get('current_child_job_id')or next(iter(reversed(job.get('child_job_ids',[]))),None)
   if log_ident:
    child_path=self.root/'jobs'/safe_id(log_ident)/'job.json'
    if child_path.is_file():child=load_json(child_path)
    else:notice='Recorded child task metadata is unavailable; saved workflow status is unchanged'
   else:notice='Workflow has no child log yet; no synthetic parent log is created'
  log=self.root/'jobs'/safe_id(log_ident)/'stdout.log'if log_ident else None;available=log is not None and log.is_file();total=log.stat().st_size if available else 0;start=max(0,int(offset))if offset is not None else max(0,total-64000);chunk=b''
  if available:
   with log.open('rb')as stream:stream.seek(start);chunk=stream.read(64000)
  elif notice is None:notice='Actual process log is unavailable; saved task status is unchanged'
  return dict(job=job,text=chunk.decode('utf8','replace'),start_offset=start,next_offset=start+len(chunk),total_bytes=total,tail=offset is None,
   child_job=child,log_job_id=log_ident,log_scope='actual_workflow_child'if job.get('is_workspace_workflow')else'actual_process',log_available=available,log_notice=notice)
 def artifact_path(self,value):
  path=Path(value).resolve()
  if not any(path.is_relative_to(root)for root in (self.root/'jobs',self.root/'models',self.root/'classifiers',(HERE/'experiments').resolve(),(HERE/'pretrained').resolve())):raise ValueError('Artifact is outside local jobs, cached models or imprint experiments')
  if not path.is_file()or(path.suffix.lower()not in('.png','.jpg','.jpeg','.json','.csv','.npz','.npy','.onnx','.pt','.txt','.log')and not path.name.endswith('.json.gz')):raise ValueError('Unsupported local artifact')
  return path
 def artifacts(self,ident):
  job=load_json(self.root/'jobs'/safe_id(ident)/'job.json');roots=[self.root/'jobs'/ident]
  # Keep the browser-import package visible even when many prepared patches fill
  # the existing 500-entry artifact limit. The full job scan is still retained.
  review=roots[0]/'segmentation_review'
  if review.is_dir():roots.insert(0,review)
  for flag in ('--out-dir','--run-dir','--output','--out'):
   if flag in job.get('command',[]):
    value=Path(job['command'][job['command'].index(flag)+1]).resolve()
    try:
     inside(value,self.root/'jobs')
    except ValueError:
     try:inside(value,HERE/'experiments')
     except ValueError:continue
    roots.append(value if value.is_dir()else value.parent)
  result=[];seen=set()
  for root in roots:
   for p in root.rglob('*'):
    if len(result)>=500:break
    if not p.is_file()or p.resolve()in seen:continue
    try:p=self.artifact_path(p)
    except ValueError:continue
    seen.add(p);result.append({'path':str(p),'name':p.name,'bytes':p.stat().st_size,'preview':p.suffix.lower()=='.png'})
  return result
 def models(self):
  entries=[]
  for root in (self.root/'jobs',self.root/'models',self.root/'classifiers',HERE/'experiments',HERE/'pretrained'):
   for p in root.rglob('*.pt'):
    if len(entries)>=200:break
    p=self.artifact_path(p);report=p.parent/'training_report.json'
    try:meta=load_json(report)if report.is_file()else{}
    except (OSError,ValueError):meta={}
    classifier=p.is_relative_to(self.root/'classifiers')or bool(meta.get('class_counts'))
    scope=meta.get('training_scope','not_reported');synthetic=scope=='synthetic_contract_only'
    entries.append({'path':str(p),'name':p.name,'bytes':p.stat().st_size,'model_type':'instance_classifier'if classifier else'segmentation_candidate',
     'training_scope':scope,'training_policy':meta.get('training_policy'),'diagnostic':True,'synthetic_test_model':synthetic,'selection_eligible':not synthetic,
     'selection_requires_checkpoint_validation':True,'independent_accuracy_established':False})
  registry=self.root/'model_registry.json'
  return {'models':entries,'segmentation_models':[x for x in entries if x['model_type']=='segmentation_candidate'and x['selection_eligible']],'classifiers':[x for x in entries if x['model_type']=='instance_classifier'and x['selection_eligible']],
   'synthetic_test_models':[x for x in entries if x['synthetic_test_model']],'registry_path':str(registry),'registry':load_json(registry)if registry.exists()else None}
 def predict_photo(self,ident,checkpoint):
  photo=self.photo(ident);path=self.artifact_path(checkpoint)
  if path.suffix.lower()!='.pt':raise ValueError('A local trained .pt checkpoint is required')
  registry_path=self.root/'model_registry.json';registry=load_json(registry_path)if registry_path.exists()else{};selected=registry.get('selected')
  if selected and Path(selected['checkpoint']).resolve()==path and digest(path.read_bytes())!=selected.get('sha256'):raise ValueError('Selected diagnostic model bytes changed; reselect a verified checkpoint instead of silently predicting with modified weights')
  out=self.root/'jobs'/('prediction-'+uuid.uuid4().hex)/'artifacts'
  return self.job('predict',['--checkpoint',str(path),'--image',str(self.image_path(photo)),'--out-dir',str(out),'--tile-size','256','--overlap','0.5','--threads','4'])
 def process_photo(self,ident,payload):
  """Daily source-image processing; annotations/old polygons are never inputs."""
  photo=self.photo(ident);engine=payload.get('engine','classic')
  if engine not in('classic','hybrid'):raise ValueError('Choose Classic reference or Hybrid experimental')
  strict=payload.get('strict_model',False)
  if not isinstance(strict,bool):raise ValueError('strict_model must be a boolean')
  parameters=payload.get('parameters_json',{})
  if not isinstance(parameters,dict):raise ValueError('Optional parameters JSON must be an object containing roi/parameters')
  json.dumps(parameters,allow_nan=False)
  if not self.classic_source.is_dir()or not(self.classic_source/'pipeline.py').is_file():raise ValueError('Packaged experimental Classic reference is missing; configure --classic-source')
  original=self.image_path(photo)
  if digest(original.read_bytes())!=photo['image_file_sha256']:raise ValueError('Stored original encoded bytes changed; processing refused')
  checkpoint=payload.get('checkpoint')if engine=='hybrid'else None
  if checkpoint:
   checkpoint=self.artifact_path(checkpoint)
   if checkpoint.suffix.lower()!='.pt':raise ValueError('Select a local trained .pt checkpoint')
   registry_path=self.root/'model_registry.json';selected=load_json(registry_path).get('selected')if registry_path.exists()else None
   if selected and Path(selected['checkpoint']).resolve()==checkpoint and digest(checkpoint.read_bytes())!=selected.get('sha256'):raise ValueError('Selected diagnostic checkpoint bytes changed')
  elif engine=='hybrid'and strict:raise ValueError('Strict Hybrid processing requires an explicitly selected trained model')
  request_dir=self.root/'jobs'/('native-request-'+uuid.uuid4().hex);request_dir.mkdir();parameter_path=request_dir/'parameters.json';self.write(parameter_path,parameters);out=request_dir/'artifacts'
  context={'photo_id':ident,'source_file_sha256':photo['image_file_sha256'],'source_pixel_sha256':photo.get('source_pixel_sha256'),'requestedEngine':engine,'checkpoint':str(checkpoint)if checkpoint else None,'strictModel':strict,'scope':'Experimental local Native reference; never replaces production Classic','missingModelFallback':engine=='hybrid'and not checkpoint}
  args=['--image',str(original),'--out-dir',str(out),'--classic-source',str(self.classic_source),'--parameters-json',str(parameter_path),'--engine',engine,'--threads','4','--tile-size','256','--overlap','0.5','--batch-size','4']
  if checkpoint:args+=['--checkpoint',str(checkpoint)]
  if strict:args+=['--strict-model']
  self.write(request_dir/'request.json',context)
  return self.job('native_process',args,context)
 def import_job_candidates(self,ident,job_id,base_revision,receipt_only=False):
  photo=self.photo(ident);job=load_json(self.root/'jobs'/safe_id(job_id)/'job.json')
  if job['operation']!='native_process'or job.get('status')!='completed'or job.get('exit_code')!=0:raise ValueError('Select an actually completed Native processing job')
  context=job.get('requestContext',{})
  if context.get('photo_id')not in(None,ident):raise ValueError('The processing job used another original photo')
  args=job['command'];out=Path(args[args.index('--out-dir')+1]).resolve();candidates=[out/'model.json.gz',out/'model.json'];path=next((p for p in candidates if p.is_file()),None)
  if path is None:raise ValueError('Actual processing model.json(.gz) artifact is missing')
  path=self.artifact_path(path);raw=path.read_bytes();value=json.loads(gzip.decompress(raw)if path.name.endswith('.gz')else raw)
  if value.get('sourcePixelSHA256')!=photo.get('source_pixel_sha256'):raise ValueError('Processing result source RGB SHA differs from the selected original; no annotations imported')
  if value.get('sourceFileSHA256')!=photo['image_file_sha256']:raise ValueError('Processing result original-file SHA differs; no annotations imported')
  annotation=self.candidates(ident,value,base_revision,{'kind':'completed_native_job','job_id':job_id,'artifact_sha256':digest(raw),'actual_engine':job.get('nativeSummary',{}).get('runtimeMode')})
  result={'artifact_sha256':digest(raw),'job_id':job_id,'source':'algorithm_pseudo','scope':'Draft import only; no human confirmation or automatic supervision'}
  if receipt_only:result['annotation_summary']=dict(photo_id=ident,revision=annotation['revision'],instance_count=len(annotation['instances']),annotation_sha256=digest((self.root/'annotations'/ident/'current.json').read_bytes()),candidate_import_report=annotation.get('candidate_import_report',{}))
  else:result['annotation']=annotation
  return result

def serve(store,host='127.0.0.1',port=9031):
 if host!='127.0.0.1':raise ValueError('The first local annotation service binds only to127.0.0.1')
 origin=f'http://127.0.0.1:{port}'
 web=HERE/'web';codec=PROJECT/'web_static';codec_files={'/codec/jpeg-source.js':codec/'jpeg-source.js'}
 codec_files.update({'/codec/'+p.relative_to(codec).as_posix():p for p in (codec/'vendor/jpeg').rglob('*')if p.is_file()})
 assets={'/':web/'index.html'}
 assets.update({'/'+p.relative_to(web).as_posix():p for p in web.rglob('*')if p.is_file()})
 assets.update(codec_files)
 class Handler(BaseHTTPRequestHandler):
  def send(self,code,value,ctype='application/json; charset=utf-8',filename=None,headers=None):
   data=json.dumps(value,ensure_ascii=False,allow_nan=False).encode('utf8')if not isinstance(value,bytes)else value
   try:
    self.send_response(code);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff')
    if filename:self.send_header('Content-Disposition','attachment; filename="'+filename+'"')
    for key,item in(headers or{}).items():self.send_header(key,str(item))
    self.end_headers();self.wfile.write(data)
   except (BrokenPipeError,ConnectionAbortedError,ConnectionResetError)as error:
    # A timed-out client does not roll back a completed Store operation. Do
    # not let this enter the route's OSError handler and attempt a second 500.
    self.close_connection=True;self.log_message('client_disconnected response_status=%s error=%s; stored operation state unchanged',code,type(error).__name__);return False
   return True
  def parsed(self):
   if self.headers.get('Host')!=f'127.0.0.1:{port}':raise ValueError('Loopback host mismatch')
   u=urlsplit(self.path);path=unquote(u.path)
   if '\\'in path or'\x00'in path or'..'in path.split('/'):raise ValueError('Invalid local URL')
   return path,parse_qs(u.query)
  def body(self):
   length=int(self.headers.get('Content-Length','-1'))
   if not 0<=length<=128_000_000:raise ValueError('Request is too large')
   data=self.rfile.read(length)
   if len(data)!=length:raise ValueError('Incomplete local request')
   return data
  def do_GET(self):
   try:
    path,q=self.parsed();parts=path.strip('/').split('/')
    if path=='/api/health':return self.send(200,{'ok':True,'mode':'local-annotation','schema':'imprint-annotation-v1','ml_python_configured':bool(store.ml_python),'training_in_browser':False,'review_mode':store.review_mode,'backend_fingerprint':store.backend_fingerprint})
    if path=='/api/config':return self.send(200,{'store':str(store.root),'photo_roots':[str(x)for x in store.photo_roots],'ml_python':str(store.ml_python)if store.ml_python else None,'classic_source':str(store.classic_source),'classic_source_available':(store.classic_source/'pipeline.py').is_file(),'operations':{k:sorted(v)for k,v in OPERATIONS.items()},'group_policy':'unassigned photos stay in one conservative development group','review_mode':store.review_mode,'backend_fingerprint':store.backend_fingerprint})
    if path=='/api/ui/summary':return self.send(200,store.workspace.summary())
    if path=='/api/ui/batches':return self.send(200,store.batch_review.batches())
    if len(parts)==4 and parts[:3]==['api','ui','batches']:return self.send(200,store.batch_review.detail(parts[3]))
    if path=='/api/ui/review-queue':return self.send(200,store.batch_review.queue(q.get('queue_id',['default'])[0],{k:v[0]for k,v in q.items()if k!='queue_id'}))
    if len(parts)==4 and parts[:3]==['api','ui','review-queue']:return self.send(200,store.batch_review.queue(parts[3],{k:v[0]for k,v in q.items()}))
    if path=='/api/ui/jobs':return self.send(200,{'jobs':store.jobs()})
    if path=='/api/ui/classes/pending':return self.send(200,{'pending':[{'photo_id':p['photo_id'],'instance_id':a['instance_id'],'physical_role':a.get('physical_role','unknown')}for p in store.photos()if p.get('source_pixel_sha256')for a in store.annotation(p['photo_id'])['instances']if a.get('physical_role_annotation',{}).get('state')!='confirmed']})
    if path=='/api/ui/classes/models':return self.send(200,store.models())
    if len(parts)==4 and parts[:3]==['api','ui','jobs']:return self.send(200,store.workspace.detail(parts[3]))
    if len(parts)==4 and parts[:3]==['api','ui','comparisons']:return self.send(200,store.workspace.detail(parts[3]))
    if len(parts)==5 and parts[:3]==['api','ui','photos']and parts[4]=='draft':return self.send(200,store.workspace.get_draft(safe_id(parts[3])))
    if len(parts)==5 and parts[:3]==['api','ui','photos']and parts[4]=='review-record':return self.send(200,store.workspace.review_record(safe_id(parts[3]),q.get('instance_ids',q.get('instance_id',[None]))[0],q.get('region_ids',q.get('region_id',[None]))[0],q.get('bucket',[None])[0],q.get('ignore_region_ids',[None])[0]))
    if len(parts)==6 and parts[:3]==['api','ui','photos']and parts[4]=='candidate-source':return self.send(200,store.candidate_source(safe_id(parts[3]),parts[5]))
    if path=='/api/photos':return self.send(200,{'photos':store.photos()})
    if path=='/api/local-files':
     files=[]
     for root in store.photo_roots:
      if root.is_dir():files +=[{'path':str(p),'name':p.name}for p in root.iterdir()if p.is_file()and p.suffix.lower()in('.jpg','.jpeg','.png')][:2000]
     return self.send(200,{'files':files})
    if len(parts)>=3 and parts[:2]==['api','photos']:
     ident=safe_id(parts[2])
     if len(parts)==4 and parts[3]=='image':
      p=store.image_path(store.photo(ident));return self.send(200,p.read_bytes(),mimetypes.guess_type(p.name)[0]or'application/octet-stream')
     if len(parts)==4 and parts[3]=='thumbnail':return self.send(200,store.workspace.thumbnail(ident).read_bytes(),'image/jpeg')
     if len(parts)==4 and parts[3]=='annotation':return self.send(200,store.annotation(ident))
     if len(parts)==4 and parts[3]=='versions':return self.send(200,{'versions':store.versions(ident)})
     if len(parts)==5 and parts[3]=='versions':return self.send(200,store.annotation(ident,int(parts[4])))
    if path=='/api/dataset/export':return self.send(200,store.dataset(),filename='imprint_dataset_manifest.json')
    if path=='/api/annotations/export':
     ids=q.get('photo_id',[])
     if not ids:raise ValueError('Select at least one photo')
     if q.get('format',['zip'])[0]=='json':return self.send(200,store.annotation(ids[0]),filename=ids[0]+'_annotation.json')
     return self.send(200,store.export_package(ids,q.get('include_images',['0'])[0]=='1'),'application/zip','imprint_annotations.zip')
    if path=='/api/jobs':return self.send(200,{'jobs':store.jobs()})
    if path=='/api/models':return self.send(200,store.models())
    if path=='/api/artifact':
     p=store.artifact_path(q.get('path',[''])[0]);return self.send(200,p.read_bytes(),mimetypes.guess_type(p.name)[0]or'application/octet-stream',p.name if q.get('download')else None)
    if len(parts)==4 and parts[:2]==['api','jobs']and parts[3]=='artifacts':return self.send(200,{'artifacts':store.artifacts(parts[2])})
    if len(parts)==3 and parts[:2]==['api','jobs']:
     return self.send(200,store.job_detail(parts[2],q['offset'][0]if'offset'in q else None))
    if path in assets:
     p=assets[path];return self.send(200,p.read_bytes(),{'js':'text/javascript','wasm':'application/wasm'}.get(p.suffix.lstrip('.'),mimetypes.guess_type(p.name)[0]or'application/octet-stream'))
    self.send(404,{'ok':False,'error':'Local resource not found'})
   except (ValueError,AnnotationError,FileNotFoundError,KeyError)as e:self.send(getattr(e,'status',400),{'ok':False,'error':str(e),'code':getattr(e,'code','invalid_request'),'details':getattr(e,'details',None)})
   except OSError as e:self.send(500,{'ok':False,'error':str(e)})
  def do_POST(self):
   try:
    path,q=self.parsed()
    if self.headers.get('Origin')not in(None,origin):raise ValueError('Cross-origin writes are not allowed')
    raw=self.body()
    if path=='/api/decode-png':
     rgb,width,height=decode_png_rgb(raw)
     return self.send(200,rgb,'application/octet-stream',headers={'X-Image-Width':width,'X-Image-Height':height,'X-Decoded-RGB-SHA256':digest(rgb),'X-Decoder-Provenance':PNG_DECODER})
    if path=='/api/photos/import':return self.send(201,{'photo':store.import_image(raw,q.get('filename',['original'])[0],self.headers.get('X-Source-Pixel-SHA256'),self.headers.get('X-Decoder-Provenance'))})
    if path=='/api/annotations/import-package':return self.send(201,{'photo_ids':store.import_package(raw)})
    data=json.loads(raw or b'{}');parts=path.strip('/').split('/')
    if not isinstance(data,dict):raise ValueError('Local JSON request must be an object')
    from .batch_review import reject_practice
    reject_practice(data)
    if path=='/api/ui/batches':return self.send(201,store.batch_review.save_batch(data))
    if len(parts)==4 and parts[:3]==['api','ui','batches']:return self.send(200,store.batch_review.save_batch(data,parts[3]))
    if len(parts)==4 and parts[:3]==['api','ui','review-queue']:return self.send(200,store.batch_review.update_queue(parts[3],data))
    if path=='/api/ui/browser-review/import':
     from .browser_review_import import import_browser_review
     return self.send(201,import_browser_review(store,data))
    if path=='/api/ui/teacher/import':return self.send(201,store.workspace.import_teacher(data))
    if path=='/api/ui/classes/import-references':return self.send(201,store.workspace.import_class_references(data))
    if path=='/api/ui/classes/predict':return self.send(201,store.workspace.class_predict(data))
    if path=='/api/ui/classes/model-select':return self.send(201,store.workspace.class_select(data))
    if path=='/api/ui/source-search':return self.send(201,store.workspace.source_search(data))
    if path=='/api/ui/spatial-review':return self.send(200,store.workspace.spatial_review(data))
    if path=='/api/ui/train':return self.send(201,store.workspace.train(data))
    if path=='/api/ui/compare':return self.send(201,store.workspace.compare(data))
    if len(parts)==5 and parts[:3]==['api','ui','photos']:
     ident=safe_id(parts[3]);action=parts[4]
     if action=='draft':return self.send(201,store.workspace.save_draft(ident,data))
     if action in('draft-items','annotation-items'):return self.send(201,store.workspace.save_record_items(ident,data,publish=action=='annotation-items'))
     if action=='confirm-items':return self.send(201,store.workspace.confirm_record_items(ident,data))
     if action=='edit':return self.send(201,store.workspace.edit(ident,data))
     if action=='export':return self.send(201,store.workspace.export_annotation(ident,data))
     if action=='apply-class-predictions':return self.send(201,store.workspace.apply_class_predictions(ident,data))
     if action=='apply-source-search':return self.send(201,store.workspace.apply_source_search(ident,data))
     if action=='refine-manual':return self.send(201,store.workspace.refine_manual(ident,data))
     if action=='select-region':return self.send(200,store.workspace.select_review_region(ident,data))
    if len(parts)==5 and parts[:3]==['api','ui','jobs']and parts[4]=='cancel':return self.send(200,store.workspace.cancel(parts[3]))
    if path=='/api/photos/import-local':return self.send(201,{'photo':store.import_local(data['path'],data.get('source_pixel_sha256'),data.get('decoder_provenance'))})
    if len(parts)==4 and parts[:2]==['api','photos']:
     ident=safe_id(parts[2]);action=parts[3]
     if action=='pixel-hash':return self.send(200,{'photo':store.bind_pixels(ident,data['source_pixel_sha256'],data.get('decoder_provenance'))})
     if action=='metadata':return self.send(200,{'photo':store.metadata(ident,data)})
     if action=='annotation':return self.send(201,{'annotation':store.save_annotation(ident,data['annotation'],data['base_revision'])})
     if action=='confirm':return self.send(201,{'annotation':store.confirm(ident,data)})
     if action=='restore':return self.send(201,{'annotation':store.restore(ident,data['revision'],data['base_revision'])})
     if action=='candidates':return self.send(201,{'annotation':store.candidates(ident,data['candidates'],data['base_revision'])})
    if path=='/api/jobs':return self.send(201,{'job':store.job(data['operation'],data.get('args',[]))})
    if path=='/api/predict-photo':return self.send(201,{'job':store.predict_photo(data['photo_id'],data['checkpoint'])})
    if path=='/api/process-photo':return self.send(201,{'job':store.process_photo(data['photo_id'],data)})
    if path=='/api/import-job-candidates':return self.send(201,store.import_job_candidates(data['photo_id'],data['job_id'],data['base_revision'],receipt_only=data.get('receipt_only')is True))
    if path=='/api/model-select':
     args=['--registry',str(store.root/'model_registry.json')]
     if data.get('rollback')is True:args+=['--rollback']
     elif data.get('classic')is True:args+=['--classic']
     else:args+=['--checkpoint',str(store.artifact_path(data['checkpoint']))]
     return self.send(201,{'job':store.job('model_select',args)})
    if path=='/api/dataset/save':
     target=store.root/'exports'/('dataset-'+uuid.uuid4().hex+'.json');store.write(target,store.dataset());return self.send(201,{'path':str(target),'policy':'verified_only recommended; original RGB hashes are independently verified by dataset preparation'})
    if len(parts)==4 and parts[:2]==['api','jobs']and parts[3]=='cancel':
     return self.send(200,store.workspace.cancel(parts[2]))
    self.send(404,{'ok':False,'error':'Unknown local operation'})
   except (ValueError,AnnotationError,FileNotFoundError,KeyError,zipfile.BadZipFile)as e:self.send(getattr(e,'status',400),{'ok':False,'error':str(e),'code':getattr(e,'code','invalid_request'),'details':getattr(e,'details',None)})
   except OSError as e:self.send(500,{'ok':False,'error':str(e)})
 server=ExclusiveThreadingHTTPServer((host,port),Handler)
 print(f'IMPRINT LOCAL ANNOTATION http://{host}:{port}/ STORE {store.root}',flush=True)
 server.serve_forever()

def main(argv=None):
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--store','--data-dir',dest='store',type=Path,default=HERE/'local_data');p.add_argument('--photo-root',type=Path,action='append',default=[])
 p.add_argument('--ml-python',type=Path);p.add_argument('--port',type=int,default=9031)
 p.add_argument('--classic-source',type=Path,help='Packaged experimental Native reference; never substitutes production web tools')
 p.add_argument('--review-mode',choices=['human','agent_diagnostic'],default='human')
 args=p.parse_args(argv);serve(Store(args.store,args.photo_root,args.ml_python,args.classic_source,args.review_mode),port=args.port)

if __name__=='__main__':main()
