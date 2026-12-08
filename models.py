"""Custom explainable and hybrid URL classifiers shared by training and inference."""

import numpy as np
from scipy.sparse import csr_matrix, hstack
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from feature_extraction import FEATURE_NAMES, extract_features, strip_scheme_for_ngram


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
