'use strict';
// Arithmetic on real CNN tensors. These maps explain class scores, not contours.
(function (root) {
  function shapeOf(shape) {
    if (!Array.isArray(shape) || shape.length !== 4 || shape[0] !== 1 ||
        !shape.slice(1).every(v => Number.isInteger(v) && v > 0 && v <= 4096)) {
      throw Error('Expected a finite NCHW feature shape with batch size one');
    }
    const [, channels, height, width] = shape;
    const pixels = height * width;
    if (channels * pixels > 16777216) throw Error('Explanation tensor is too large');
    return { channels, height, width, pixels };
  }
  function finite(data, length, label) {
    if (!data || data.length !== length || !Array.from(data).every(Number.isFinite)) {
      throw Error('Invalid ' + label);
    }
  }
  function range(data) {
    if (!data || !data.length) throw Error('Cannot scale an empty map');
    let min = Infinity, max = -Infinity;
    for (const value of data) {
      if (!Number.isFinite(value)) throw Error('Cannot scale a nonfinite map');
      min = Math.min(min, value); max = Math.max(max, value);
    }
    return { min, max };
  }
  function meanAbsolute(data, shape) {
    const { channels, pixels } = shapeOf(shape);
    finite(data, channels * pixels, 'feature tensor');
    const values = new Float64Array(pixels);
    for (let c = 0; c < channels; c++) {
      for (let p = 0; p < pixels; p++) values[p] += Math.abs(data[c * pixels + p]) / channels;
    }
    return values;
  }
  function spatialContributions(data, shape, slice, weights, bias, actualLogits) {
    const { channels, height, width, pixels } = shapeOf(shape);
    finite(data, channels * pixels, 'last spatial feature tensor');
    if (!Array.isArray(slice) || slice.length !== 4 || !slice.every(Number.isInteger)) throw Error('Invalid center slice');
    const [y0, y1, x0, x1] = slice;
    if (y0 < 0 || x0 < 0 || y1 > height || x1 > width || y1 <= y0 || x1 <= x0) throw Error('Center slice is outside the feature map');
    if (!Array.isArray(weights) || weights.length !== 2) throw Error('Expected Jet and Drain head weights');
    for (const w of weights) finite(w, 2 * channels, 'linear head weights');
    finite(bias, 2, 'linear head bias');
    if (actualLogits != null) finite(actualLogits, 2, 'actual logits');
    const centerPixels = (y1 - y0) * (x1 - x0);
    const context = new Float64Array(pixels), center = new Float64Array(pixels), total = new Float64Array(pixels);
    const classSums = [bias[0], bias[1]];
    const centerMask = new Uint8Array(pixels);
    for (let y = 0; y < height; y++) {
      for (let x = 0; x < width; x++) {
        const p = y * width + x, inside = y >= y0 && y < y1 && x >= x0 && x < x1;
        centerMask[p] = inside ? 1 : 0;
        for (let k = 0; k < channels; k++) {
          const a = data[k * pixels + p];
          context[p] += (weights[0][k] - weights[1][k]) * a / pixels;
          if (inside) center[p] += (weights[0][channels + k] - weights[1][channels + k]) * a / centerPixels;
          for (let cls = 0; cls < 2; cls++) {
            classSums[cls] += weights[cls][k] * a / pixels;
            if (inside) classSums[cls] += weights[cls][channels + k] * a / centerPixels;
          }
        }
        total[p] = context[p] + center[p];
      }
    }
    const biasDifference = bias[0] - bias[1];
    const mapSum = total.reduce((a, b) => a + b, 0);
    const reconstructed = mapSum + biasDifference;
    const actualDifference = actualLogits ? actualLogits[0] - actualLogits[1] : classSums[0] - classSums[1];
    const tolerance = 2e-4 * Math.max(1, ...classSums.map(Math.abs), ...(actualLogits || []).map(Math.abs));
    if (Math.abs(reconstructed - actualDifference) > tolerance ||
        actualLogits && classSums.some((v, i) => Math.abs(v - actualLogits[i]) > tolerance)) {
      throw Error('Spatial class contributions do not reconstruct the actual network logits');
    }
    let absoluteCenter = 0, absoluteOutside = 0, positive = 0, negative = 0;
    for (let p = 0; p < pixels; p++) {
      if (centerMask[p]) absoluteCenter += Math.abs(total[p]); else absoluteOutside += Math.abs(total[p]);
      if (total[p] >= 0) positive += total[p]; else negative += total[p];
    }
    const absoluteTotal = absoluteCenter + absoluteOutside;
    return {
      schema_version: 'imprint-class-contribution-v1', sign: 'positive_Jet_negative_Drain',
      shape: [height, width], center_slice: slice.slice(), context, center, total,
      bias_difference: biasDifference, map_sum: mapSum, reconstructed_logit_difference: reconstructed,
      actual_logit_difference: actualDifference, reconstruction_error: Math.abs(reconstructed - actualDifference),
      reconstructed_logits: classSums, positive_sum: positive, negative_sum: negative,
      center_absolute_fraction: absoluteTotal ? absoluteCenter / absoluteTotal : null,
      outside_absolute_fraction: absoluteTotal ? absoluteOutside / absoluteTotal : null,
      center_region_semantics: 'fixed pooling region; not an object mask',
      interpretation: 'class-score contribution at feature-map resolution; not segmentation or defect probability'
    };
  }
  const api = Object.freeze({ shapeOf, range, meanAbsolute, spatialContributions });
  root.ImprintExplanationMath = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(globalThis);
