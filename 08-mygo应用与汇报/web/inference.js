const SIZE = 224;
const MEAN = [0.485, 0.456, 0.406];
const STD = [0.229, 0.224, 0.225];
const PAD = [124, 116, 104];
let sessionPromise;

function getSession() {
  if (!sessionPromise) {
    ort.env.wasm.numThreads = 1;
    ort.env.wasm.proxy = false;
    ort.env.wasm.wasmPaths = new URL('./vendor/', window.location.href).href;
    sessionPromise = ort.InferenceSession.create('apple.onnx', {executionProviders: ['wasm']})
      .catch(error => { sessionPromise = null; throw error; });
  }
  return sessionPromise;
}

export function canvasFrame(media, limit) {
  const width = media.videoWidth || media.naturalWidth || media.width;
  const height = media.videoHeight || media.naturalHeight || media.height;
  const scale = Math.min(1, limit / Math.max(width, height));
  const canvas = document.createElement('canvas');
  canvas.width = Math.max(1, Math.round(width * scale));
  canvas.height = Math.max(1, Math.round(height * scale));
  const context = canvas.getContext('2d', {willReadFrequently:true});
  context.drawImage(media, 0, 0, canvas.width, canvas.height);
  return canvas;
}

function roundEven(value) {
  const base = Math.floor(value);
  return value - base === 0.5 ? base + base % 2 : Math.round(value);
}

// Pillow's bilinear resize widens the triangle when downsampling.
function kernels(source, dest) {
  const ratio = source / dest;
  const radius = Math.max(1, ratio);
  return Array.from({length: dest}, (_, i) => {
    const center = (i + 0.5) * ratio;
    const start = Math.max(0, Math.floor(center - radius + 0.5));
    const end = Math.min(source, Math.floor(center + radius + 0.5));
    const weights = [];
    let sum = 0;
    for (let j = start; j < end; j++) {
      const weight = Math.max(0, 1 - Math.abs((j + 0.5 - center) / radius));
      weights.push(weight); sum += weight;
    }
    return {start, weights: weights.map(w => w / sum)};
  });
}

function preprocess(media) {
  const canvas = canvasFrame(media, 4096);
  const {width, height} = canvas;
  const pixels = canvas.getContext('2d').getImageData(0, 0, width, height).data;
  const scale = SIZE / Math.max(width, height);
  const w = Math.max(1, roundEven(width * scale)), h = Math.max(1, roundEven(height * scale));
  const horizontal = kernels(width, w), vertical = kernels(height, h);
  const intermediate = new Uint8Array(height * w * 3);
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < w; x++) {
      const {start, weights} = horizontal[x];
      for (let c = 0; c < 3; c++) {
        let sum = 0;
        for (let k = 0; k < weights.length; k++) sum += pixels[(y * width + start + k) * 4 + c] * weights[k];
        intermediate[(y * w + x) * 3 + c] = Math.round(sum);
      }
    }
  }
  const data = new Float32Array(3 * SIZE * SIZE);
  const left = roundEven((SIZE - w) / 2), top = roundEven((SIZE - h) / 2);
  for (let c = 0; c < 3; c++) {
    const offset = c * SIZE * SIZE;
    data.fill((PAD[c] / 255 - MEAN[c]) / STD[c], offset, offset + SIZE * SIZE);
    for (let y = 0; y < h; y++) {
      const {start, weights} = vertical[y];
      for (let x = 0; x < w; x++) {
        let sum = 0;
        for (let k = 0; k < weights.length; k++) sum += intermediate[((start + k) * w + x) * 3 + c] * weights[k];
        data[offset + (y + top) * SIZE + x + left] = (Math.round(sum) / 255 - MEAN[c]) / STD[c];
      }
    }
  }
  return new ort.Tensor('float32', data, [1, 3, SIZE, SIZE]);
}

export async function scores(media) {
  const session = await getSession();
  const input = preprocess(media);
  const output = await session.run({photo: input});
  const result = Array.from(output.scores.data);
  input.dispose(); output.scores.dispose();
  if (result.length !== 2 || result.some(s => !Number.isFinite(s))) throw Error('模型输出无效。');
  return {rot: result[0], defect: result[1]};
}
