'use strict';
(function(root){
 const BRANCH='codex/imprint-data',FOLDER='review-backups',DEFAULT_REPO='LamYuYuehai/panel-lite-image-preprocessor',API='https://api.github.com';
 class GitHubError extends Error{constructor(status){super(status===401?'GitHub token is invalid or expired':status===403?'GitHub refused access; check Contents permission and rate limits':status===404?'Repository or backup branch was not found':status===409||status===422?'GitHub changed during upload; retry safely':'GitHub request failed ('+status+')');this.status=status}}
 class Client{
  constructor({repository=DEFAULT_REPO,token='',fetchImpl=fetch}){if(!/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(repository))throw Error('Invalid GitHub repository');this.repo=repository;this.token=token.trim();this.fetch=(...args)=>fetchImpl(...args);this.root='/repos/'+repository;}
  async request(path,{method='GET',body,raw=false,missing=false}={}){
   if(!path.startsWith(this.root+'/')&&path!==this.root)throw Error('GitHub URL escaped the selected repository');
   const headers={Accept:raw?'application/vnd.github.raw+json':'application/vnd.github+json','X-GitHub-Api-Version':'2026-03-10'};
   if(this.token)headers.Authorization='Bearer '+this.token;if(body!==undefined)headers['Content-Type']='application/json';
   let response;try{response=await this.fetch(API+path,{method,headers,body:body===undefined?undefined:JSON.stringify(body),credentials:'omit',redirect:'error',cache:'no-store',signal:AbortSignal.timeout(90000)})}catch(_){throw Error('Could not reach GitHub; check the network and retry')}
   if(missing&&response.status===404)return null;if(!response.ok)throw new GitHubError(response.status);
   if(raw){if(Number(response.headers.get('Content-Length'))>ImprintBackupCodec.MAX_ENVELOPE)throw Error('GitHub backup is too large');return ImprintBackupCodec.readBounded(response.body,ImprintBackupCodec.MAX_ENVELOPE)}
   return response.json();
  }
  async ensureBranch(){
   if(!this.token)throw Error('Enter a GitHub fine-grained token with Contents read/write permission');
   const repository=await this.request(this.root);if(repository.archived)throw Error('This repository is archived');
   const refPath=this.root+'/git/ref/heads/'+BRANCH;
   if(await this.request(refPath,{missing:true}))return;
   const head=await this.request(this.root+'/git/ref/heads/'+encodeURIComponent(repository.default_branch));
   try{await this.request(this.root+'/git/refs',{method:'POST',body:{ref:'refs/heads/'+BRANCH,sha:head.object.sha}})}catch(error){if(error.status!==422||!await this.request(refPath,{missing:true}))throw error}
  }
  validName(name){if(!/^review-\d{8}T\d{6}Z-[a-f0-9]{16}\.plbackup$/.test(name))throw Error('Invalid backup filename');return name}
  async read(name){this.validName(name);return this.request(this.root+'/contents/'+FOLDER+'/'+name+'?ref='+encodeURIComponent(BRANCH),{raw:true})}
  async list(){
   const values=await this.request(this.root+'/contents/'+FOLDER+'?ref='+encodeURIComponent(BRANCH),{missing:true});if(values===null)return [];
   if(!Array.isArray(values))throw Error('GitHub backup folder has an unexpected format');
   return values.filter(x=>x.type==='file'&&/^review-\d{8}T\d{6}Z-[a-f0-9]{16}\.plbackup$/.test(x.name)).map(x=>({name:x.name,size:x.size,sha:x.sha})).sort((a,b)=>b.name.localeCompare(a.name));
  }
  async upload(packet,progress=()=>{}){
   const bytes=packet.bytes;if(!(bytes instanceof Uint8Array)||bytes.length>ImprintBackupCodec.MAX_ENVELOPE)throw Error('Backup bytes are invalid');
   const envelope=JSON.parse(new TextDecoder().decode(bytes));if(envelope.format!==ImprintBackupCodec.SEALED||envelope.id!==packet.id)throw Error('Only encrypted review backups may be uploaded');
   const name=this.validName(packet.id+'.plbackup'),file=this.root+'/contents/'+FOLDER+'/'+name,content=ImprintBackupCodec.base64(bytes),digest=await ImprintBackupCodec.hash(bytes);
   progress('connecting');await this.ensureBranch();let result;
   for(let attempt=0;attempt<3;attempt++){
    const present=await this.request(file+'?ref='+encodeURIComponent(BRANCH),{missing:true});
    if(present){const actual=await this.read(name);if(await ImprintBackupCodec.hash(actual)!==digest)throw Error('Backup identity already exists with different bytes; nothing was overwritten');return {name,sha256:digest,commit:null,already_present:true,branch:BRANCH,repository:this.repo};}
    try{progress('uploading');result=await this.request(file,{method:'PUT',body:{message:'Add encrypted Panel Lite review backup',content,branch:BRANCH}});break}
    catch(error){if(![409,422].includes(error.status)||attempt===2)throw error}
   }
   progress('verifying');const actual=await this.read(name);if(await ImprintBackupCodec.hash(actual)!==digest)throw Error('GitHub readback checksum differs; keep your local encrypted copy');
   return {name,sha256:digest,commit:result?.commit?.sha||null,already_present:false,branch:BRANCH,repository:this.repo};
  }
 }
 const api={Client,BRANCH,FOLDER,DEFAULT_REPO,GitHubError};root.ImprintGitHubBackup=Object.freeze(api);if(typeof module!=='undefined')module.exports=api;
})(globalThis);
