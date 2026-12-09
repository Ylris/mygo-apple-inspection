// Audit every exported score with the real front-end evaluation routine.
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {scoreQuality, videoDefectToPhoto} from '../web/quality-risk.js';
const file = process.argv[2] || new URL('../web/quality-models.json', import.meta.url);
const bundle = JSON.parse(readFileSync(file, 'utf8'));
const emit = process.argv.includes('--emit');
assert.equal(videoDefectToPhoto(0), 0);
assert.equal(videoDefectToPhoto(1), 1);
assert.ok(Math.abs(videoDefectToPhoto(0.962) - 0.543) < 1e-12);
assert.deepEqual(bundle.models.map(m => m.id), ['linear', 'quadratic', 'svm']);
const result = {};
const errors = [0, 0, 0];
for (const split of ['validation', 'test']) {
  result[split] = bundle[split].map(row => bundle.models.map((model,i) => {
    const score = scoreQuality(model, row);
    assert.ok(score > 0 && score < 100 && Number.isFinite(score));
    errors[i] = Math.max(errors[i], Math.abs(score - row.scores[i]));
    return score;
  }));
}
for (const model of bundle.models) {
  for (const tableRisk of [null, 0, 0.5, 1]) {
    const score = scoreQuality(model, {rot: 0.5, defect: 0.962, tableRisk, video: true});
    const direct = scoreQuality(model, {rot: 0.5, defect: 0.543, tableRisk});
    assert.ok(Math.abs(score - direct) < 1e-8);
  }
}
assert.ok(errors.every(x => x < 1e-8), 'sklearn/JS score drift: '+errors);
if (emit) {
  process.stdout.write(JSON.stringify(result));
  console.error('Maximum absolute sklearn/JavaScript score differences: ',errors);
} else {
  console.log('Verified exact scorer over',bundle.validation.length,'validation rows and',bundle.test.length,
    'test rows. Maximum differences:',errors);
}
