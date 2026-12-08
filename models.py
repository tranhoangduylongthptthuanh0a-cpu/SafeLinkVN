"""Custom explainable and hybrid URL classifiers shared by training and inference."""

import numpy as np
from scipy.sparse import csr_matrix, hstack
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from feature_extraction import FEATURE_LABELS_VI, FEATURE_NAMES, extract_features, strip_scheme_for_ngram


class RuleBasedURLClassifier(BaseEstimator, ClassifierMixin):
    """Transparent heuristic baseline summing explicit structural and VN indicators."""

    def __init__(self, feature_names: list[str] | None = None, threshold: float = 2.0):
        self.feature_names = feature_names or FEATURE_NAMES
        self.threshold = threshold

    def fit(self, X, y):
        self.classes_ = np.array([0, 1])
        self._idx = {name: i for i, name in enumerate(self.feature_names)}
        return self

    def _row_score(self, row) -> float:
        idx = self._idx
        score = 0.0
        if row[idx["host_is_ip"]] > 0:
            score += 2.0
        if row[idx["has_punycode"]] > 0:
            score += 1.5
        if row[idx["has_unusual_port"]] > 0:
            score += 1.0
        if row[idx["uses_shortener"]] > 0:
            score += 1.0
        if row[idx["at_sign_count"]] > 0:
            score += 1.5
        if row[idx["has_suspicious_word"]] > 0:
            score += 1.0
        if row[idx["uses_https"]] == 0:
            score += 0.5
        if row[idx["subdomain_count"]] >= 3:
            score += 1.0
        if "brand_in_host_wrong_domain" in idx and row[idx["brand_in_host_wrong_domain"]] > 0:
            score += 2.0
        if "brand_in_path_with_action" in idx and row[idx["brand_in_path_with_action"]] > 0:
            score += 1.5
        if "fake_gov_edu_pattern" in idx and row[idx["fake_gov_edu_pattern"]] > 0:
            score += 2.0
        if "has_vn_suspicious_word" in idx and row[idx["has_vn_suspicious_word"]] > 0:
            score += 1.5
        if "brand_typosquat_similarity" in idx and row[idx["brand_typosquat_similarity"]] >= 0.75:
            score += 1.5
        return score

    def predict_proba(self, X):
        probs = []
        for row in X:
            raw = self._row_score(row)
            p1 = min(1.0, max(0.0, raw / 5.0))
            probs.append([1.0 - p1, p1])
        return np.asarray(probs, dtype=float)

    def predict(self, X):
        probs = self.predict_proba(X)[:, 1]
        cutoff = min(1.0, self.threshold / 5.0)
        return (probs >= cutoff).astype(int)


class CharNgramURLClassifier(BaseEstimator, ClassifierMixin):
    """Scheme-invariant character n-gram TF-IDF + Logistic Regression classifier."""

    def __init__(self, ngram_range: tuple[int, int] = (3, 5), max_features: int = 3000):
        self.ngram_range = ngram_range
        self.max_features = max_features

    def fit(self, urls, y):
        self.classes_ = np.array([0, 1])
        texts = [strip_scheme_for_ngram(u) for u in urls]
        self.vectorizer_ = TfidfVectorizer(
            analyzer="char_wb",
            ngram_range=self.ngram_range,
            max_features=self.max_features,
            sublinear_tf=True,
        )
        X_char = self.vectorizer_.fit_transform(texts)
        self.clf_ = LogisticRegression(
            max_iter=1000, class_weight="balanced", random_state=42
        )
        self.clf_.fit(X_char, y)
        return self

    def predict_proba(self, urls):
        texts = [strip_scheme_for_ngram(u) for u in urls]
        X_char = self.vectorizer_.transform(texts)
        return self.clf_.predict_proba(X_char)

    def predict(self, urls):
        return (self.predict_proba(urls)[:, 1] >= 0.5).astype(int)


class HybridURLClassifier(BaseEstimator, ClassifierMixin):
    """Combines 24 VN-lexical numeric features with scheme-invariant Char N-gram TF-IDF."""

    def __init__(
        self,
        feature_names: list[str] | None = None,
        ngram_range: tuple[int, int] = (3, 5),
        max_features: int = 3000,
    ):
        self.feature_names = feature_names or FEATURE_NAMES
        self.ngram_range = ngram_range
        self.max_features = max_features

    def _to_numeric_matrix(self, urls, X_num=None) -> np.ndarray:
        if X_num is not None:
            return np.asarray(X_num, dtype=float)
        rows = []
        for u in urls:
            feats = extract_features(u)
            rows.append([feats[name] for name in self.feature_names])
        return np.asarray(rows, dtype=float)

    def fit(self, urls, y, X_num=None):
        self.classes_ = np.array([0, 1])
        X_numeric = self._to_numeric_matrix(urls, X_num=X_num)
        self.scaler_ = StandardScaler()
        X_scaled = csr_matrix(self.scaler_.fit_transform(X_numeric))

        texts = [strip_scheme_for_ngram(u) for u in urls]
        self.vectorizer_ = TfidfVectorizer(
            analyzer="char_wb",
            ngram_range=self.ngram_range,
            max_features=self.max_features,
            sublinear_tf=True,
        )
        X_char = self.vectorizer_.fit_transform(texts)
        self._num_dim = X_numeric.shape[1]

        X_combined = hstack([X_scaled, X_char], format="csr")
        self.clf_ = LogisticRegression(
            max_iter=1000, class_weight="balanced", random_state=42
        )
        self.clf_.fit(X_combined, y)
        return self

    def predict_proba(self, urls, X_num=None):
        X_numeric = self._to_numeric_matrix(urls, X_num=X_num)
        X_scaled = csr_matrix(self.scaler_.transform(X_numeric))
        texts = [strip_scheme_for_ngram(u) for u in urls]
        X_char = self.vectorizer_.transform(texts)
        X_combined = hstack([X_scaled, X_char], format="csr")
        return self.clf_.predict_proba(X_combined)

    def predict(self, urls, X_num=None):
        return (self.predict_proba(urls, X_num=X_num)[:, 1] >= 0.5).astype(int)

    def explain_suspicious_ngrams(self, url: str, top_k: int = 5) -> list[dict[str, object]]:
        """Return top positive phishing-contributing char n-grams present in the URL."""
        text = strip_scheme_for_ngram(url)
        vec_row = self.vectorizer_.transform([text])
        vocab_inv = {idx: tok for tok, idx in self.vectorizer_.vocabulary_.items()}
        char_coefs = self.clf_.coef_[0][self._num_dim :]

        candidates: dict[str, float] = {}
        for col_idx, val in zip(vec_row.indices, vec_row.data):
            contrib = float(val * char_coefs[col_idx])
            if contrib <= 0:
                continue
            cleaned = vocab_inv[col_idx].strip()
            if len(cleaned) < 3:
                continue
            if cleaned not in candidates or contrib > candidates[cleaned]:
                candidates[cleaned] = contrib

        ranked = sorted(candidates.items(), key=lambda kv: -kv[1])[:top_k]
        return [{"ngram": k, "contribution": round(v, 4)} for k, v in ranked]

    def explain_zero_blackbox(self, url: str, X_num=None, top_k: int = 8) -> dict[str, object]:
        """Exact additive logit decomposition across all 24 features and Char N-grams."""
        X_numeric = self._to_numeric_matrix([url], X_num=X_num)
        x_raw = X_numeric[0]
        means = self.scaler_.mean_
        scales = self.scaler_.scale_
        z_num = (x_raw - means) / np.where(scales == 0, 1.0, scales)

        coefs = self.clf_.coef_[0]
        w_num = coefs[: self._num_dim]
        c_num = z_num * w_num

        text = strip_scheme_for_ngram(url)
        vec_row = self.vectorizer_.transform([text])
        vocab_inv = {idx: tok for tok, idx in self.vectorizer_.vocabulary_.items()}
        w_char = coefs[self._num_dim :]

        char_total = 0.0
        ngram_contribs: dict[str, float] = {}
        for col_idx, val in zip(vec_row.indices, vec_row.data):
            contrib = float(val * w_char[col_idx])
            char_total += contrib
            cleaned = vocab_inv[col_idx].strip()
            if len(cleaned) < 3:
                continue
            if cleaned not in ngram_contribs or abs(contrib) > abs(ngram_contribs[cleaned]):
                ngram_contribs[cleaned] = contrib

        intercept = float(self.clf_.intercept_[0])
        numeric_total = float(np.sum(c_num))
        total_logit = intercept + numeric_total + char_total
        reconstructed_prob = float(1.0 / (1.0 + np.exp(-np.clip(total_logit, -50.0, 50.0))))

        pos_idx = list(self.classes_).index(1) if 1 in self.classes_ else 0
        model_prob = float(self.predict_proba([url], X_num=X_numeric)[0, pos_idx])
        verification_error = abs(reconstructed_prob - model_prob)

        all_numeric: list[dict[str, object]] = []
        risk_pool: list[dict[str, object]] = []
        safe_pool: list[dict[str, object]] = []

        for i, fname in enumerate(self.feature_names):
            label_vi = FEATURE_LABELS_VI.get(fname, fname)
            contrib_val = float(c_num[i])
            entry = {
                "feature": fname,
                "label_vi": label_vi,
                "value": round(float(x_raw[i]), 4),
                "train_mean": round(float(means[i]), 4),
                "train_std": round(float(scales[i]), 4),
                "z_score": round(float(z_num[i]), 4),
                "weight": round(float(w_num[i]), 4),
                "contribution": round(contrib_val, 4),
            }
            all_numeric.append(entry)
            factor = {
                "kind": "feature",
                "name": fname,
                "label": label_vi,
                "detail": f"x={entry['value']:g} (TB={entry['train_mean']:g}, z={entry['z_score']:+.2f}, w={entry['weight']:+.2f})",
                "contribution": round(contrib_val, 4),
            }
            if contrib_val > 0:
                risk_pool.append(factor)
            elif contrib_val < 0:
                safe_pool.append(factor)

        safe_ngrams_list = sorted(
            ((k, v) for k, v in ngram_contribs.items() if v < 0),
            key=lambda kv: kv[1],
        )[:5]
        safe_ngrams = [{"ngram": k, "contribution": round(float(v), 4)} for k, v in safe_ngrams_list]

        for gram, g_val in ngram_contribs.items():
            factor = {
                "kind": "ngram",
                "name": gram,
                "label": f'Cụm ký tự "{gram}"',
                "detail": "TF-IDF N-gram",
                "contribution": round(float(g_val), 4),
            }
            if g_val > 0:
                risk_pool.append(factor)
            elif g_val < 0:
                safe_pool.append(factor)

        all_numeric.sort(key=lambda item: -abs(float(item["contribution"])))
        top_risk_factors = sorted(risk_pool, key=lambda item: -float(item["contribution"]))[:top_k]
        top_safe_factors = sorted(safe_pool, key=lambda item: float(item["contribution"]))[:top_k]

        return {
            "summary": {
                "intercept": round(intercept, 6),
                "numeric_total": round(numeric_total, 6),
                "char_ngram_total": round(char_total, 6),
                "total_logit": round(total_logit, 6),
                "reconstructed_prob": round(reconstructed_prob, 6),
                "model_prob": round(model_prob, 6),
                "verification_error": verification_error,
                "active_ngram_count": int(vec_row.nnz),
            },
            "all_numeric_contributions": all_numeric,
            "safe_ngrams": safe_ngrams,
            "top_risk_factors": top_risk_factors,
            "top_safe_factors": top_safe_factors,
        }
