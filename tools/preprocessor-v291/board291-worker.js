'use strict';
importScripts('vendor/pyodide/pyodide.js');
let ready;
const clock=()=>performance.now();
async function initialize(){
 const py=await loadPyodide({indexURL:new URL('vendor/pyodide/',location.href).href});
 await py.loadPackage(['numpy','scipy','opencv-python']);
 for(const file of ['geometry.py','board28.py']){
  const res=await fetch('python/'+file,{cache:'no-store'});
  if(!res.ok)throw Error(file+' · '+res.status);
  py.FS.writeFile('/'+file,await res.text());
 }
 await py.runPythonAsync(`
import sys, gc, json, hashlib, numpy as np, cv2, time
sys.path.insert(0,'/')
import board28
def js(v):
    if isinstance(v,np.ndarray): return v.tolist()
    if isinstance(v,np.generic): return v.item()
    raise TypeError(type(v).__name__)
def analyze_frame(rgba,parameters):
    request=json.loads(parameters)
    shape=request['shape']
    frame=np.frombuffer(rgba.to_py() if hasattr(rgba,'to_py') else rgba,np.uint8).reshape((*shape,4))[:,:,:3].copy()
    if request['op']=='rectify':
        corners=np.asarray(request['corners'],np.float64 if 'registered_H' in request else np.float32)
        w,h=request['output']
        dst=np.float32([[0.,0.],[w-1.,0.],[w-1.,h-1.],[0.,h-1.]])
        if 'registered_H' in request:
            H=np.asarray(request['registered_H'],np.float64)
            if H.shape!=(3,3) or not np.isfinite(H).all() or abs(np.linalg.det(H))<1e-12 or abs(H[2,2])<1e-12: raise ValueError('CALIBRATION_H')
            H=H/H[2,2]
            projected=cv2.perspectiveTransform(corners.reshape(1,4,2),H)[0]
            if np.max(np.linalg.norm(projected-dst,axis=1))>.01: raise ValueError('CALIBRATION_ROI_H_MISMATCH')
        else:
            H=cv2.getPerspectiveTransform(corners,dst)
        I=np.linalg.inv(H)
        I/=I[2,2]
        rect=cv2.warpPerspective(frame,H,(w,h),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT_101)
        return json.dumps(dict(H=H.tolist(),inverse=I.tolist(),shape=[h,w],roi=corners.tolist())),cv2.cvtColor(rect,cv2.COLOR_RGB2RGBA)
    result=board28.analyze(frame,request['cfg'])
    result.setdefault('shape',shape)
    result['image_id']=hashlib.sha256(frame.tobytes()).hexdigest()
    report=json.dumps(result,default=js,allow_nan=False,separators=(',',':'))
    return np.frombuffer(report.encode('utf8'),np.uint8),None
`);
 return py;
}
self.onmessage=async({data:{id,pixels,req}})=>{
 let py;
 const begin=clock(),cold=!ready;
 const stage=k=>postMessage({id,stage:k});
 try{
  if(cold)stage('loading');
  py=await(ready??=initialize());
  stage(req.op==='rectify'?'correcting':'computing');
  const loaded=clock();
  py.globals.set('src_js',pixels);py.globals.set('config_js',JSON.stringify(req));
  await py.runPythonAsync("report_js,warped_js=analyze_frame(src_js,config_js)");
  const encoded=clock();stage('rendering');
  let json=py.globals.get('report_js');
  if(typeof json!=='string'){
   const bytes=json.getBuffer('u8'),data=new Uint8Array(bytes.data);
   bytes.release();json.destroy();json=data;
  }
  let rgba;
  if(req.op==='rectify'){
   const arr=py.globals.get('warped_js'),buf=arr.getBuffer('u8');
   rgba=new Uint8ClampedArray(buf.data);
   buf.release();arr.destroy();
  }
  postMessage({id,json,rgba,perf:{cold,init_s:(loaded-begin)/1e3,analyze_and_json_s:(encoded-loaded)/1e3,worker_s:(clock()-begin)/1e3}},rgba?[rgba.buffer]:[json.buffer]);
 }catch(e){postMessage({id,error:String(e)})}
 finally{if(py)py.runPython("src_js=config_js=warped_js=report_js=None;gc.collect()")}
}
