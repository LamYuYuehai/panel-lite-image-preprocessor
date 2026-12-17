'use strict';
// Shared browser/Worker codec. No credentials, paths or filenames enter the envelope.
(function(root){
 const FORMAT='panel-lite-browser-review-v1',SEALED='panel-lite-encrypted-review-v1',MAX=64*1024*1024,MAX_SOURCE=24*1024*1024,MAX_ENVELOPE=36*1024*1024;
 const utf8=new TextEncoder(),text=new TextDecoder('utf-8',{fatal:true}),aad=utf8.encode(SEALED);
 const fail=m=>{throw Error(m)};
 function base64(bytes){let s='';for(let i=0;i<bytes.length;i+=0x6000)s+=String.fromCharCode(...bytes.subarray(i,i+0x6000));return btoa(s)}
 function unbase64(s,limit=MAX){if(typeof s!=='string'||s.length%4!==0||s.length>Math.ceil(limit/3)*4+4||/[^A-Za-z0-9+/=]/.test(s))fail('Invalid or oversized Base64');let a;try{a=atob(s)}catch(_){fail('Invalid Base64 padding')}if(a.length>limit)fail('Backup exceeds its size limit');return Uint8Array.from(a,c=>c.charCodeAt(0))}
 async function hash(bytes,algorithm='SHA-256'){return Array.from(new Uint8Array(await crypto.subtle.digest(algorithm,bytes)),b=>b.toString(16).padStart(2,'0')).join('')}
 async function streamBytes(stream,limit){const reader=stream.getReader(),parts=[];let size=0;try{while(true){const r=await reader.read();if(r.done)break;size+=r.value.length;if(size>limit)fail('Decompressed backup is too large');parts.push(r.value)}}finally{await reader.cancel().catch(()=>{})}const out=new Uint8Array(size);let p=0;for(const b of parts){out.set(b,p);p+=b.length}return out}
 async function gzip(bytes){return streamBytes(new Blob([bytes]).stream().pipeThrough(new CompressionStream('gzip')),MAX)}
 async function gunzip(bytes){return streamBytes(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip')),MAX)}
 async function key(password,salt,iterations,usage){if(typeof password!=='string'||password.length<12||password.length>1024)fail('Use a backup password of at least 12 characters');const material=await crypto.subtle.importKey('raw',utf8.encode(password),'PBKDF2',false,['deriveKey']);return crypto.subtle.deriveKey({name:'PBKDF2',hash:'SHA-256',salt,iterations},material,{name:'AES-GCM',length:256},false,[usage])}
 function validate(bundle){
  if(!bundle||bundle.format!==FORMAT||typeof bundle.id!=='string'||!/^review-\d{8}T\d{6}Z-[a-f0-9]{16}$/.test(bundle.id))fail('Unsupported review package');
  const s=bundle.source,c=bundle.classic,d=bundle.draft,b=d?.binding;
  if(!s||!c||d?.schema_version!=='imprint-browser-review-v1'||!b||!d.draft_only||d.supervision_enabled!==false)fail('Missing original, Classic result or unconfirmed draft');
  for(const name of ['file_sha256','pixel_sha256'])if(!/^[a-f0-9]{64}$/.test(s[name]||''))fail('Invalid original hash');
  if(!Number.isInteger(s.width)||!Number.isInteger(s.height)||s.width<2||s.height<2||s.width*s.height>36000000)fail('Invalid source dimensions');
  if(s.file_sha256!==c.sourceFileSHA256||s.file_sha256!==b.source_file_sha256||s.pixel_sha256!==c.sourcePixelSHA256||s.pixel_sha256!==b.source_pixel_sha256||s.width!==c.sourceWidth||s.height!==c.sourceHeight||JSON.stringify(b.source_dimensions)!==JSON.stringify([s.width,s.height]))fail('Original and draft source bindings differ');
  for(const [x,y]of [['roi','roiCorners'],['parameters','parameters'],['module_hashes','moduleHashes']])if(stable(b[x])!==stable(c[y]))fail('Draft ROI, parameters or Classic source differs');
  const rows=['contours','outerBoundaryReviews','sourcePositionReviews'].flatMap(k=>c[k]||[]),ids=new Set();
  if(rows.length>20000||!d.edits||Array.isArray(d.edits)||Object.keys(d.edits).length>20000)fail('Too many review records');
  for(const r of rows){const id=String(r.instanceId??r.stableInstanceId??r.id);if(!id||ids.has(id))fail('Duplicate original instance identity');ids.add(id)}
  for(const [id,e]of Object.entries(d.edits)){if(!ids.has(id)||!e||Object.keys(e).some(k=>!['role','center','polygon','base_center'].includes(k))||e.role!==undefined&&!['Jet','Drain','unknown'].includes(e.role))fail('Draft does not match its original instances')}
  return bundle;
 }
 function stable(v){return JSON.stringify(v,(_,x)=>x&&typeof x==='object'&&!Array.isArray(x)?Object.fromEntries(Object.keys(x).sort().map(k=>[k,x[k]])):x)}
 async function create(snapshot){
  const original=new Uint8Array(snapshot.original);if(!original.length||original.length>MAX_SOURCE)fail('The original must be smaller than 24 MiB');
  const result=snapshot.result,binding=snapshot.draft.binding,fileSha=await hash(original);
  const stamp=new Date().toISOString(),id='review-'+stamp.replace(/[-:]/g,'').replace(/\.\d+Z$/,'Z')+'-'+Array.from(crypto.getRandomValues(new Uint8Array(8)),v=>v.toString(16).padStart(2,'0')).join('');
  const bundle={format:FORMAT,id,created_at:stamp,application:'Panel Lite V2.5',source:{filename:snapshot.filename,mime_type:snapshot.mime||'application/octet-stream',file_sha256:fileSha,pixel_sha256:binding.source_pixel_sha256,width:result.sourceWidth,height:result.sourceHeight,bytes_base64:base64(original)},classic:result,draft:snapshot.draft,training:{confirmation_required:true,starts_training:false}};
  validate(bundle);return bundle;
 }
 async function seal(bundle,password){
  validate(bundle);const bytes=utf8.encode(JSON.stringify(bundle));if(bytes.length>MAX)fail('Review package is too large');
  const salt=crypto.getRandomValues(new Uint8Array(16)),iv=crypto.getRandomValues(new Uint8Array(12)),iterations=600000;
  const compressed=await gzip(bytes),cipher=new Uint8Array(await crypto.subtle.encrypt({name:'AES-GCM',iv,additionalData:aad,tagLength:128},await key(password,salt,iterations,'encrypt'),compressed));
  const envelope={format:SEALED,id:bundle.id,created_at:bundle.created_at,kdf:'PBKDF2-SHA256',iterations,salt:base64(salt),cipher:'AES-256-GCM',iv:base64(iv),compression:'gzip',plaintext_sha256:await hash(bytes),ciphertext:base64(cipher)};
  const encoded=utf8.encode(JSON.stringify(envelope));if(encoded.length>MAX_ENVELOPE)fail('Encrypted backup is too large');return {bytes:encoded,id:bundle.id,created_at:bundle.created_at,sha256:await hash(encoded)};
 }
 async function open(bytes,password){
  if(bytes.length>MAX_ENVELOPE)fail('Encrypted backup is too large');const e=JSON.parse(text.decode(bytes));
  if(e?.format!==SEALED||e.kdf!=='PBKDF2-SHA256'||e.cipher!=='AES-256-GCM'||e.compression!=='gzip'||!Number.isInteger(e.iterations)||e.iterations<100000||e.iterations>1000000)fail('Unsupported encrypted backup');
  const salt=unbase64(e.salt,16),iv=unbase64(e.iv,12);if(salt.length!==16||iv.length!==12)fail('Invalid salt or IV');
  let clear;try{clear=new Uint8Array(await crypto.subtle.decrypt({name:'AES-GCM',iv,additionalData:aad,tagLength:128},await key(password,salt,e.iterations,'decrypt'),unbase64(e.ciphertext,MAX)))}catch(_){fail('Backup password is incorrect or encrypted data was changed')}
  const plain=await gunzip(clear);if(await hash(plain)!==e.plaintext_sha256)fail('Decrypted package checksum differs');
  const bundle=validate(JSON.parse(text.decode(plain)));if(bundle.id!==e.id||bundle.created_at!==e.created_at)fail('Encrypted package identity differs');
  if(await hash(unbase64(bundle.source.bytes_base64,MAX_SOURCE))!==bundle.source.file_sha256)fail('Original file checksum differs');
  return {bundle,bytes:plain};
 }
 const api={FORMAT,SEALED,MAX,MAX_SOURCE,MAX_ENVELOPE,base64,unbase64,hash,stable,validate,create,seal,open,readBounded:streamBytes};root.ImprintBackupCodec=Object.freeze(api);if(typeof module!=='undefined')module.exports=api;
})(globalThis);
