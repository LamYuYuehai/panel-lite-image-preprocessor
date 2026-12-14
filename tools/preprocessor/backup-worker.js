'use strict';
importScripts('./backup-codec.js','./github-backup-client.js');
self.onmessage=async({data:r})=>{
 const C=ImprintBackupCodec,G=ImprintGitHubBackup,progress=phase=>self.postMessage({id:r.id,phase});
 try{
  let result;
  if(r.type==='seal'||r.type==='upload'){
   progress('packing');const bundle=await C.create(r.snapshot);progress('encrypting');const packet=await C.seal(bundle,r.password);
   if(r.type==='upload'){const client=new G.Client({token:r.token});const receipt=await client.upload(packet,progress);result={receipt,bytes:packet.bytes,id:packet.id};}
   else result={bytes:packet.bytes,id:packet.id,sha256:packet.sha256};
  }else if(r.type==='list')result={items:await new G.Client({token:r.token}).list()};
  else if(r.type==='download'||r.type==='restore'){
   progress('downloading');const bytes=r.bytes?new Uint8Array(r.bytes):await new G.Client({token:r.token}).read(r.name);
   if(r.type==='download')result={bytes,name:r.name};else{progress('decrypting');const opened=await C.open(bytes,r.password);result={bytes:opened.bytes,name:opened.bundle.id+'.plreview.json',filename:opened.bundle.source.filename,edits:Object.keys(opened.bundle.draft.edits).length};}
  }else throw Error('Unsupported backup operation');
  self.postMessage({id:r.id,result},result.bytes?[result.bytes.buffer]:[]);
 }catch(error){self.postMessage({id:r.id,error:String(error?.message||'Backup failed')})}
};
