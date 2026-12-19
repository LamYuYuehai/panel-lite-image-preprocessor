import * as THREE from './vendor/three.module.js';
import {OrbitControls} from './vendor/OrbitControls.js';
const background=0x07172a;
function colorAt(value,stops){
 const t=Math.max(0,Math.min(1,value));
 for(let i=1;i<stops.length;i++)if(t<=stops[i][0])return new THREE.Color(stops[i-1][1]).lerp(new THREE.Color(stops[i][1]),(t-stops[i-1][0])/(stops[i][0]-stops[i-1][0]));
 return new THREE.Color(stops.at(-1)[1]);
}
function textSprite(text){
 const canvas=document.createElement('canvas');canvas.width=256;canvas.height=64;const c=canvas.getContext('2d');c.font='26px system-ui';c.fillStyle='#c3d9e6';c.textAlign='center';c.textBaseline='middle';c.fillText(text,128,32);
 const texture=new THREE.CanvasTexture(canvas),sprite=new THREE.Sprite(new THREE.SpriteMaterial({map:texture,transparent:true,depthTest:false}));sprite.scale.set(22,5.5,1);return sprite;
}
export class SurfaceDashboard{
 constructor(host){this.host=host;this.rigs=[];this.syncing=false;this.data=null;this.labels=null}
 dispose(){
  for(const rig of this.rigs){
   rig.observer.disconnect();rig.controls.dispose();rig.scene.traverse(object=>{object.geometry?.dispose();const materials=Array.isArray(object.material)?object.material:[object.material];for(const m of materials){m?.map?.dispose();m?.dispose()}});
   rig.renderer.dispose();rig.renderer.forceContextLoss();
  }
  this.rigs=[];this.host.replaceChildren();this.data=null;
 }
 render(data,labels){
  if(this.data===data){this.labels=labels;this.rigs.forEach((r,i)=>r.title.textContent=labels.titles[i]);return}
  this.dispose();this.data=data;this.labels=labels;
  let maxWave=.01;for(const p of data.points)for(const value of p.wave)maxWave=Math.max(maxWave,Math.abs(value));
  const waveRange=Math.ceil(maxWave*100)/100;
  for(let i=0;i<4;i++){
   const point=data.points[Math.floor(i/2)],field=i%2?'response':'wave',low=field==='wave'?-waveRange:0,high=field==='wave'?waveRange:1;
   const panel=document.createElement('div');panel.className='surface-panel';const title=document.createElement('h4');title.textContent=labels.titles[i];panel.append(title);
   const viewport=document.createElement('div');viewport.className='surface-viewport';panel.append(viewport);this.host.append(panel);
   const renderer=new THREE.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});renderer.setPixelRatio(Math.min(devicePixelRatio||1,1.5));renderer.setClearColor(background,1);viewport.append(renderer.domElement);
   const scene=new THREE.Scene(),camera=new THREE.PerspectiveCamera(38,1,.1,2000);camera.position.set(128,116,143);
   const controls=new OrbitControls(camera,renderer.domElement);controls.target.set(0,22,0);controls.minDistance=85;controls.maxDistance=550;controls.enableDamping=false;controls.update();
   const positions=[],colors=[],indices=[],stops=field==='wave'?[[0,'#276ba8'],[.5,'#f5f4ed'],[1,'#ed7257']]:[[0,'#082b50'],[.3,'#0bbac0'],[.65,'#b8df85'],[.82,'#ffe07c'],[1,'#f58239']];
   for(let y=0;y<point.height;y++)for(let x=0;x<point.width;x++){
    const value=point[field][y*point.width+x],z=(value-low)/(high-low),color=colorAt(z,stops);
    positions.push(x/(point.width-1)*100-50,z*60,y/(point.height-1)*100-50);colors.push(color.r,color.g,color.b);
    if(x<point.width-1&&y<point.height-1){const a=y*point.width+x,b=a+1,c=a+point.width,d=c+1;indices.push(a,c,b,b,c,d)}
   }
   const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.Float32BufferAttribute(positions,3));geometry.setAttribute('color',new THREE.Float32BufferAttribute(colors,3));geometry.setIndex(indices);geometry.computeVertexNormals();
   scene.add(new THREE.Mesh(geometry,new THREE.MeshLambertMaterial({vertexColors:true,side:THREE.DoubleSide,flatShading:true})));
   scene.add(new THREE.AmbientLight(0xffffff,1.8));const light=new THREE.DirectionalLight(0xffffff,2.2);light.position.set(-35,100,-40);scene.add(light);
   const lines=[];
   function line(a,b){lines.push(...a,...b)}
   for(let tick=0;tick<=4;tick++){const t=tick/4,s=-50+t*100,h=t*60;
    line([s,0,-50],[s,0,50]);line([-50,0,s],[50,0,s]);line([-50,h,-50],[-50,h,50]);line([-50,h,50],[50,h,50]);
    const xt=textSprite(String(Math.round(point.x0+t*(point.width-1))));xt.position.set(s,-7,57);scene.add(xt);
    const yt=textSprite(String(Math.round(point.y0+t*(point.height-1))));yt.position.set(58,-7,s);scene.add(yt);
    const zt=textSprite((low+t*(high-low)).toFixed(field==='wave'?2:1));zt.position.set(-60,h,55);scene.add(zt);
   }
   const grid=new THREE.BufferGeometry();grid.setAttribute('position',new THREE.Float32BufferAttribute(lines,3));scene.add(new THREE.LineSegments(grid,new THREE.LineBasicMaterial({color:0x2c536d,transparent:true,opacity:.8})));
   const rig={panel,viewport,title,renderer,scene,camera,controls,observer:null};this.rigs.push(rig);
   controls.addEventListener('change',()=>{if(this.syncing)return;this.syncing=true;for(const other of this.rigs)if(other!==rig){other.camera.position.copy(camera.position);other.camera.quaternion.copy(camera.quaternion);other.controls.target.copy(controls.target);other.controls.update()}this.draw();this.syncing=false});
   rig.observer=new ResizeObserver(()=>{const w=viewport.clientWidth,h=viewport.clientHeight;if(!w||!h)return;renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix();renderer.render(scene,camera)});rig.observer.observe(viewport);
  }
  this.draw();
 }
 draw(){for(const r of this.rigs)r.renderer.render(r.scene,r.camera)}
 exportCanvas(){
  const canvas=document.createElement('canvas');canvas.width=2048;canvas.height=1440;const c=canvas.getContext('2d');c.fillStyle='#07172a';c.fillRect(0,0,canvas.width,canvas.height);
  this.rigs.forEach((r,i)=>{const x=i%2*1024,y=Math.floor(i/2)*720,oldW=r.viewport.clientWidth,oldH=r.viewport.clientHeight;r.renderer.setSize(1024,640,false);r.camera.aspect=1024/640;r.camera.updateProjectionMatrix();r.renderer.render(r.scene,r.camera);c.drawImage(r.renderer.domElement,x,y+58,1024,640);c.fillStyle='#e3eef4';c.font='24px system-ui';c.fillText(this.labels.titles[i],x+28,y+34,970);r.renderer.setSize(oldW,oldH,false);r.camera.aspect=oldW/oldH;r.camera.updateProjectionMatrix()});
  this.draw();return canvas;
 }
}
