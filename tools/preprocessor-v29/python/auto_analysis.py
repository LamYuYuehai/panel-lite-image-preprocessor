"""Conservative preset selection from a bounded original-ROI sample, no fitting changes."""
import cv2
import numpy as np

VERSION = 'imprint-automatic-analysis-1.0.0'

def _score(mask):
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    count = 0
    for q in contours:
        x,y,w,h = cv2.boundingRect(q)
        a = cv2.contourArea(q)
        p = cv2.arcLength(q, True)
        if x <= 0 or y <= 0 or x+w >= mask.shape[1] or y+h >= mask.shape[0]:
            continue
        if 4 <= a <= mask.size * .06 and .45 <= w/max(1,h) <= 2.2 and a/max(1,w*h) >= .25 and p > 0 and 4*np.pi*a/(p*p) >= .3:
            count += 1
    return count

def choose(rgb, roi, requested):
    q = np.asarray(roi, dtype=np.float32)
    if q.shape != (4,2) or not np.isfinite(q).all():
        raise ValueError('Automatic analysis requires four finite ROI corners')
    destination = np.array([[0,0],[255,0],[255,255],[0,255]], np.float32)
    matrix = cv2.getPerspectiveTransform(q, destination)
    sample = cv2.warpPerspective(rgb, matrix, (256,256), flags=cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE)
    gray = cv2.cvtColor(sample, cv2.COLOR_RGB2GRAY)
    threshold, bright = cv2.threshold(gray,0,255,cv2.THRESH_BINARY+cv2.THRESH_OTSU)
    bright_score, dark_score = _score(bright), _score(255-bright)
    # Require strong discrete-object evidence before departing from the established bright preset.
    dark = dark_score >= 6 and dark_score > 1.6*bright_score+2
    parameters = dict(requested)
    parameters['polarity'] = 'dark' if dark else 'bright'
    evidence = {'version':VERSION, 'polarity':parameters['polarity'], 'bright_candidates':bright_score,
                'dark_candidates':dark_score, 'sample_size':[256,256], 'sample_threshold':float(threshold),
                'polarity_uncertain':not dark and bright_score < max(6, 1.3*dark_score),
                'original_roi_preserved':True, 'parameters_are_a_starting_point':True,
                'training_performed':False, 'result_requires_review':True}
    return parameters, evidence
