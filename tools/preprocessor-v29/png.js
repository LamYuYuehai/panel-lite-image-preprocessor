/* Lossless grayscale PNG, using browser built-ins only. No network or libraries. */
'use strict';
const GrayPNG=(()=>{
  const table=new Uint32Array(256);
  for(let i=0;i<256;i++){
    let c=i;
    for(let bit=0;bit<8;bit++)c=(c&1)?0xedb88320^(c>>>1):c>>>1;
    table[i]=c>>>0;
  }
  function crc32(bytes){
    let c=0xffffffff;
    for(let i=0;i<bytes.length;i++)c=table[(c^bytes[i])&255]^(c>>>8);
    return (c^0xffffffff)>>>0;
  }
  function chunk(name,data){
    const bytes=new Uint8Array(12+data.length),view=new DataView(bytes.buffer);
    view.setUint32(0,data.length);
    for(let i=0;i<4;i++)bytes[4+i]=name.charCodeAt(i);
    bytes.set(data,8);
    view.setUint32(8+data.length,crc32(bytes.subarray(4,8+data.length)));
    return bytes;
  }
  function storedDeflate(raw){
    // Standards-compliant zlib with uncompressed DEFLATE blocks as a fallback.
    // It changes file size only, never pixels, dimensions, bit depth or geometry.
    const blocks=Math.ceil(raw.length/65535),out=new Uint8Array(2+raw.length+5*blocks+4);
    out[0]=0x78;out[1]=0x01;
    let at=2,a=1,b=0;
    for(let start=0;start<raw.length;start+=65535){
      const length=Math.min(65535,raw.length-start),last=start+length===raw.length;
      out[at++]=last?1:0;
      out[at++]=length&255;out[at++]=length>>>8;
      const inverse=(~length)&65535;
      out[at++]=inverse&255;out[at++]=inverse>>>8;
      out.set(raw.subarray(start,start+length),at);at+=length;
    }
    for(let start=0;start<raw.length;start+=5552){
      const end=Math.min(raw.length,start+5552);
      for(let i=start;i<end;i++){a+=raw[i];b+=a}
      a%=65521;b%=65521;
    }
    new DataView(out.buffer).setUint32(at,((b<<16)|a)>>>0);
    return out;
  }
  async function encode(pixels,width,height,options={}){
    if(!Number.isInteger(width)||!Number.isInteger(height)||width<8||height<8||width>12000||height>12000||width*height>36000000||pixels.length!==width*height){
      throw Error('无效的灰度PNG尺寸或像素长度。');
    }
    const scanlines=new Uint8Array((width+1)*height);
    for(let y=0;y<height;y++)scanlines.set(pixels.subarray(y*width,(y+1)*width),y*(width+1)+1);
    let compressed;
    if(!options.forceStored&&typeof CompressionStream==='function'){
      try{
        const stream=new Blob([scanlines]).stream().pipeThrough(new CompressionStream('deflate'));
        compressed=new Uint8Array(await new Response(stream).arrayBuffer());
      }catch(_){compressed=storedDeflate(scanlines)}
    }else compressed=storedDeflate(scanlines);
    const header=new Uint8Array(13),view=new DataView(header.buffer);
    view.setUint32(0,width);view.setUint32(4,height);
    header[8]=8;header[9]=0; // PNG color type 0: exactly ONE 8-bit gray channel.
    return new Blob([new Uint8Array([137,80,78,71,13,10,26,10]),chunk('IHDR',header),chunk('IDAT',compressed),chunk('IEND',new Uint8Array())],{type:'image/png'});
  }
  return {encode,crc32,storedDeflate};
})();
