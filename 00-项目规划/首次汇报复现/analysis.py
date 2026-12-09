"""苹果品质分类：全部实验数字与图表的生成脚本。用法: python -I analysis.py <csv> <outdir>"""
import sys, json, os
import numpy as np, pandas as pd
from scipy import stats
from sklearn.model_selection import train_test_split, StratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler, PolynomialFeatures
from sklearn.linear_model import LogisticRegression
from sklearn.discriminant_analysis import LinearDiscriminantAnalysis, QuadraticDiscriminantAnalysis
from sklearn.svm import SVC
from sklearn.base import clone
from sklearn.metrics import roc_auc_score, roc_curve, confusion_matrix, brier_score_loss, log_loss
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker
from matplotlib.patches import Ellipse

csv, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
R = {}
plt.rcParams.update({"font.family": ["Microsoft YaHei"], "axes.unicode_minus": False,
                     "axes.spines.top": False, "axes.spines.right": False, "font.size": 11,
                     "axes.grid": True, "grid.color": "#e6e6e6", "grid.linewidth": .8, "savefig.dpi": 200})
COL = {"LR": "#245e9b", "LRQ": "#7a4fb0", "SVM": "#b34928"}
NAME = {"LR": "线性逻辑回归", "LRQ": "二次逻辑回归", "SVM": "RBF-SVM"}
LS = {"LR": "-", "LRQ": "--", "SVM": "-"}
MODELS = ["LR", "LRQ", "SVM"]

# ---------------- 数据 ----------------
df = pd.read_csv(csv).dropna()
df["Acidity"] = df["Acidity"].astype(float)
F = ["Size", "Weight", "Sweetness", "Crunchiness", "Juiciness", "Ripeness", "Acidity"]
X = df[F].values; y = (df.Quality == "bad").astype(int).values
Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.2, stratify=y, random_state=42)
skf = StratifiedKFold(5, shuffle=True, random_state=42)
folds = list(skf.split(Xtr, ytr))
R["n"] = dict(total=len(y), bad=int(y.sum()), train=len(ytr), train_bad=int(ytr.sum()), test=len(yte), test_bad=int(yte.sum()))

# 描述统计（训练集，标准化后）与 Box's M 检验
sc = StandardScaler().fit(Xtr); Z = sc.transform(Xtr)
Z0, Z1 = Z[ytr == 0], Z[ytr == 1]
desc = []
for j, f in enumerate(F):
    lev = stats.levene(Z0[:, j], Z1[:, j])
    desc.append(dict(f=f, m0=Z0[:, j].mean(), s0=Z0[:, j].std(ddof=1), m1=Z1[:, j].mean(), s1=Z1[:, j].std(ddof=1),
                     t_p=stats.ttest_ind(Z0[:, j], Z1[:, j], equal_var=False).pvalue,
                     F_ratio=Z0[:, j].var(ddof=1) / Z1[:, j].var(ddof=1), lev_p=lev.pvalue,
                     auc=roc_auc_score(ytr, Xtr[:, j])))
R["desc"] = desc
def box_m(groups):
    k = len(groups); p = groups[0].shape[1]
    ns = np.array([g.shape[0] for g in groups]); N = ns.sum()
    Ss = [np.cov(g.T) for g in groups]
    Sp = sum((n - 1) * S for n, S in zip(ns, Ss)) / (N - k)
    M = (N - k) * np.linalg.slogdet(Sp)[1] - sum((n - 1) * np.linalg.slogdet(S)[1] for n, S in zip(ns, Ss))
    c = (2 * p * p + 3 * p - 1) / (6 * (p + 1) * (k - 1)) * (sum(1 / (ns - 1)) - 1 / (N - k))
    df_ = p * (p + 1) * (k - 1) / 2
    chi = M * (1 - c)
    return M, chi, df_, stats.chi2.sf(chi, df_)
M, chi, dfm, pm = box_m([Z0, Z1])
R["boxm"] = dict(M=M, chi2=chi, df=dfm, p=pm)
S0, S1 = np.cov(Z0.T), np.cov(Z1.T)
R["cov"] = dict(w_var0=S0[1, 1], w_var1=S1[1, 1],
                corr_size_acid0=S0[0, 6] / np.sqrt(S0[0, 0] * S0[6, 6]),
                corr_size_acid1=S1[0, 6] / np.sqrt(S1[0, 0] * S1[6, 6]),
                frob=np.linalg.norm(S0 - S1) / np.linalg.norm((S0 + S1) / 2))

# ---------------- 模型定义 ----------------
def lr(C=1.0): return make_pipeline(StandardScaler(), LogisticRegression(C=C, max_iter=5000))
def lrq(C=1.0): return make_pipeline(StandardScaler(), PolynomialFeatures(2, include_bias=False), StandardScaler(),
                                     LogisticRegression(C=C, max_iter=10000))
def svm(C=100, g=0.1): return make_pipeline(StandardScaler(), SVC(C=C, gamma=g))
def score(m, X_):
    return m.predict_proba(X_)[:, 1] if hasattr(m[-1], "predict_proba") and not isinstance(m[-1], SVC) else m.decision_function(X_)

def cv_eval(make, Xa=Xtr, ya=ytr):
    tr, va, oof = [], [], np.zeros(len(ya))
    for a, b in folds:
        m = make().fit(Xa[a], ya[a])
        tr.append(roc_auc_score(ya[a], score(m, Xa[a]))); s = score(m, Xa[b]); va.append(roc_auc_score(ya[b], s)); oof[b] = s
    return dict(tr=np.mean(tr), va=np.mean(va), sd=np.std(va, ddof=1), gap=np.mean(np.array(tr) - np.array(va)), vas=va), oof

# 线性 LR 与 LDA（共享协方差假设下的生成式对照）、QDA
cvLR, oofLR = cv_eval(lambda: lr(1.0))
R["cv_LR"] = cvLR
R["cv_LDA"] = cv_eval(lambda: make_pipeline(StandardScaler(), LinearDiscriminantAnalysis()))[0]
R["cv_QDA"] = cv_eval(lambda: make_pipeline(StandardScaler(), QuadraticDiscriminantAnalysis()))[0]
# 二次 LR 选 C
R["cv_LRQ_grid"] = {}
for C in [0.01, 0.1, 1, 10]:
    R["cv_LRQ_grid"][C] = cv_eval(lambda: lrq(C))[0]
C_q = max(R["cv_LRQ_grid"], key=lambda c: R["cv_LRQ_grid"][c]["va"])
cvLRQ, oofLRQ = cv_eval(lambda: lrq(C_q)); R["C_q"] = C_q; R["cv_LRQ"] = cvLRQ
# SVM 网格 + 边界扩展检查
grid = {}
for C in [0.1, 1, 10, 100]:
    for g in [0.01, 0.1, 1, "scale"]:
        grid[f"{C}|{g}"] = cv_eval(lambda: svm(C, g))[0]
ext = {}
for C, g in [(300, 0.1), (1000, 0.1), (100, 0.05), (100, 0.2), (300, 0.05), (1000, 0.03)]:
    ext[f"{C}|{g}"] = cv_eval(lambda: svm(C, g))[0]
R["svm_grid"] = grid; R["svm_ext"] = ext
cvSVM, oofSVM = cv_eval(lambda: svm(100, 0.1)); R["cv_SVM"] = cvSVM
OOF = {"LR": oofLR, "LRQ": oofLRQ, "SVM": oofSVM}

# ---------------- 最终拟合与测试分数 ----------------
fitted = {"LR": lr(1.0).fit(Xtr, ytr), "LRQ": lrq(C_q).fit(Xtr, ytr), "SVM": svm(100, 0.1).fit(Xtr, ytr)}
S = {k: score(m, Xte) for k, m in fitted.items()}
DEF = {"LR": 0.5, "LRQ": 0.5, "SVM": 0.0}

# ---------------- 逻辑回归的极大似然推断（IRLS / Newton） ----------------
Zt = sc.transform(Xtr); A = np.c_[np.ones(len(Zt)), Zt]
beta = np.zeros(A.shape[1]); hist = []
for it in range(50):
    p = 1 / (1 + np.exp(-A @ beta))
    g = A.T @ (p - ytr); H = A.T @ (A * (p * (1 - p))[:, None])
    step = np.linalg.solve(H, g); beta -= step
    nll = -np.sum(ytr * np.log(p) + (1 - ytr) * np.log(1 - p))
    hist.append(dict(it=it + 1, nll=nll, grad=np.linalg.norm(g)))
    if np.linalg.norm(step) < 1e-12: break
p = 1 / (1 + np.exp(-A @ beta)); H = A.T @ (A * (p * (1 - p))[:, None])
cov = np.linalg.inv(H); se = np.sqrt(np.diag(cov)); z = beta / se
nll_full = -np.sum(ytr * np.log(p) + (1 - ytr) * np.log(1 - p))
nll0 = -len(ytr) * (ytr.mean() * np.log(ytr.mean()) + (1 - ytr.mean()) * np.log(1 - ytr.mean()))
sk = fitted["LR"][-1]
R["irls"] = dict(iters=len(hist), hist=hist, nll=nll_full, nll0=nll0, LR_chi2=2 * (nll0 - nll_full),
                 mcfadden=1 - nll_full / nll0, eig_min=np.linalg.eigvalsh(H / len(ytr)).min(),
                 max_diff_sklearn=np.abs(np.r_[sk.intercept_, sk.coef_[0]] - beta).max())
R["coef"] = [dict(name=n, b=b, se=s, z=zz, p=2 * stats.norm.sf(abs(zz)), OR=np.exp(b),
                  lo=np.exp(b - 1.96 * s), hi=np.exp(b + 1.96 * s))
             for n, b, s, zz in zip(["截距"] + F, beta, se, z)]
# 二次 LR 系数（标准化后的二次项，取绝对值最大的若干项）
q = fitted["LRQ"]; names = q[1].get_feature_names_out(F)
cq = q[-1].coef_[0]; order = np.argsort(-np.abs(cq))
R["lrq_top"] = [dict(name=str(names[i]).replace(" ", "×"), w=cq[i]) for i in order[:8]]
R["lrq_nfeat"] = len(names)
# 似然比：线性 vs 二次（无正则化，嵌套模型）
lin_full = make_pipeline(StandardScaler(), LogisticRegression(penalty=None, max_iter=10000)).fit(Xtr, ytr)
q_full = make_pipeline(StandardScaler(), PolynomialFeatures(2, include_bias=False), StandardScaler(),
                       LogisticRegression(penalty=None, max_iter=20000)).fit(Xtr, ytr)
ll_lin = -log_loss(ytr, lin_full.predict_proba(Xtr)[:, 1], normalize=False)
ll_q = -log_loss(ytr, q_full.predict_proba(Xtr)[:, 1], normalize=False)
R["lrt"] = dict(ll_lin=ll_lin, ll_q=ll_q, stat=2 * (ll_q - ll_lin), df=len(names) - len(F),
                p=stats.chi2.sf(2 * (ll_q - ll_lin), len(names) - len(F)),
                aic_lin=-2 * ll_lin + 2 * (len(F) + 1), aic_q=-2 * ll_q + 2 * (len(names) + 1),
                bic_lin=-2 * ll_lin + np.log(len(ytr)) * (len(F) + 1), bic_q=-2 * ll_q + np.log(len(ytr)) * (len(names) + 1))

# ---------------- 混淆矩阵与派生指标 ----------------
def wilson(k, n, zc=1.959964):
    ph = k / n; d = 1 + zc ** 2 / n
    c = (ph + zc ** 2 / (2 * n)) / d; h = zc * np.sqrt(ph * (1 - ph) / n + zc ** 2 / (4 * n * n)) / d
    return c - h, c + h
def metrics(yt, pred):
    tn, fp, fn, tp = confusion_matrix(yt, pred).ravel(); n = tn + fp + fn + tp
    acc = (tp + tn) / n; tpr = tp / (tp + fn); tnr = tn / (tn + fp); ppv = tp / (tp + fp); npv = tn / (tn + fn)
    f1 = 2 * ppv * tpr / (ppv + tpr)
    mcc = (tp * tn - fp * fn) / np.sqrt(float((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn)))
    pe = ((tp + fp) * (tp + fn) + (tn + fn) * (tn + fp)) / n ** 2; kappa = (acc - pe) / (1 - pe)
    return dict(tp=int(tp), fn=int(fn), fp=int(fp), tn=int(tn), acc=acc, tpr=tpr, tnr=tnr, fpr=1 - tnr, ppv=ppv, npv=npv,
                f1=f1, ba=(tpr + tnr) / 2, mcc=mcc, kappa=kappa, tpr_ci=wilson(tp, tp + fn), fpr_ci=wilson(fp, fp + tn),
                acc_ci=wilson(tp + tn, n))
PRED = {k: (S[k] >= DEF[k]).astype(int) for k in MODELS}
R["cm"] = {k: metrics(yte, PRED[k]) for k in MODELS}
def mcnemar(a, b):
    ca, cb = a == yte, b == yte
    n01 = int(np.sum(ca & ~cb)); n10 = int(np.sum(~ca & cb))
    return dict(a_right_b_wrong=n01, a_wrong_b_right=n10,
                p_exact=stats.binomtest(min(n01, n10), n01 + n10, 0.5).pvalue,
                chi2_cc=(abs(n01 - n10) - 1) ** 2 / (n01 + n10))
R["mcnemar"] = {f"{a}-{b}": mcnemar(PRED[a], PRED[b]) for a, b in [("SVM", "LR"), ("LRQ", "LR"), ("SVM", "LRQ")]}
# 先验（流行率）对 PPV 的影响
R["prev"] = {k: {pi: (pi * R["cm"][k]["tpr"]) / (pi * R["cm"][k]["tpr"] + (1 - pi) * R["cm"][k]["fpr"])
                 for pi in [0.5, 0.2, 0.1, 0.05]} for k in MODELS}

# ---------------- AUC：Mann–Whitney、DeLong、pAUC、自助法 ----------------
def mw_auc(yt, s):
    pos, neg = s[yt == 1], s[yt == 0]
    U = stats.mannwhitneyu(pos, neg, alternative="two-sided").statistic
    return U, U / (len(pos) * len(neg))
def delong_cov(yt, scores):
    pos = [s[yt == 1] for s in scores]; neg = [s[yt == 0] for s in scores]
    m, n = len(pos[0]), len(neg[0]); k = len(scores)
    V10 = np.zeros((k, m)); V01 = np.zeros((k, n)); auc = np.zeros(k)
    for r in range(k):
        cmp = (pos[r][:, None] > neg[r][None, :]) + 0.5 * (pos[r][:, None] == neg[r][None, :])
        V10[r] = cmp.mean(1); V01[r] = cmp.mean(0); auc[r] = cmp.mean()
    return auc, np.cov(V10) / m + np.cov(V01) / n
aucs, Sd = delong_cov(yte, [S[k] for k in MODELS])
R["auc"] = {}
for i, k in enumerate(MODELS):
    U, a = mw_auc(yte, S[k]); se_ = np.sqrt(Sd[i, i])
    # logit 变换下的 CI，保证落在 (0,1)
    lg = np.log(a / (1 - a)); se_l = se_ / (a * (1 - a))
    R["auc"][k] = dict(auc=roc_auc_score(yte, S[k]), U=U, auc_mw=a, se=se_,
                       ci=(1 / (1 + np.exp(-(lg - 1.96 * se_l))), 1 / (1 + np.exp(-(lg + 1.96 * se_l)))),
                       pauc_mcclish=roc_auc_score(yte, S[k], max_fpr=0.1))
    fpr, tpr, _ = roc_curve(yte, S[k]); msk = fpr <= 0.1
    xs = np.r_[fpr[msk], 0.1]; ys = np.r_[tpr[msk], np.interp(0.1, fpr, tpr)]
    R["auc"][k]["pauc_raw"] = np.trapezoid(ys, xs)
R["delong"] = {}
for a, b in [("SVM", "LR"), ("LRQ", "LR"), ("SVM", "LRQ")]:
    i, j = MODELS.index(a), MODELS.index(b)
    d = aucs[i] - aucs[j]; v = Sd[i, i] + Sd[j, j] - 2 * Sd[i, j]; zz = d / np.sqrt(v)
    R["delong"][f"{a}-{b}"] = dict(d=d, se=np.sqrt(v), z=zz, p=2 * stats.norm.sf(abs(zz)),
                                   ci=(d - 1.96 * np.sqrt(v), d + 1.96 * np.sqrt(v)),
                                   corr=Sd[i, j] / np.sqrt(Sd[i, i] * Sd[j, j]))
rng = np.random.default_rng(42); B = 2000
ip, ineg = np.where(yte == 1)[0], np.where(yte == 0)[0]
boot = {f"{a}-{b}": dict(auc=[], rec=[]) for a, b in [("SVM", "LR"), ("LRQ", "LR"), ("SVM", "LRQ")]}
for _ in range(B):
    idx = np.r_[rng.choice(ip, len(ip)), rng.choice(ineg, len(ineg))]
    yy = yte[idx]
    au = {k: roc_auc_score(yy, S[k][idx]) for k in MODELS}
    rc = {k: PRED[k][idx][yy == 1].mean() for k in MODELS}
    for key in boot:
        a, b = key.split("-"); boot[key]["auc"].append(au[a] - au[b]); boot[key]["rec"].append(rc[a] - rc[b])
R["boot"] = {key: dict(auc=np.percentile(v["auc"], [2.5, 97.5]), rec=np.percentile(v["rec"], [2.5, 97.5]),
                       auc_sd=np.std(v["auc"], ddof=1)) for key, v in boot.items()}

# ---------------- 阈值：NP 约束、Youden、贝叶斯代价 ----------------
def np_threshold(yt, s, alpha=0.10):
    fpr, tpr, th = roc_curve(yt, s); ok = fpr <= alpha; i = np.where(ok)[0][np.argmax(tpr[ok])]
    return th[i], fpr[i], tpr[i]
def youden(yt, s):
    fpr, tpr, th = roc_curve(yt, s); i = np.argmax(tpr - fpr); return th[i], fpr[i], tpr[i]
R["thr"] = {}
for k in MODELS:
    t, fo, to = np_threshold(ytr, OOF[k]); ty, fy, tyy = youden(ytr, OOF[k])
    R["thr"][k] = dict(np=dict(t=t, oof_fpr=fo, oof_tpr=to, test=metrics(yte, (S[k] >= t).astype(int))),
                       youden=dict(t=ty, oof_fpr=fy, oof_tpr=tyy, test=metrics(yte, (S[k] >= ty).astype(int))))
# 校准与贝叶斯决策（只对输出概率的 LR 系列）
R["calib"] = {}
for k in ["LR", "LRQ"]:
    pr = S[k]; bins = np.linspace(0, 1, 11); ece = 0
    for lo_, hi_ in zip(bins[:-1], bins[1:]):
        m_ = (pr >= lo_) & (pr < hi_ if hi_ < 1 else pr <= hi_)
        if m_.sum(): ece += m_.mean() * abs(pr[m_].mean() - yte[m_].mean())
    R["calib"][k] = dict(brier=brier_score_loss(yte, pr), logloss=log_loss(yte, pr), ece=ece)
R["bayes"] = {}
for k in ["LR", "LRQ"]:
    R["bayes"][k] = {}
    for ratio in [1, 2, 3, 5]:
        t = 1 / (1 + ratio); mm = metrics(yte, (S[k] >= t).astype(int))
        cost = (ratio * mm["fn"] + mm["fp"]) / len(yte)
        R["bayes"][k][ratio] = dict(t=t, tpr=mm["tpr"], fpr=mm["fpr"], fn=mm["fn"], fp=mm["fp"], cost=cost)

# ---------------- 学习曲线 ----------------
LC = {k: [] for k in MODELS}; sizes = []
makers = {"LR": lambda: lr(1.0), "LRQ": lambda: lrq(C_q), "SVM": lambda: svm(100, 0.1)}
inner = [list(StratifiedKFold(5, shuffle=True, random_state=42).split(Xtr[a], ytr[a])) for a, _ in folds]
for step in range(1, 6):
    res = {k: dict(tr=[], va=[]) for k in MODELS}
    for (a, b), parts in zip(folds, inner):
        sub = a[np.concatenate([p_[1] for p_ in parts[:step]])]
        for k in MODELS:
            m = makers[k]().fit(Xtr[sub], ytr[sub])
            res[k]["tr"].append(roc_auc_score(ytr[sub], score(m, Xtr[sub])))
            res[k]["va"].append(roc_auc_score(ytr[b], score(m, Xtr[b])))
    sizes.append(len(sub))
    for k in MODELS:
        LC[k].append(dict(n=len(sub), tr=np.mean(res[k]["tr"]), va=np.mean(res[k]["va"]), sd=np.std(res[k]["va"], ddof=1)))
R["lc"] = LC

# ======================= 图 =======================
def save(fig, name):
    fig.savefig(os.path.join(out, name), bbox_inches="tight", facecolor="white"); plt.close(fig)

# 图A：类条件分布的证据
fig, ax = plt.subplots(1, 2, figsize=(10.5, 4.2))
xs = np.linspace(-4, 4, 300)
for c, lab, col in [(0, "Good", COL["LR"]), (1, "Bad", COL["SVM"])]:
    v = Z[ytr == c, 1]; kde = stats.gaussian_kde(v)
    ax[0].plot(xs, kde(xs), color=col, lw=2, label=f"{lab}（均值 {v.mean():+.2f}，方差 {v.var(ddof=1):.2f}）")
    ax[0].fill_between(xs, kde(xs), color=col, alpha=.12, lw=0)
ax[0].set_title("Weight 的类条件密度：均值相同、方差不同"); ax[0].set_xlabel("标准化 Weight"); ax[0].set_ylabel("核密度估计")
ax[0].legend(frameon=False, fontsize=9.5, loc="upper left")
for c, lab, col, mk in [(0, "Good", COL["LR"], "o"), (1, "Bad", COL["SVM"], "^")]:
    P = Z[ytr == c][:, [0, 6]]
    ax[1].scatter(P[:, 0], P[:, 1], s=7, color=col, alpha=.28, marker=mk, lw=0)
    Sg = np.cov(P.T); ev, V = np.linalg.eigh(Sg); ang = np.degrees(np.arctan2(V[1, 1], V[0, 1]))
    r = np.corrcoef(P.T)[0, 1]
    for s_ in [1, 2]:
        ax[1].add_patch(Ellipse(P.mean(0), 2 * s_ * np.sqrt(ev[1]), 2 * s_ * np.sqrt(ev[0]), angle=ang, fill=False,
                                ec=col, lw=2 if s_ == 1 else 1.2, ls="-" if s_ == 1 else "--"))
    ax[1].plot([], [], color=col, lw=2, label=f"{lab}（相关系数 r = {r:+.2f}）")
ax[1].set_xlim(-4, 4); ax[1].set_ylim(-4, 4); ax[1].set_aspect("equal")
ax[1].set_title("Size–Acidity 联合分布：协方差结构不同"); ax[1].set_xlabel("标准化 Size"); ax[1].set_ylabel("标准化 Acidity")
ax[1].legend(frameon=False, fontsize=9.5, loc="upper left")
fig.tight_layout(); save(fig, "fig_classcond.png")

# 图B：几率比森林图
fig, ax = plt.subplots(figsize=(7.5, 3.8))
cf = R["coef"][1:]; yy = np.arange(len(cf))[::-1]
for yi, c in zip(yy, cf):
    sig = c["p"] < 0.05
    ax.plot([c["lo"], c["hi"]], [yi, yi], color=COL["LR"] if sig else "#9aa3ad", lw=2.2)
    ax.plot(c["OR"], yi, "o", ms=8, color=COL["LR"] if sig else "#9aa3ad", mec="white", mew=1.5)
    ax.text(3.35, yi, f"{c['OR']:.2f} [{c['lo']:.2f}, {c['hi']:.2f}]", va="center", fontsize=9.5, color="#333")
ax.axvline(1, color="#555", lw=1, ls="--"); ax.set_xscale("log")
ax.xaxis.set_minor_locator(matplotlib.ticker.NullLocator()); ax.set_xticks([0.25, 0.5, 1, 2]); ax.set_xticklabels(["0.25", "0.5", "1", "2"]); ax.set_xlim(0.2, 3.2)
ax.set_yticks(yy); ax.set_yticklabels([c["name"] for c in cf])
ax.set_xlabel("几率比 exp(β_j)（特征增加 1 个标准差，对数刻度）"); ax.set_title("线性逻辑回归的几率比与 95% Wald 置信区间")
ax.grid(axis="y", visible=False); fig.tight_layout(); save(fig, "fig_or.png")

# 图C：学习曲线
fig, ax = plt.subplots(figsize=(8, 4.6))
for k in MODELS:
    n_ = [d["n"] for d in LC[k]]; va = np.array([d["va"] for d in LC[k]]); sd = np.array([d["sd"] for d in LC[k]])
    tr_ = [d["tr"] for d in LC[k]]
    ax.plot(n_, va, LS[k], color=COL[k], lw=2.2, marker="o", ms=6, label=f"{NAME[k]} 验证")
    ax.fill_between(n_, va - sd, va + sd, color=COL[k], alpha=.13, lw=0)
    ax.plot(n_, tr_, ":", color=COL[k], lw=1.6, marker="s", ms=4, label=f"{NAME[k]} 训练")
ax.set_xlabel("每折拟合样本量"); ax.set_ylabel("平均 AUC"); ax.set_xticks(sizes)
ax.set_title("固定超参数下的学习曲线（阴影：验证 AUC ± 1 折间标准差）")
ax.legend(frameon=False, ncol=3, fontsize=9, loc="lower right"); ax.set_ylim(0.78, 1.01)
fig.tight_layout(); save(fig, "fig_lc.png")

# 图D：混淆矩阵
fig, axs = plt.subplots(1, 3, figsize=(13, 4.3))
for ax, k in zip(axs, MODELS):
    c = R["cm"][k]; Mx = np.array([[c["tn"], c["fp"]], [c["fn"], c["tp"]]])
    ax.imshow(Mx, cmap="Blues", vmin=0, vmax=420); ax.grid(False)
    for i in range(2):
        for j in range(2):
            lab = [["TN", "FP"], ["FN", "TP"]][i][j]
            ax.text(j, i, f"{lab}\n{Mx[i, j]}", ha="center", va="center", fontsize=15,
                    color="white" if Mx[i, j] > 250 else "#1a2533")
    ax.set_xticks([0, 1]); ax.set_xticklabels(["Good", "Bad"]); ax.set_yticks([0, 1]); ax.set_yticklabels(["Good", "Bad"])
    ax.set_xlabel("预测类别"); ax.set_ylabel("真实类别")
    ax.set_title(f"{NAME[k]}（阈值 {DEF[k]:.2f}）\nRecall {c['tpr']:.2%} · Precision {c['ppv']:.2%}", fontsize=11.5)
    for s_ in ax.spines.values(): s_.set_visible(False)
fig.tight_layout(); save(fig, "fig_cm.png")

# 图E：ROC 全图 与 图F：低误报区间
def roc_plot(ax, zoom=False):
    for k in MODELS:
        fpr, tpr, _ = roc_curve(yte, S[k])
        ax.plot(fpr, tpr, LS[k], color=COL[k], lw=2.4, label=f"{NAME[k]}（AUC = {R['auc'][k]['auc']:.4f}）")
        c = R["cm"][k]; ax.plot(c["fpr"], c["tpr"], "o", color=COL[k], ms=9, mec="white", mew=1.5, zorder=5)
        t = R["thr"][k]["np"]["test"]; ax.plot(t["fpr"], t["tpr"], "X", color=COL[k], ms=10, mec="white", mew=1, zorder=6)
    if zoom:
        ax.axvline(0.10, color="#555", lw=1, ls="--"); ax.text(0.101, 0.03 + 0.92, " FPR = 10% 约束", fontsize=9.5, color="#555")
        ax.set_xlim(0, 0.15); ax.set_ylim(0, 1.0)
    else:
        ax.plot([0, 1], [0, 1], "--", color="#8a94a0", lw=1.2, label="随机排序参考线"); ax.set_xlim(0, 1); ax.set_ylim(0, 1.01)
    ax.plot([], [], "o", color="#555", label="默认阈值"); ax.plot([], [], "X", color="#555", label="NP 约束选定阈值（折外）")
    ax.set_xlabel("好果误报率 FPR"); ax.set_ylabel("坏果召回率 TPR"); ax.legend(frameon=False, loc="lower right", fontsize=9.5)
fig, ax = plt.subplots(figsize=(7.6, 6)); roc_plot(ax); ax.set_title("独立测试集 ROC 曲线"); fig.tight_layout(); save(fig, "fig_roc.png")
fig, ax = plt.subplots(figsize=(8, 4.8)); roc_plot(ax, True); ax.set_title("测试集 ROC 的低误报区间（FPR ≤ 15%）")
fig.tight_layout(); save(fig, "fig_roc_zoom.png")

# 图G：成对差值的置信区间（DeLong 与自助法）
fig, axs = plt.subplots(1, 2, figsize=(11, 3.6))
pairs = ["SVM-LR", "LRQ-LR", "SVM-LRQ"]; lab = {"SVM-LR": "RBF-SVM − 线性LR", "LRQ-LR": "二次LR − 线性LR", "SVM-LRQ": "RBF-SVM − 二次LR"}
yy = np.arange(3)[::-1]
for yi, key in zip(yy, pairs):
    d = R["delong"][key]; b_ = R["boot"][key]["auc"]
    axs[0].plot(d["ci"], [yi + .12] * 2, color=COL["LR"], lw=2.4); axs[0].plot(d["d"], yi + .12, "o", color=COL["LR"], ms=7)
    axs[0].plot(b_, [yi - .12] * 2, color=COL["SVM"], lw=2.4); axs[0].plot(d["d"], yi - .12, "s", color=COL["SVM"], ms=6)
    r_ = R["boot"][key]["rec"]; dr = R["cm"][key.split("-")[0]]["tpr"] - R["cm"][key.split("-")[1]]["tpr"]
    axs[1].plot(np.array(r_) * 100, [yi] * 2, color=COL["SVM"], lw=2.4); axs[1].plot(dr * 100, yi, "s", color=COL["SVM"], ms=6)
for ax in axs:
    ax.axvline(0, color="#555", lw=1, ls="--"); ax.set_yticks(yy); ax.set_yticklabels([lab[k] for k in pairs]); ax.grid(axis="y", visible=False)
axs[0].plot([], [], "-o", color=COL["LR"], label="DeLong 95% CI"); axs[0].plot([], [], "-s", color=COL["SVM"], label="分层配对自助法 95% CI")
axs[0].legend(frameon=False, fontsize=9, loc="lower right"); axs[0].set_title("测试 AUC 之差"); axs[0].set_xlabel("ΔAUC")
axs[1].set_title("默认阈值下坏果召回率之差（自助法）"); axs[1].set_xlabel("ΔRecall（百分点）")
fig.tight_layout(); save(fig, "fig_diff.png")

# 图H：二次 LR 的阈值—代价关系
k = "LRQ"; pr = S[k]; ts = np.linspace(0.02, 0.98, 193)
tpr_t = [(pr[yte == 1] >= t).mean() for t in ts]; fpr_t = [(pr[yte == 0] >= t).mean() for t in ts]
fig, axs = plt.subplots(1, 2, figsize=(11, 4))
axs[0].plot(ts, tpr_t, color=COL["SVM"], lw=2.2, label="坏果召回率 TPR(t)")
axs[0].plot(ts, fpr_t, "--", color=COL["LR"], lw=2.2, label="好果误报率 FPR(t)")
axs[0].set_xlabel("概率阈值 t"); axs[0].set_ylabel("比例"); axs[0].set_title("二次逻辑回归：阈值与两类错误率")
axs[0].legend(frameon=False, fontsize=9.5)
for ratio, ls_ in zip([1, 3, 5], ["-", "--", ":"]):
    cost = [(ratio * (pr[yte == 1] < t).sum() + (pr[yte == 0] >= t).sum()) / len(yte) for t in ts]
    line, = axs[1].plot(ts, cost, ls_, color=COL["LRQ"], lw=2.2, label=f"c_FN : c_FP = {ratio} : 1")
    axs[1].axvline(1 / (1 + ratio), color=COL["LRQ"], lw=1, ls=ls_, alpha=.6)
    axs[0].axvline(1 / (1 + ratio), color="#888", lw=.9, ls=ls_)
axs[1].set_xlabel("概率阈值 t（竖线为贝叶斯阈值 1/(1+k)）"); axs[1].set_ylabel("测试集平均错分代价")
axs[1].set_title("不同代价比下的经验风险"); axs[1].legend(frameon=False, fontsize=9.5)
fig.tight_layout(); save(fig, "fig_cost.png")

def conv(o):
    if isinstance(o, dict): return {str(k): conv(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, np.ndarray)): return [conv(v) for v in o]
    if isinstance(o, (np.floating, np.integer)): return o.item()
    return o
json.dump(conv(R), open(os.path.join(out, "results.json"), "w", encoding="utf8"), ensure_ascii=False, indent=1)
print("done")

# ---- 追加：热力图、训练/验证差距、流程图 ----
Cs, Gs = [0.1, 1, 10, 100], [0.01, 0.1, 1, "scale"]
Hm = np.array([[grid[f"{c}|{g}"]["va"] for g in Gs] for c in Cs])
fig, ax = plt.subplots(figsize=(7.2, 4.8)); ax.grid(False)
im = ax.imshow(Hm, cmap="Blues", vmin=0.83, vmax=0.975, aspect="auto")
for i in range(4):
    for j in range(4):
        sd_ = grid[f"{Cs[i]}|{Gs[j]}"]["sd"]
        ax.text(j, i, f"{Hm[i, j]:.4f}\n±{sd_:.4f}", ha="center", va="center", fontsize=10,
                color="white" if Hm[i, j] > 0.93 else "#1a2533")
bi, bj = np.unravel_index(Hm.argmax(), Hm.shape)
ax.add_patch(plt.Rectangle((bj - .48, bi - .48), .96, .96, fill=False, ec="#e0a020", lw=3))
ax.set_xticks(range(4)); ax.set_xticklabels([str(g) for g in Gs]); ax.set_yticks(range(4)); ax.set_yticklabels([str(c) for c in Cs])
ax.set_xlabel("核参数 γ"); ax.set_ylabel("惩罚系数 C"); ax.set_title("RBF-SVM 五折平均验证 AUC（± 折间样本标准差）")
cb = fig.colorbar(im, ax=ax); cb.set_label("平均验证 AUC"); cb.outline.set_visible(False)
for s_ in ax.spines.values(): s_.set_visible(False)
fig.tight_layout(); save(fig, "fig_heat.png")

Cg = [0.1, 1, 10, 100, 300, 1000]
rows = [grid.get(f"{c}|0.1") or ext[f"{c}|0.1"] for c in Cg]
fig, ax = plt.subplots(figsize=(8, 4.3))
ax.plot(Cg, [r["tr"] for r in rows], "-s", color=COL["SVM"], lw=2, ms=6, label="训练折平均 AUC")
ax.errorbar(Cg, [r["va"] for r in rows], yerr=[r["sd"] for r in rows], fmt="-o", color=COL["LR"], lw=2, ms=6, capsize=4,
            label="验证折平均 AUC ± 样本标准差")
ax.axvline(100, color="#8a94a0", ls="--", lw=1.2); ax.text(92, 0.922, "选定 C = 100", color="#555", fontsize=10, ha="right")
ax.axvspan(150, 1500, color="#888", alpha=.08, lw=0); ax.text(390, 0.922, "扩展检查区", ha="center", color="#555", fontsize=10)
ax.set_xscale("log"); ax.set_xticks(Cg); ax.set_xticklabels([str(c) for c in Cg]); ax.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())
ax.set_xlim(0.07, 1500); ax.set_xlabel("惩罚系数 C（对数刻度）"); ax.set_ylabel("AUC"); ax.set_title("固定 γ = 0.1 时的训练与验证 AUC")
ax.legend(frameon=False, loc="upper left", fontsize=9.5); fig.tight_layout(); save(fig, "fig_gap.png")

from matplotlib.patches import FancyBboxPatch
fig, ax = plt.subplots(figsize=(11, 3.6)); ax.axis("off"); ax.set_xlim(0, 11); ax.set_ylim(0, 3.6)
def box(x, y, t, w=1.7, h=0.75):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0.04,rounding_size=0.1", fc="#eef3fa", ec="#9db5d3", lw=1.2))
    ax.text(x, y, t, ha="center", va="center", fontsize=11)
def arr(a, b): ax.annotate("", b, a, arrowprops=dict(arrowstyle="-|>", color="#4a6580", lw=1.6))
box(0.95, 1.8, "全量数据\n4,000 条", w=1.3); box(3.1, 2.75, "分层训练集\n3,200 条", w=1.5); box(3.1, 0.85, "独立测试集\n800 条", w=1.5)
box(5.75, 2.75, "五折分层交叉验证\n选超参数 / 折外分数", w=2.3); box(8.6, 2.75, "固定超参数与阈值\n在完整训练集重拟合", w=2.4)
box(8.6, 0.85, "同一测试集评价三种模型\n混淆矩阵 · ROC · DeLong", w=2.8)
arr((1.62, 2.0), (2.33, 2.6)); arr((1.62, 1.6), (2.33, 1.0)); arr((3.87, 2.75), (4.58, 2.75)); arr((6.92, 2.75), (7.38, 2.75))
arr((8.6, 2.36), (8.6, 1.25)); arr((3.87, 0.85), (7.18, 0.85))
ax.text(5.75, 2.05, "标准化器只在每轮训练折上拟合", ha="center", fontsize=9.5, color="#4a6580")
ax.text(5.52, 1.02, "选参与定阈值前测试集不参与计算", ha="center", fontsize=9.5, color="#4a6580")
save(fig, "fig_flow.png")
print("extra figs done")
