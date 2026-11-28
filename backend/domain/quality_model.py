"""Rank archival scan features by mutual information and train a naive Bayes model."""
from collections import defaultdict
import hashlib
import json

import numpy as np
from sklearn.feature_selection import mutual_info_classif
from sklearn.metrics import balanced_accuracy_score
from sklearn.model_selection import GroupKFold
from sklearn.naive_bayes import GaussianNB

from core.errors import DomainError
from domain.measurements import DISCRETE_FEATURES, FEATURE_NAMES, encode

CUTOFF = 0.72
MIN_VALIDATION = 0.75
SELECTED = 4
RANDOM_SEED = 27
MIN_PORTFOLIO_CARDS = 8


def fit(inputs, targets):
    scores = mutual_info_classif(inputs, targets, discrete_features=DISCRETE_FEATURES,
                                 random_state=RANDOM_SEED, n_neighbors=3)
    chosen = sorted(range(len(scores)), key=lambda idx: (-scores[idx], idx))[:SELECTED]
    return GaussianNB().fit(inputs[:, chosen], targets), chosen, scores


def _folds(inputs, accepted, groups):
    folds = []
    for train, test in GroupKFold(n_splits=3).split(inputs, accepted, groups):
        fitted, chosen, _ = fit(inputs[train], accepted[train])
        accuracy = balanced_accuracy_score(accepted[test], fitted.predict(inputs[test][:, chosen]))
        folds.append({"left_out": sorted({groups[index] for index in test}),
                      "balanced_accuracy": float(accuracy)})
    return folds


def _usable(archive):
    by_portfolio = defaultdict(list)
    for record in archive:
        by_portfolio[record["archive_portfolio"]].append(record)
    complete = {name for name, rows in by_portfolio.items()
                if len(rows) >= MIN_PORTFOLIO_CARDS and {row["accepted"] for row in rows} == {False, True}}
    if len(complete) < 3:
        raise DomainError(409, "At least three mixed-label archive portfolios are needed")
    return [record for record in archive if record["archive_portfolio"] in complete]


def _digest(usable):
    return hashlib.sha256(json.dumps(
        [(row["benchmark_code"], row["archive_portfolio"], encode(row), row["accepted"]) for row in usable],
        separators=(",", ":"),
    ).encode()).hexdigest()


def validate(archive):
    """Score every held-out fold separately; release needs all of them at the bar."""
    usable = _usable(archive)
    inputs = np.array([encode(row) for row in usable])
    accepted = np.array([row["accepted"] for row in usable])
    groups = [row["archive_portfolio"] for row in usable]
    folds = _folds(inputs, accepted, groups)
    minimum = min(fold["balanced_accuracy"] for fold in folds)
    return folds, {
        "balanced_accuracy": round(float(np.mean([fold["balanced_accuracy"] for fold in folds])), 5),
        "minimum_fold_accuracy": round(float(minimum), 5),
        "folds_validated": all(fold["balanced_accuracy"] >= MIN_VALIDATION for fold in folds),
        "validation_threshold": MIN_VALIDATION,
        "cards": len(usable),
        "reference_sha256": _digest(usable),
    }


def run_model(archive, pair):
    usable = _usable(archive)
    inputs = np.array([encode(row) for row in usable])
    accepted = np.array([row["accepted"] for row in usable])
    groups = [row["archive_portfolio"] for row in usable]
    folds = _folds(inputs, accepted, groups)
    minimum = min(fold["balanced_accuracy"] for fold in folds)

    fitted, chosen, scores = fit(inputs, accepted)
    scores_by_side = {}
    for row in pair:
        vector = np.array(encode(row))
        scores_by_side[row["side"]] = round(float(fitted.predict_proba(vector[chosen][None, :])[0, 1]), 5)

    provenance = {
        "features": [{"metric": FEATURE_NAMES[idx], "mutual_information": round(float(scores[idx]), 6)}
                     for idx in chosen],
        "validation": folds,
        "balanced_accuracy": round(float(np.mean([fold["balanced_accuracy"] for fold in folds])), 5),
        "minimum_fold_accuracy": round(float(minimum), 5),
        "folds_validated": all(fold["balanced_accuracy"] >= MIN_VALIDATION for fold in folds),
        "cards": len(usable),
        "reference_sha256": _digest(usable),
        "probability_threshold": CUTOFF,
        "validation_threshold": MIN_VALIDATION,
    }
    return scores_by_side, provenance
