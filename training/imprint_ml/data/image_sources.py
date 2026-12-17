"""Independent local encoded/oriented-RGB verification before target rendering."""
import hashlib
from pathlib import Path
import numpy as np
from PIL import Image,ImageOps,__version__ as pillow_version
from imprint_ml.contracts.annotations import AnnotationError

def _file_sha(path):
 h=hashlib.sha256()
 with Path(path).open('rb')as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
def _decode(path):
 with Image.open(path)as im:
  encoded_size=list(im.size);orientation=im.getexif().get(274);rgb=np.asarray(ImageOps.exif_transpose(im).convert('RGB')).copy()
 return rgb,dict(encoded_dimensions=encoded_size,exif_orientation=orientation,upright_dimensions=[rgb.shape[1],rgb.shape[0]],pixel_sha256=hashlib.sha256(rgb.tobytes()).hexdigest())

def load_verified_rgb(photo,resolve=lambda p:Path(p)):
 path=resolve(photo['image_path'])
 if _file_sha(path)!=photo['image_file_sha256']:raise AnnotationError('Source input file hash mismatch: '+photo['photo_id'])
 rgb,record=_decode(path);expected=photo.get('image_pixel_sha256')
 if expected is None and photo['image_space']=='source':expected=photo['source']['pixel_sha256']
 if expected is None:raise AnnotationError('Rectified RGB requires independent image_pixel_sha256')
 if record['pixel_sha256']!=expected:raise AnnotationError('Decoded RGB/EXIF pixel hash mismatch: '+photo['photo_id'])
 expected_size=photo.get('image_dimensions')
 if expected_size and record['upright_dimensions']!=list(expected_size):raise AnnotationError('Upright input dimensions mismatch')
 source=photo['source'];source_record=None
 if source.get('encoded_path'):
  encoded=resolve(source['encoded_path'])
  if _file_sha(encoded)!=source.get('encoded_sha256'):raise AnnotationError('Original encoded image hash mismatch')
  original,source_record=_decode(encoded)
  if source_record['pixel_sha256']!=source['pixel_sha256']:raise AnnotationError('Original JPEG/PNG source pixel claim not independently reproduced')
  if source.get('upright_dimensions')and source_record['upright_dimensions']!=source['upright_dimensions']:raise AnnotationError('Original EXIF orientation/dimensions mismatch')
  del original
 return rgb,dict(decoder='Pillow '+pillow_version+' ImageOps.exif_transpose RGB',input=record,independent_encoded_source=source_record,
   client_hash_trusted_without_decode=False,input_file_sha256=photo['image_file_sha256'])
