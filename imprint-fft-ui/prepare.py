import json, numpy as np, scipy.ndimage as nd
from PIL import Image,ImageOps
im=ImageOps.exif_transpose(Image.open('photo')).convert('L')
cfg=json.load(open('config'))
if list(im.size)!=cfg['size']:raise ValueError('Image size mismatch')
w,h=cfg['out']
if not(96<=w<=8192 and 96<=h<=8192 and w*h<=32000000 and w%2==h%2==0):raise ValueError('ROI size')
L=np.asarray(cfg['matrix'],float)
if L.shape!=(3,3) or not np.isfinite(L).all() or abs(np.linalg.det(L))<1e-10:raise ValueError('Calibration')
np.savetxt('to_source.txt',L)
a=np.asarray(im,float)
y,x=np.mgrid[:h,:w];M=L@np.stack([x,y,np.ones_like(x)]).reshape(3,-1)
sx,sy=(M[:2]/M[2]).reshape(2,h,w)
valid=(sx>=0)&(sy>=0)&(sx<=im.width-1)&(sy<=im.height-1)
for i,j,k in cfg.get('limits',[]):valid&=(i*sx+j*sy+k>0)
if valid.mean()<.25: raise ValueError('ROI')
z=nd.map_coordinates(a,[sy,sx],order=3,mode='nearest')
z[~valid]=np.median(z[valid])
np.save('clean',z.astype('f'));np.save('valid',valid)
np.save('box',cfg.get('box',[0,0,0,0]))
a=np.load('clean.npy')/255
Image.fromarray(np.uint8(np.clip(a*255,0,255))).save('plane.png')
