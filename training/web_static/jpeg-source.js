// JPEG decoding only: MozJPEG uses the same libjpeg-turbo pixel convention as
// the native Python reference. No thresholding or image analysis runs in JS.
import decode from './vendor/jpeg/decode.js';
export async function decodeJpeg(bytes){
  // This pinned codec's true option applies EXIF orientation. Match browser
  // <img> preview and native OpenCV, including 180-degree tags with unchanged
  // dimensions; otherwise ROI coordinates refer to a different image.
  const image=await decode(bytes,{preserveOrientation:true});
  const rgb=new Uint8Array(image.width*image.height*3);
  for(let i=0,j=0;i<image.data.length;i+=4){rgb[j++]=image.data[i];rgb[j++]=image.data[i+1];rgb[j++]=image.data[i+2]}
  return {rgb,width:image.width,height:image.height};
}
