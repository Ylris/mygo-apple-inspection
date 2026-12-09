/** Offline coefficients for the Stage 05 two-step quality and SSC experiments. */
export async function loadSensingModel() {
  const response = await fetch(new URL('./sensing-model.json', import.meta.url));
  if (!response.ok) throw Error('无法载入品质模型。');
  return response.json();
}

export function sizeFromWidth(model, widthFraction, anchors = {}) {
  const c = model.calibration;
  const low = anchors.low ?? c.widthLow, high = anchors.high ?? c.widthHigh;
  if (![low, high, widthFraction].every(Number.isFinite) || low <= 0 || low >= high ||
      high > 1 || widthFraction <= 0 || widthFraction > 1) {
    throw RangeError('占宽比应在 0 至 1 之间，两个标定点需由小到大。');
  }
  const size = c.sizeP10 + (widthFraction-low) * (c.sizeP90-c.sizeP10) / (high-low);
  return {
    size,
    extrapolated: widthFraction < low || widthFraction > high,
    outsideTraining: size < c.sizeMin || size > c.sizeMax
  };
}

function sizeEstimates(model, size) {
  const {breaks, coefficients} = model.sizeSpline;
  // The fitted sklearn SplineTransformer uses constant extrapolation at both endpoints.
  const x = Math.max(breaks[0], Math.min(breaks.at(-1), size));
  let interval = 0;
  while (interval < breaks.length - 2 && x > breaks[interval+1]) interval++;
  const dx = x - breaks[interval];
  return coefficients.map(parts => parts[interval].reduce((total, c) => total * dx + c, 0));
}

function sscPercentile(sorted, value) {
  // Linear interpolation between empirical midranks. Equal SSC readings share one rank.
  const last = sorted.length-1;
  const midrank = pos => {
    let low = pos, high = pos;
    while (low > 0 && sorted[low-1] === sorted[pos]) low--;
    while (high < last && sorted[high+1] === sorted[pos]) high++;
    return (low+high) / (2*last);
  };
  if (value < sorted[0]) return 0;
  if (value > sorted[last]) return 1;
  const higher = sorted.findIndex(x => x >= value);
  if (sorted[higher] === value) return midrank(higher);
  const lower = higher - 1;
  const fraction = (value-sorted[lower]) / (sorted[higher]-sorted[lower]);
  return midrank(lower) + fraction * (midrank(higher)-midrank(lower));
}

function quantile(sorted, percentile) {
  const index = percentile * (sorted.length-1);
  const low = Math.floor(index), high = Math.ceil(index);
  return sorted[low] + (sorted[high]-sorted[low]) * (index-low);
}

export function predictQuality(model, {size, L, a, b, useColor = false}) {
  if (!Number.isFinite(size)) throw RangeError('请提供有效的原表 Size 或果面占宽比。');
  const [sizeSweetness, crunchiness] = sizeEstimates(model, size);
  const lab = [L,a,b];
  const available = lab.every(Number.isFinite);
  const colour = model.colour;
  const labSupported = available && colour.hull.every(([x,y,z,d]) => x*L + y*a + z*b + d <= 1e-8);
  const ssc = labSupported ? colour.intercept + colour.weights.reduce((sum,w,i)=>sum+w*lab[i],0) : null;
  const usedColor = Boolean(useColor && labSupported);
  const sweetness = usedColor ? quantile(model.sweetnessDistribution,sscPercentile(colour.sscDistribution,ssc)) : sizeSweetness;
  const {weights, intercept, powers} = model.classifier;
  const input = [size,sweetness,crunchiness];
  let logit = intercept;
  for (let i=0; i<weights.length; i++) {
    const term = powers[i].reduce((product, power, j) => product * input[j] ** power, 1);
    logit += weights[i] * term;
  }
  if (!Number.isFinite(logit)) throw RangeError('Size 超出可计算范围。');
  const qualityScore = 1 / (1+Math.exp(-logit));
  let reason = 'size_only';
  if (useColor) reason = usedColor ? 'color_percentile' : (available ? 'lab_outside' : 'lab_missing');
  return {size, sizeSweetness, sweetness, crunchiness, ssc, labSupported, usedColor, qualityScore, reason,
    outsideTraining: size < model.calibration.sizeMin || size > model.calibration.sizeMax};
}
