// Run with node to verify the exact JavaScript predictors used in the app.
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {predictQuality, sizeFromWidth} from '../web/sensing-model.js';

const model = JSON.parse(readFileSync(new URL('../web/sensing-model.json', import.meta.url)));
const records = model.holdout;
const errors = {sweetness:0, crunchiness:0, score:0};
for (const row of records) {
  const p = predictQuality(model, row);
  errors.sweetness = Math.max(errors.sweetness, Math.abs(p.sweetness-row.sweetness));
  errors.crunchiness = Math.max(errors.crunchiness, Math.abs(p.crunchiness-row.crunchiness));
  errors.score = Math.max(errors.score, Math.abs(p.qualityScore-row.score));
}
for (const delta of Object.values(errors)) assert.ok(delta < 1e-10);
const positive = records.filter(r => r.label === 1), negative = records.filter(r => r.label === 0);
const concordant = positive.reduce((total, p) => total + negative.reduce(
  (count, n) => count + (p.score > n.score ? 1 : p.score === n.score ? .5 : 0),0),0);
const auc = concordant/(positive.length*negative.length);
assert.ok(Math.abs(auc-0.6429290183063644) < 1e-12);
const r = model.reference;
const test = records[0];
const colourPrediction = predictQuality(model,{size:test.size, ...r, useColor:true});
assert.ok(colourPrediction.usedColor && Math.abs(colourPrediction.ssc-r.predictedSsc) < 1e-10);
const outside = predictQuality(model,{size:test.size,L:50,a:100,b:0,useColor:true});
assert.ok(!outside.usedColor && outside.ssc === null && outside.reason === 'lab_outside');
assert.ok(Math.abs(outside.qualityScore-test.score) < 1e-10);
const missing = predictQuality(model,{size:test.size,useColor:true});
assert.equal(missing.reason, 'lab_missing');
const cal = model.calibration;
assert.ok(Math.abs(sizeFromWidth(model,.35).size-cal.sizeP10) < 1e-12);
assert.ok(Math.abs(sizeFromWidth(model,.75).size-cal.sizeP90) < 1e-12);
assert.equal(sizeFromWidth(model,.9).extrapolated,true);
assert.throws(()=>sizeFromWidth(model,.5,{low:.9,high:.1}));
console.log({heldOut:records.length, positive:positive.length, negative:negative.length,
  maximumDifferences:errors, auc, rowExample:test, reference:r, colourPrediction});
