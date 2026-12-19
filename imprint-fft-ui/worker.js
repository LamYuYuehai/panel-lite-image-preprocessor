'use strict';
const base=new URL('./runtime/',self.location.href).href;
const steps=['prepare','signal_fft','lattice','review','reverse','jet'];
let py,codes;
async function initialize(){
 importScripts(base+'pyodide.js');
 py=await loadPyodide({indexURL:base});
 await py.loadPackage(['numpy','scipy','pillow']);
 codes=await Promise.all(steps.map(async name=>{const response=await fetch(name+'.py?v=capacity-4');if(!response.ok)throw Error(name);return response.text()}));
 py.runPython('import numpy,scipy,scipy.signal,PIL,gc');
}
const ready=initialize();
ready.then(()=>postMessage({ready:true})).catch(e=>postMessage({error:String(e)}));
onmessage=async({data})=>{
 try{
  await ready;
  const fs=py.FS,read=name=>fs.readFile(name,{encoding:'utf8'}),img=name=>new Blob([fs.readFile(name+'.png')],{type:'image/png'});
  fs.writeFile('photo',new Uint8Array(await data.photo.arrayBuffer()));
  fs.writeFile('config',JSON.stringify(data.cfg));
  for(let i=0;i<steps.length;i++){
   postMessage({step:i});
   py.runPython('exec('+JSON.stringify(codes[i])+',{})\ngc.collect()');
   if(i===0){
    if(data.preview){postMessage({preview:img('plane')});return}
    postMessage({rectified:img('plane')});
   }
   if(i===1)postMessage({signal:{wave:img('wave'),peak:img('peak')}});
  }
  const tables={};
  for(const name of ['SecondPass','ThirdPass','FourthPass','JetAudit'])tables[name]=read(name+'.csv');
  postMessage({result:{...JSON.parse(read('marks')),tables},images:['plane','wave','peak'].map(img)});
 }catch(e){postMessage({error:String(e)})}
};
