from __future__ import annotations
import hashlib, json, os, platform, time
from pathlib import Path

HEADS = ("center", "foreground", "boundary")
ARCHITECTURE = "imprint-unet-b24-d3-v1"
LABEL_CONTRACT = "imprint-annotation-v1"
PIXEL_CENTERS = "zero_based_integer_pixel_centers"

def sha256(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

def write_json(path, value):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
    os.replace(tmp,path)

def source_hashes():
    root=Path(__file__).parent
    return {str(p.relative_to(root)):sha256(p) for p in sorted(root.rglob('*.py'))}

def hardware():
    import torch
    import ctypes
    class Memory(ctypes.Structure):
        _fields_=[('length',ctypes.c_ulong),('load',ctypes.c_ulong),
          *[(x,ctypes.c_ulonglong) for x in ('totalPhysical','availablePhysical','totalPageFile','availablePageFile','totalVirtual','availableVirtual','availableExtended')]]
    memory={}
    if os.name=='nt':
        m=Memory();m.length=ctypes.sizeof(m)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            memory={k:getattr(m,k) for k in ('totalPhysical','availablePhysical','totalPageFile','availablePageFile')}
    return dict(python=platform.python_version(),platform=platform.platform(),cpu_count=os.cpu_count(),
      torch=torch.__version__,cuda_available=torch.cuda.is_available(),cuda_version=torch.version.cuda,
      gpu=[dict(name=torch.cuda.get_device_name(i),total_memory=torch.cuda.get_device_properties(i).total_memory) for i in range(torch.cuda.device_count())],memory=memory)

def peak_memory():
    if os.name!='nt': return None
    import ctypes
    class Counters(ctypes.Structure):
        _fields_=[('cb',ctypes.c_ulong),('PageFaultCount',ctypes.c_ulong)]+[(x,ctypes.c_size_t) for x in ('PeakWorkingSetSize','WorkingSetSize','QuotaPeakPagedPoolUsage','QuotaPagedPoolUsage','QuotaPeakNonPagedPoolUsage','QuotaNonPagedPoolUsage','PagefileUsage','PeakPagefileUsage')]
    c=Counters();c.cb=ctypes.sizeof(c)
    handle=ctypes.windll.kernel32.GetCurrentProcess()
    ctypes.windll.psapi.GetProcessMemoryInfo.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.c_ulong]
    return int(c.PeakWorkingSetSize) if ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(handle),ctypes.byref(c),c.cb) else None
