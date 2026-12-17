"""Trained-map provenance protocol; importing this module needs only stdlib."""
import hashlib
import math
from .annotations import AnnotationError,HEAD_SEMANTICS

PIXEL_CENTERS='zero_based_integer_pixel_centers'
PROBABILITY_HEADS=('prob_center','prob_foreground','prob_boundary')
POLICIES=('pseudo_diagnostic','verified_supervision','mixed_sources_diagnostic')

def validate_prediction_metadata(info,*,rectified_pixel_sha256,rectified_shape):
 if not isinstance(info,dict):raise AnnotationError('model_info must be an object')
 digest=info.get('checkpoint_sha256',info.get('checkpointSHA'))
 if not isinstance(digest,str)or len(digest)!=64 or any(c not in'0123456789abcdef'for c in digest):raise AnnotationError('A real trained checkpoint SHA256 is required')
 steps=info.get('trainedSteps',info.get('trained_steps',0))
 if info.get('trained')is not True or isinstance(steps,bool)or not isinstance(steps,(int,float))or not math.isfinite(steps)or int(steps)!=steps or steps<=0:raise AnnotationError('Random/untrained weights cannot enable learned evidence')
 if info.get('training_policy')not in POLICIES:raise AnnotationError('Explicit compatible training policy required')
 if info.get('rectifiedPixelSHA256',info.get('RGBsha'))!=rectified_pixel_sha256:raise AnnotationError('Prediction belongs to another original rectified photo')
 if list(info.get('rectifiedShape',[]))!=list(rectified_shape):raise AnnotationError('Prediction rectified shape mismatch')
 if info.get('pixel_centers')!=PIXEL_CENTERS:raise AnnotationError('Prediction pixel-center convention mismatch')
 return info

def validate_prediction_bundle(bundle,rgb):
 # Optional array check imports NumPy only when invoked; local annotation
 # services can import the contracts package without training dependencies.
 import numpy as np
 image=np.asarray(rgb)
 if image.dtype!=np.uint8 or image.ndim!=3 or image.shape[2]!=3:raise AnnotationError('Expected immutable original HWC uint8 RGB')
 digest=hashlib.sha256(np.ascontiguousarray(image).tobytes()).hexdigest()
 validate_prediction_metadata(bundle.get('model_info'),rectified_pixel_sha256=digest,rectified_shape=image.shape[:2])
 for head in PROBABILITY_HEADS:
  a=np.asarray(bundle.get(head))
  if a.dtype!=np.float32 or a.shape!=image.shape[:2]or not np.isfinite(a).all()or np.any((a<0)|(a>1)):raise AnnotationError(head+' must be finite float32 HW probability in [0,1]')
 return bundle
