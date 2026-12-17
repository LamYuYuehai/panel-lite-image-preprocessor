"""Bounded private ownership for immutable *file versions*, not mutable callers.

Only the workspace's audited read-only paths borrow a JSON tree. Public mutable
reads receive a deep copy, while the existing Store.annotation remains unchanged.
This is an ownership boundary, not a sandbox against hostile Python introspection.
Every hit opens the current resolved file and checks identity and change metadata;
Windows uses NTFS ChangeTime, not its creation-time-compatible st_ctime alone.
"""
from __future__ import annotations
import copy,ctypes,functools,hashlib,json,os,threading,time,weakref
from collections import Counter,OrderedDict
from dataclasses import dataclass
from pathlib import Path
from .workspace_io import PERMISSION_READ_DELAYS


class SourceVersionChanged(ValueError):
 code='source_version_changed';status=409


def stable_source_read(function):
 """A bounded fresh read after real file metadata churn, never a skipped guard.

 OneDrive may update file/change metadata while hydrating or syncing unchanged
 bytes. Retry the whole read-only operation so all hashes, versions and RGB
 checks run again. Genuine annotation/draft revision conflicts are not retried.
 """
 @functools.wraps(function)
 def wrapped(*args,**kwargs):
  for attempt in range(3):
   try:return function(*args,**kwargs)
   except SourceVersionChanged:
    if attempt==2:raise
    time.sleep(.01)
 return wrapped


@dataclass(frozen=True)
class FileVersion:
 path:str
 device:int
 inode:int
 size:int
 mtime_ns:int
 ctime_ns:int
 change_time:int|None


def _open(path):
 for attempt in range(len(PERMISSION_READ_DELAYS)+1):
  try:return Path(path).open('rb')
  except PermissionError:
   if attempt==len(PERMISSION_READ_DELAYS):raise
   time.sleep(PERMISSION_READ_DELAYS[attempt])


def _version(path,stream):
 resolved=Path(path).resolve(strict=True);st=os.fstat(stream.fileno());change=None
 if os.name=='nt':
  import msvcrt
  class Basic(ctypes.Structure):
   _fields_=[('creation',ctypes.c_longlong),('access',ctypes.c_longlong),('write',ctypes.c_longlong),('change',ctypes.c_longlong),('attributes',ctypes.c_uint32)]
  kernel=ctypes.WinDLL('kernel32',use_last_error=True);call=kernel.GetFileInformationByHandleEx
  call.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_void_p,ctypes.c_uint32];call.restype=ctypes.c_int
  basic=Basic()
  if not call(msvcrt.get_osfhandle(stream.fileno()),0,ctypes.byref(basic),ctypes.sizeof(basic)):raise ctypes.WinError(ctypes.get_last_error())
  change=int(basic.change)
 current=resolved.stat()
 if(st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns)!=(current.st_dev,current.st_ino,current.st_size,current.st_mtime_ns):raise SourceVersionChanged('Source file was replaced while opening; reload')
 return FileVersion(str(resolved),int(st.st_dev),int(st.st_ino),int(st.st_size),int(st.st_mtime_ns),int(st.st_ctime_ns),change)


def file_version(path):
 with _open(path)as stream:return _version(path,stream)


class _Snapshot:
 __slots__=('version','sha256','__weakref__')
 def __new__(cls):raise TypeError('File snapshots require the version-checking cache')
 def __setattr__(self,name,value):raise TypeError('File snapshot metadata is immutable')


class ReadonlySourceCache:
 def __init__(self,max_json_bytes=256*1024*1024,max_json_entries=8,max_metadata_entries=128):
  self.max_json_bytes=max_json_bytes;self.max_json_entries=max_json_entries;self.max_metadata_entries=max_metadata_entries
  self._lock=threading.RLock();self._json=OrderedDict();self._metadata=OrderedDict();self._snapshots=weakref.WeakKeyDictionary();self._json_bytes=0;self._counts=Counter()
 def counters(self):
  with self._lock:return dict(self._counts,json_entries=len(self._json),json_source_bytes=self._json_bytes,metadata_entries=len(self._metadata))
 def invalidate(self,path):
  target=str(Path(path).resolve())
  with self._lock:
   for version in list(self._json):
    if version.path==target:self._json.pop(version);self._json_bytes-=version.size
   for key in list(self._metadata):
    if key[0].path==target:self._metadata.pop(key)
 def _metadata_put(self,key,value):
  self._metadata[key]=value;self._metadata.move_to_end(key)
  while len(self._metadata)>self.max_metadata_entries:self._metadata.popitem(last=False)
 def assert_current(self,path,version):
  if file_version(path)!=version:raise SourceVersionChanged('Source file version changed during reading/computation; reload')
 def snapshot(self,path):
  # Serialize misses so concurrent requests cannot retain duplicate large trees.
  with self._lock:
   with _open(path)as stream:
    version=_version(path,stream)
    if version in self._json:
     self._counts['json_hits']+=1;self._json.move_to_end(version);return self._json[version]
    self._counts['json_misses']+=1;raw=stream.read();self._counts['json_bytes_read']+=len(raw)
    self.assert_current(path,version);value=json.loads(raw.decode('utf-8'));self._counts['json_parses']+=1
    sha=hashlib.sha256(raw).hexdigest();self._counts['bytes_hashed']+=len(raw)
    self.assert_current(path,version)
   token=object.__new__(_Snapshot);object.__setattr__(token,'version',version);object.__setattr__(token,'sha256',sha);self._snapshots[token]=value
   self._metadata_put((version,'sha256'),sha)
   # Keep only the current version of this path, and cap retained source bytes.
   for old in list(self._json):
    if old.path==version.path:self._json.pop(old);self._json_bytes-=old.size
   if version.size<=self.max_json_bytes:
    self._json[version]=token;self._json_bytes+=version.size
    while len(self._json)>self.max_json_entries or self._json_bytes>self.max_json_bytes:
     removed,_=self._json.popitem(last=False);self._json_bytes-=removed.size
   return token
 def _borrow(self,token):
  """Trusted read-only workspace code only. Never return this tree in an API."""
  with self._lock:
   if type(token)is not _Snapshot or token not in self._snapshots:raise TypeError('Unregistered private file snapshot')
   return self._snapshots[token]
 def read_copy(self,path):return copy.deepcopy(self._borrow(self.snapshot(path)))
 def sha256(self,path):
  with self._lock:
   with _open(path)as stream:
    version=_version(path,stream);key=(version,'sha256')
    if key in self._metadata:self._counts['sha_hits']+=1;self._metadata.move_to_end(key);return self._metadata[key]
    self._counts['sha_misses']+=1;value=hashlib.sha256()
    for block in iter(lambda:stream.read(1024*1024),b''):value.update(block);self._counts['bytes_hashed']+=len(block)
    self.assert_current(path,version);result=value.hexdigest();self._metadata_put(key,result);return result
 def verify_rgb(self,path,expected_sha,dimensions):
  with self._lock:
   version=file_version(path);key=(version,'upright_rgb')
   if key in self._metadata:self._counts['rgb_hits']+=1;self._metadata.move_to_end(key);actual_sha,actual_size=self._metadata[key]
   else:
    from PIL import Image,ImageOps
    with Image.open(path)as raw:
     image=ImageOps.exif_transpose(raw).convert('RGB');actual_size=image.size;actual_sha=hashlib.sha256(image.tobytes()).hexdigest()
    self._counts['rgb_verifications']+=1;self.assert_current(path,version);self._metadata_put(key,(actual_sha,actual_size))
   if actual_sha!=expected_sha or tuple(dimensions)!=actual_size:raise ValueError('Actual upright original RGB differs from the saved source binding')
   return True
