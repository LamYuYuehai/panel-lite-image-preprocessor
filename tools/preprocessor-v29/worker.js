'use strict';
importScripts('engine.js');
let job=null;
self.onmessage=event=>{
  const data=event.data;
  try{
    if(data.type==='process'){
      job=null;
      job=PanelEngine.preprocess(data,text=>self.postMessage({id:data.id,progress:text}));
      const pixels=PanelEngine.bytes(job.gray);
      self.postMessage({id:data.id,ok:true,width:job.w,height:job.h,pixels:pixels.buffer,warnings:job.warnings},[pixels.buffer]);
    }else if(data.type==='binary'){
      if(!job)throw Error('请先从原始图片运行Process。');
      const pixels=PanelEngine.binary(job);
      self.postMessage({id:data.id,ok:true,width:job.w,height:job.h,pixels:pixels.buffer},[pixels.buffer]);
    }else throw Error('未知图片处理请求。');
  }catch(error){self.postMessage({id:data.id,ok:false,error:error.message||'图片处理失败。'})}
};
