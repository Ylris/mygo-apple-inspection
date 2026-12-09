// Classification uses score >= cut. A tied score group always moves together.
export function operatingPoints(rows, modelIndex, range) {
  const sorted = [...rows].sort((a, b) => b.scores[modelIndex] - a.scores[modelIndex]);
  const positives = sorted.reduce((sum, row) => sum + row.label, 0);
  const negatives = sorted.length - positives;
  let tp = 0, fp = 0;
  const point = cut => ({cut, tp, fp, fn: positives - tp, tn: negatives - fp});
  const points = [point(range[1])]; // Finite upper bound above every observed development score.
  for (let i = 0; i < sorted.length; i++) {
    if (sorted[i].label) tp++; else fp++;
    const high = sorted[i].scores[modelIndex];
    const low = i + 1 < sorted.length ? sorted[i + 1].scores[modelIndex] : -Infinity;
    if (high !== low) points.push(point(high));
  }
  return points;
}

// Multiplying integer costs in common units preserves ties for decimal inputs.
export function costUnits(fnCost, fpCost) {
  const parts = [fnCost, fpCost].map(value => {
    const [coefficient, exponent = '0'] = String(value).split('e');
    const [whole, fraction = ''] = coefficient.split('.');
    return {coefficient: BigInt(whole + fraction), exponent: Number(exponent) - fraction.length};
  });
  const exponent = Math.min(...parts.map(part => part.exponent), 0);
  const [fn, fp] = parts.map(part => part.coefficient * 10n ** BigInt(part.exponent - exponent));
  return {fn, fp, decimals: -exponent};
}

export function costText(cost, decimals) {
  const value = String(cost).padStart(decimals + 1, '0');
  if (!decimals) return value;
  const fraction = value.slice(-decimals).replace(/0+$/, '');
  return value.slice(0, -decimals) + (fraction ? '.' + fraction : '');
}

export function recommend(models, settings) {
  const {mode, limit, costs} = settings;
  // All models share denominators. Counts suffice for ranking TPR and FPR.
  function better(a, b) {
    if (!b) return true;
    if (mode === 'cost' && a.cost !== b.cost) return a.cost < b.cost;
    if (a.tp !== b.tp) return a.tp > b.tp;
    return a.fp < b.fp;
  }
  const candidates = models.map((points, model) => {
    let best;
    for (const point of points) {
      if (mode === 'fpr' && 100 * point.fp / (point.fp + point.tn) > limit) continue;
      const cost = mode === 'cost' ? costs.fn * BigInt(point.fn) + costs.fp * BigInt(point.fp) : null;
      const candidate = {...point, cost, model};
      if (better(candidate, best)) best = candidate;
    }
    return best;
  });
  const best = candidates.reduce((a, b) => better(b, a) ? b : a);
  return {candidates, best};
}
