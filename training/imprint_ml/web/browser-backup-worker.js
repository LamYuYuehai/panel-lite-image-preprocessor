'use strict';
importScripts('./backup-codec.js');
self.onmessage=async({data})=>{
 try{
  const bytes=new Uint8Array(data.bytes);let plain;
  if(data.encrypted){const opened=await ImprintBackupCodec.open(bytes,data.password);plain=opened.bytes;}
  else{if(bytes.length>ImprintBackupCodec.MAX)throw Error('Review package is too large');const bundle=ImprintBackupCodec.validate(JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes)));if(await ImprintBackupCodec.hash(ImprintBackupCodec.unbase64(bundle.source.bytes_base64,ImprintBackupCodec.MAX_SOURCE))!==bundle.source.file_sha256)throw Error('Original file checksum differs');plain=bytes;}
  self.postMessage({bytes:plain},[plain.buffer]);
 }catch(error){self.postMessage({error:String(error.message||'Could not open review backup')})}
};
