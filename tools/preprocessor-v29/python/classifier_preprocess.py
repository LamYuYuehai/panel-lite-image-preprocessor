"""Source-RGB context crops for the optional, non-authoritative role classifier.

This helper does not detect objects, rectify pixels, or alter the Classic model.
The crop arithmetic matches imprint_ml.data.classification_dataset (v3).
"""
import hashlib
import numpy as np
from PIL import Image

VERSION = 'imprint-browser-classifier-crops-1.0.0'


def verify_source(rgb, model):
    if rgb.dtype != np.uint8 or rgb.ndim != 3 or rgb.shape[2] != 3:
        raise ValueError('Classifier requires original uint8 RGB')
    if list(rgb.shape[:2]) != [model['sourceHeight'], model['sourceWidth']]:
        raise ValueError('Classifier original-source dimensions mismatch')
    digest = hashlib.sha256(rgb.tobytes()).hexdigest()
    if digest != model['sourcePixelSHA256']:
        raise ValueError('Classifier original-source RGB SHA mismatch')
    return digest


def _context_box(row, context_scale):
    explicit = row.get('classification_context', {})
    if explicit.get('coordinate_space', 'source') != 'source':
        raise ValueError('Classifier context must use source pixels')
    if explicit.get('bbox') is not None:
        box = np.asarray(explicit['bbox'], float)
        if box.shape != (4,) or not np.isfinite(box).all() or np.any(box[2:] <= box[:2]):
            raise ValueError('Invalid classifier source-context bbox')
        return box.tolist()
    # Never substitute rectifiedPoints/fittedCenter/classRadius here.
    points = row.get('contourPoints') or row.get('sourceReviewPoints')
    if points is not None:
        q = np.asarray(points, float)
        if q.ndim != 2 or q.shape[1] != 2 or len(q) < 3 or not np.isfinite(q).all():
            raise ValueError('Invalid measured source footprint')
        lo, hi = q.min(0), q.max(0)
        center = (lo + hi) / 2
        side = max(hi - lo) * context_scale
    else:
        center = row.get('sourceFittedCenter', row.get('sourceReviewCenter'))
        radius = explicit.get('radius', row.get('sourceRadius'))
        if center is None or radius is None:
            return None
        center = np.asarray(center, float)
        if center.shape != (2,) or not np.isfinite(center).all():
            raise ValueError('Invalid source context center')
        side = float(radius) * 2 * context_scale
    if not np.isfinite(side) or side <= 0:
        raise ValueError('Classifier source context has no finite extent')
    return [float(center[0] - side / 2), float(center[1] - side / 2),
            float(center[0] + side / 2), float(center[1] + side / 2)]


def classifier_jobs(model, instance_ids=None, context_scale=2.5):
    if not 1 <= context_scale <= 8:
        raise ValueError('Invalid classifier context scale')
    selected = None if instance_ids is None else set(instance_ids)
    jobs, seen = [], set()
    for bucket in ('contours', 'outerBoundaryReviews', 'sourcePositionReviews'):
        for row in model.get(bucket, []):
            ident = row.get('instanceId')
            if not isinstance(ident, str) or not ident:
                raise ValueError('Classifier requires stable instanceId')
            if ident in seen:
                continue
            seen.add(ident)
            if selected is not None and ident not in selected:
                continue
            job = {'instance_id': ident, 'box': None, 'reason': 'no_source_context'}
            if row.get('physicalRole') == 'annotation' or row.get('appearanceMode') == 'annotation':
                job['reason'] = 'internal_annotation_not_physical_instance'
            else:
                try:
                    job['box'] = _context_box(row, context_scale)
                except (ValueError, TypeError, OverflowError) as exc:
                    job['reason'] = 'invalid_source_context: ' + str(exc)
            jobs.append(job)
    if selected is not None and selected - seen:
        raise ValueError('Classifier requested unknown stable instance IDs')
    return jobs


def crop_context(rgb, box, crop_size=96):
    if not 16 <= crop_size <= 512:
        raise ValueError('Classifier crop size must be 16..512')
    box = np.asarray(box, float)
    if box.shape != (4,) or not np.isfinite(box).all() or np.any(box[2:] <= box[:2]):
        raise ValueError('Invalid classifier source crop')
    lo = np.floor(box[:2]).astype(int)
    hi = np.ceil(box[2:]).astype(int)
    side = int(max(hi - lo))
    center = (lo + hi) / 2
    lo = np.floor(center - side / 2).astype(int)
    hi = lo + side
    if side <= 0 or side > max(rgb.shape[:2]) * 8:
        raise ValueError('Classifier crop extent invalid')
    out = np.full((side, side, 3), 255, np.uint8)
    x0, y0 = np.maximum(lo, 0)
    x1, y1 = np.minimum(hi, [rgb.shape[1], rgb.shape[0]])
    if x1 <= x0 or y1 <= y0:
        raise ValueError('Classifier crop has no source pixels')
    out[y0-lo[1]:y1-lo[1], x0-lo[0]:x1-lo[0]] = rgb[y0:y1, x0:x1]
    resized = np.asarray(Image.fromarray(out).resize((crop_size, crop_size), Image.Resampling.BILINEAR)).copy()
    scale = crop_size / side
    meta = dict(source_bbox=[*lo.tolist(), *hi.tolist()],
                source_to_crop=[[scale, 0, scale*(.5-lo[0])-.5],
                                [0, scale, scale*(.5-lo[1])-.5], [0, 0, 1]],
                padding_pixels=int(side*side-max(0, x1-x0)*max(0, y1-y0)),
                crop_size=crop_size, resize='Pillow bilinear; pixel-center affine recorded',
                input_channels='original upright RGB only')
    return resized, meta


def classifier_tensor(rgb, box, crop_size=96):
    image, meta = crop_context(rgb, box, crop_size)
    return np.ascontiguousarray(image.transpose(2, 0, 1).astype(np.float32)[None] / 255), meta


def attach_predictions(model, report):
    if report['source_pixel_sha256'] != model['sourcePixelSHA256']:
        raise ValueError('Classification attachment source SHA mismatch')
    by_id = {p['instance_id']: p for p in report['predictions']}
    for bucket in ('contours', 'outerBoundaryReviews', 'sourcePositionReviews'):
        for row in model.get(bucket, []):
            if row.get('instanceId') in by_id:
                # Predictions remain separate from confirmed role/presence/geometry.
                row['physical_role_prediction'] = by_id[row['instanceId']]
    model['classification'] = report
