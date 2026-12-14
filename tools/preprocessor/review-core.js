'use strict';
// Sparse source-coordinate drafts. Classic geometry and model scores stay separate.
(function(root){
 const copy=v=>v==null?v:JSON.parse(JSON.stringify(v));
 const stable=v=>JSON.stringify(v,(_,x)=>x&&typeof x==='object'&&!Array.isArray(x)?Object.fromEntries(Object.keys(x).sort().map(k=>[k,x[k]])):x);
 const need=(v,s)=>{if(!v)throw Error(s)};
 const finitePoint=p=>Array.isArray(p)&&p.length===2&&p.every(Number.isFinite);
 function polygonValid(q,w,h){
  if(!Array.isArray(q)||q.length<3||q.length>20000||!q.every(p=>finitePoint(p)&&p[0]>=-.500001&&p[1]>=-.500001&&p[0]<=w-.499999&&p[1]<=h-.499999))return false;
  const pts=q.length>3&&stable(q[0])===stable(q.at(-1))?q.slice(0,-1):q;
  if(new Set(pts.map(stable)).size!==pts.length)return false;
  let area=0;for(let i=0;i<pts.length;i++){const a=pts[i],b=pts[(i+1)%pts.length];area+=a[0]*b[1]-b[0]*a[1]}
  if(Math.abs(area)<1e-8)return false;
  const cross=(a,b,c)=>(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);
  for(let i=0;i<pts.length;i++)for(let j=i+2;j<pts.length;j++){
   if(i===0&&j===pts.length-1)continue;const a=pts[i],b=pts[(i+1)%pts.length],c=pts[j],d=pts[(j+1)%pts.length];
   if(Math.max(a[0],b[0])<Math.min(c[0],d[0])-1e-9||Math.max(c[0],d[0])<Math.min(a[0],b[0])-1e-9||Math.max(a[1],b[1])<Math.min(c[1],d[1])-1e-9||Math.max(c[1],d[1])<Math.min(a[1],b[1])-1e-9)continue;
   if(cross(a,b,c)*cross(a,b,d)<=1e-16&&cross(c,d,a)*cross(c,d,b)<=1e-16)return false;
  }return true;
 }
 function create(rows,binding){
  const originals=new Map(rows.map(r=>[r.id,r]));need(originals.size===rows.length,'Duplicate source instance IDs');
  const dimensions=binding.source_dimensions;need(Array.isArray(dimensions)&&dimensions.length===2&&dimensions.every(x=>Number.isInteger(x)&&x>1),'Original dimensions required');
  let edits=new Map(),selected=new Set(),history=[],future=[],revision=0;
  const [w,h]=dimensions;
  function validate(id,value){
   const base=originals.get(id);need(base,'Unknown source instance: '+id);if(value==null)return;
   need(Object.keys(value).every(k=>['role','center','polygon','base_center'].includes(k)),'Unsupported draft field');
   need(stable(value.base_center)===stable(base.center),'Source geometry changed; reselect this draft');
   if(value.role!==undefined)need(['Jet','Drain','unknown'].includes(value.role),'Invalid class');
   if(value.center!==undefined)need(finitePoint(value.center)&&value.center[0]>=0&&value.center[1]>=0&&value.center[0]<=w-1&&value.center[1]<=h-1,'Draft center outside original');
   if(value.polygon!==undefined)need(value.center&&polygonValid(value.polygon,w,h),'Invalid draft polygon');
  }
  function effective(id){const row=originals.get(id);if(!row)return null;const e=edits.get(id);return {id,center:e?.center||row.center,role:e?.role??row.role??'unknown',polygon:e?.polygon||row.polygon?.()||null,draft:!!e};}
  function select(ids,toggle=false){
   const next=new Set(selected);for(const id of ids){need(originals.has(id),'Unknown source instance');if(toggle&&next.has(id))next.delete(id);else next.add(id)}
   need(next.size<=100,'selectionLimit');selected=next;return [...selected];
  }
  function replaceSelection(ids){need(ids.length<=100,'selectionLimit');for(const id of ids)need(originals.has(id),'Unknown source instance');selected=new Set(ids);}
  function apply(patch,side){for(const p of patch){if(p[side]==null)edits.delete(p.id);else edits.set(p.id,copy(p[side]))}revision++;}
  function commit(changes){
   const patch=changes.map(([id,v])=>{validate(id,v);return{id,before:copy(edits.get(id)||null),after:copy(v)}}).filter(p=>stable(p.before)!==stable(p.after));
   if(!patch.length)return false;apply(patch,'after');history.push(patch);history=history.slice(-60);future=[];return true;
  }
  function label(role){need(['Jet','Drain','unknown'].includes(role),'Invalid class');need(selected.size>0,'selectFirst');
   return commit([...selected].map(id=>[id,{...(edits.get(id)||{}),base_center:copy(originals.get(id).center),role}]));
  }
  function geometry(id,center,polygon){const base=originals.get(id);need(base,'Unknown source instance');return commit([[id,{...(edits.get(id)||{}),base_center:copy(base.center),center,polygon}]]);}
  function undo(){const p=history.pop();if(!p)return false;apply(p,'before');future.push(p);return true;}
  function redo(){const p=future.pop();if(!p)return false;apply(p,'after');history.push(p);return true;}
  function snapshot(){return {schema_version:'imprint-browser-review-v1',binding:copy(binding),revision,edits:Object.fromEntries([...edits].map(([k,v])=>[k,copy(v)])),selected:[...selected],history:copy(history),redo:copy(future),draft_only:true,supervision_enabled:false};}
  function restore(value){
   need(value?.schema_version==='imprint-browser-review-v1'&&stable(value.binding)===stable(binding),'Draft belongs to a different original, ROI, parameters or Classic version');
   need(value.edits&&typeof value.edits==='object'&&!Array.isArray(value.edits)&&Object.keys(value.edits).length<=rows.length,'Invalid draft edits');
   const next=new Map();for(const [id,e]of Object.entries(value.edits)){validate(id,e);next.set(id,copy(e))}
   const past=value.history||[],redo=value.redo||[];need(Array.isArray(past)&&Array.isArray(redo)&&past.length<=60&&redo.length<=60,'Invalid draft history');
   for(const patch of [...past,...redo]){need(Array.isArray(patch)&&patch.length<=100,'Invalid draft action');const seen=new Set();for(const p of patch){need(p&&typeof p.id==='string'&&!seen.has(p.id),'Invalid duplicate draft action');seen.add(p.id);validate(p.id,p.before);validate(p.id,p.after)}}
   const ids=value.selected||[];need(Array.isArray(ids)&&ids.length<=100&&ids.every(x=>originals.has(x)),'Invalid selection');
   edits=next;selected=new Set(ids);history=copy(past);future=copy(redo);revision++;
  }
  function selectBox(a,b){const lo=[Math.min(a[0],b[0]),Math.min(a[1],b[1])],hi=[Math.max(a[0],b[0]),Math.max(a[1],b[1])],ids=[];
   for(const row of rows){const p=edits.get(row.id)?.center||row.center;if(p[0]>=lo[0]&&p[0]<=hi[0]&&p[1]>=lo[1]&&p[1]<=hi[1])ids.push(row.id)}
   return select(ids,false);
  }
  return Object.freeze({rows,binding,effective,select,replaceSelection,selectBox,label,geometry,undo,redo,snapshot,restore,
   editedIds:()=>[...edits.keys()],getEdit:id=>copy(edits.get(id)||null),get revision(){return revision},get selected(){return [...selected]},get edits(){return copy(Object.fromEntries(edits))},get canUndo(){return history.length>0},get canRedo(){return future.length>0}});
 }
 const api=Object.freeze({create,stable,polygonValid});root.ImprintBrowserReview=api;if(typeof module!=='undefined'&&module.exports)module.exports=api;
})(globalThis);
