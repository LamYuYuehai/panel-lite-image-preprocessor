'use strict';
// Executes the shipped ONNX Runtime Web WASM engine in Node, not the native ORT
// Python backend. Inputs are generated synthetic tensors; no photographs used.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const assert = require('node:assert/strict');
const { pathToFileURL } = require('node:url');
const { execFileSync } = require('node:child_process');

function argument(name, fallback) {
  const position = process.argv.indexOf(name);
  return position < 0 ? fallback : process.argv[position + 1];
}
const repository = path.resolve(argument('--repo', path.join(__dirname, '..')));
const python = argument('--python', process.env.IMPRINT_PYTHON || 'python');
const destination = argument('--output', null);
const runtime = path.join(repository, 'tools/preprocessor/vendor/onnxruntime');
const modelRoot = path.join(repository, 'tools/preprocessor/models');
const candidateDirectory = path.join(modelRoot, 'jet-drain-res9-transfer');
const digest = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const readJSON = filename => JSON.parse(fs.readFileSync(filename, 'utf8'));
const manifest = readJSON(path.join(candidateDirectory, 'manifest.json'));
const explanation = readJSON(path.join(candidateDirectory, 'explain-manifest.json'));

const pythonReference = String.raw`
import sys,json,hashlib
from pathlib import Path
import numpy as np
import torch
root=Path(sys.argv[1])
sys.path.insert(0,str(root/'training'))
from imprint_ml.residual_classifier import read_checkpoint
torch.set_num_threads(2)
model,state=read_checkpoint(root/'tools/preprocessor/models/jet-drain-res9-transfer/inference.pt')
cases={
 'zeros':np.zeros((1,3,96,96),dtype=np.float32),
 'ones':np.ones((1,3,96,96),dtype=np.float32),
 'byte-ramp-257':((np.arange(3*96*96,dtype=np.uint32)%257).astype(np.float32)/np.float32(256)).reshape(1,3,96,96)
}
with torch.inference_mode():
 outputs={name:model(torch.from_numpy(value)).numpy().reshape(-1).tolist() for name,value in cases.items()}
print(json.dumps({'torch_version':str(torch.__version__),'logits':outputs,'checkpoint_sha256':state['_loaded_checkpoint_sha256']}))
`;
const reference = JSON.parse(execFileSync(python, ['-c', pythonReference, repository], { encoding: 'utf8' }));
assert.equal(reference.checkpoint_sha256, manifest.checkpoint_sha256);

const ort = require(path.join(runtime, 'ort.wasm.min.js'));
ort.env.wasm.numThreads = 1;
ort.env.wasm.proxy = false;
ort.env.wasm.wasmPaths = pathToFileURL(runtime + path.sep).href;

function input(name) {
  const result = new Float32Array(3 * 96 * 96);
  if (name === 'ones') result.fill(1);
  else if (name === 'byte-ramp-257') {
    for (let i = 0; i < result.length; i++) result[i] = (i % 257) / 256;
  }
  return new ort.Tensor('float32', result, [1, 3, 96, 96]);
}
function maxDifference(a, b) {
  assert.equal(a.length, b.length);
  return Math.max(...Array.from(a, (value, index) => Math.abs(value - b[index])));
}
function reconstruct(feature) {
  assert.deepEqual(feature.dims, [1, 64, 12, 12]);
  const global = new Float64Array(64);
  const center = new Float64Array(64);
  for (let channel = 0; channel < 64; channel++) {
    for (let y = 0; y < 12; y++) for (let x = 0; x < 12; x++) {
      const value = feature.data[channel * 144 + y * 12 + x];
      global[channel] += value / 144;
      if (x >= 3 && x < 9 && y >= 3 && y < 9) center[channel] += value / 36;
    }
  }
  const features = [...global, ...center];
  return explanation.linear_weights.map((weights, index) =>
    weights.reduce((sum, weight, i) => sum + weight * features[i], explanation.linear_bias[index]));
}

(async () => {
  const sessions = [];
  try {
    const paths = [
      path.join(modelRoot, 'jet-drain-manual2000/weights.onnx'),
      path.join(candidateDirectory, 'weights.onnx'),
      path.join(candidateDirectory, 'explain.onnx')
    ];
    const hashes = [];
    for (const filename of paths) {
      const bytes = fs.readFileSync(filename);
      hashes.push(digest(bytes));
      sessions.push(await ort.InferenceSession.create(new Uint8Array(bytes), { executionProviders: ['wasm'] }));
    }
    assert.equal(hashes[1], manifest.onnx_sha256);
    assert.equal(hashes[2], explanation.onnx_sha256);
    const checks = [];
    for (const name of ['zeros', 'ones', 'byte-ramp-257']) {
      const tensor = input(name);
      const old = await sessions[0].run({ rgb: tensor });
      const current = await sessions[1].run({ rgb: tensor });
      const traced = await sessions[2].run({ rgb: tensor });
      assert.deepEqual(current.role_logits.dims, [1, 2]);
      assert.equal(explanation.layers.length, 9);
      for (const layer of explanation.layers) {
        assert.deepEqual(traced[layer.convolution].dims, layer.shape);
        assert.deepEqual(traced[layer.activation].dims, layer.shape);
      }
      const errors = {
        wasm_vs_torch_max_abs: maxDifference(current.role_logits.data, reference.logits[name]),
        residual_vs_source_wasm_max_abs: maxDifference(current.role_logits.data, old.role_logits.data),
        explain_vs_inference_wasm_max_abs: maxDifference(traced.role_logits.data, current.role_logits.data),
        feature_reconstruction_max_abs: maxDifference(reconstruct(traced.feature_map), current.role_logits.data)
      };
      for (const [kind, error] of Object.entries(errors)) assert.ok(error <= 1e-5, `${name}: ${kind}=${error}`);
      checks.push({ case: name, ...errors, logits: Array.from(current.role_logits.data), passed: true });
      tensor.dispose();
      for (const result of [old, current, traced]) for (const value of Object.values(result)) value.dispose();
    }
    const report = {
      scope: 'Numerical parity only; synthetic inputs; no image accuracy claim',
      backend: 'onnxruntime-web WASM executing in Node',
      runtime_version: ort.env.versions.web, node_version: process.version,
      python_torch_version: reference.torch_version, wasm_threads: 1,
      tolerance: 1e-5, checks, passed: true,
      model_sha256: manifest.onnx_sha256, explain_sha256: explanation.onnx_sha256,
      checkpoint_sha256: reference.checkpoint_sha256
    };
    if (destination) {
      const filename = path.resolve(destination);
      fs.mkdirSync(path.dirname(filename), { recursive: true });
      fs.writeFileSync(filename, JSON.stringify(report, null, 2) + '\n');
    }
    console.log(JSON.stringify(report, null, 2));
  } finally {
    for (const session of sessions) await session.release();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
