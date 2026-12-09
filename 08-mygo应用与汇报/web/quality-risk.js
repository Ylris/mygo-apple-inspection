// Both heads and the auxiliary estimated sensory score enter the same fitted classifier.
export async function loadQualityModels() {
  const response = await fetch(new URL('./quality-models.json', import.meta.url));
  if (!response.ok) throw Error('无法加载照片品质风险模型。');
  return response.json();
}

function unit(value, field) {
  if (!Number.isFinite(value) || value < 0 || value > 1) {
    throw RangeError(field + ' 应在 0 至 1 之间。');
  }
  return value;
}

export function videoDefectToPhoto(defect) {
  const peak = unit(defect, '视频外观缺陷峰值');
  // Odds shift chosen before validation, matching the stage 04 threshold to the photo threshold.
  const factor = (0.543 * (1 - 0.962)) / (0.962 * (1 - 0.543));
  return peak * factor / (1 - peak + peak * factor);
}

export function scoreQuality(model, {rot, defect, tableRisk, video = false}) {
  const raw = [unit(rot, '腐烂分'), video ? videoDefectToPhoto(defect) : unit(defect, '缺陷分'),
    tableRisk === null ? 0.5 : unit(tableRisk, '甜脆辅助分'), Number(tableRisk === null)];
  const z = raw.map((value, j) => (value - model.mean[j]) / model.scale[j]);
  let margin = model.intercept;
  if (model.id === 'svm') {
    for (let i = 0; i < model.support.length; i++) {
      const distance = model.support[i].reduce((sum, sv, j) => sum + (sv - z[j]) ** 2, 0);
      margin += model.dual[i] * Math.exp(-model.gamma * distance);
    }
  } else {
    const features = model.powers.map(powers => powers.reduce((value, power, j) => value * z[j] ** power, 1));
    margin += features.reduce((sum, value, j) => sum + value * model.coef[j], 0);
  }
  // SVM margins receive the same monotone display mapping; they are not calibrated probabilities.
  const sigmoid = margin >= 0 ? 1 / (1 + Math.exp(-margin)) : Math.exp(margin) / (1 + Math.exp(margin));
  return Math.max(1e-10, Math.min(100 - 1e-10, sigmoid * 100));
}
