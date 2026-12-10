"""Clustering model training, evaluation, selection, persistence and registry."""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

import joblib
import numpy as np
import pandas as pd
from sklearn.cluster import (
    AgglomerativeClustering,
    DBSCAN,
    KMeans,
    MiniBatchKMeans,
)
from sklearn.decomposition import PCA
from sklearn.mixture import GaussianMixture
from sklearn.metrics import (
    adjusted_rand_score,
    calinski_harabasz_score,
    davies_bouldin_score,
    silhouette_score,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import CustomerPrediction, Dataset, ModelVersion, SegmentLabel
from . import datasets, features as feature_service, segments
from .features import DEFAULT_FEATURES, available_features, build_customer_features
from .preprocessing import FeaturePreprocessor, feature_bounds, fit_ood_detector, ood_flags
from .utils import jsonable

logger = logging.getLogger(__name__)


class ModelError(RuntimeError):
    pass


def _progress(callback: Callable[[int, str], None] | None, pct: int, message: str) -> None:
    if callback:
        callback(pct, message)


def _make_estimator(algorithm: str, k: int, seed: int, n: int):
    if algorithm == "kmeans":
        return KMeans(n_clusters=k, n_init=10, random_state=seed)
    if algorithm == "minibatch_kmeans":
        return MiniBatchKMeans(
            n_clusters=k, n_init=3, batch_size=min(1024, max(64, n // 20)), random_state=seed
        )
    if algorithm == "agglomerative":
        return AgglomerativeClustering(n_clusters=k, metric="euclidean", linkage="ward")
    if algorithm == "gmm":
        return GaussianMixture(n_components=k, covariance_type="full", n_init=3, random_state=seed)
    raise ModelError(f"Unsupported algorithm: {algorithm}")


def _evaluate(estimator, sample: np.ndarray, seed: int) -> dict[str, Any]:
    labels = estimator.fit_predict(sample)
    valid = labels >= 0
    count = int(valid.sum())
    distinct = int(len(np.unique(labels[valid])))
    result: dict[str, Any] = {
        "clusters": distinct,
        "noise_share": float(1 - valid.mean()),
        "min_cluster_share": 0.0,
        "silhouette": None,
        "davies_bouldin": None,
        "calinski_harabasz": None,
        "stability": 1.0 if not hasattr(estimator, "random_state") else None,
    }
    if distinct < 2 or count < distinct + 1:
        return result
    sizes = np.bincount(labels[valid], minlength=int(labels.max()) + 1)
    sizes = sizes[sizes > 0]
    result["min_cluster_share"] = float(sizes.min() / count)
    try:
        result["silhouette"] = float(silhouette_score(sample[valid], labels[valid], sample_size=min(3000, count), random_state=seed))
    except Exception:
        pass
    try:
        result["davies_bouldin"] = float(davies_bouldin_score(sample[valid], labels[valid]))
    except Exception:
        pass
    try:
        result["calinski_harabasz"] = float(calinski_harabasz_score(sample[valid], labels[valid]))
    except Exception:
        pass
    if hasattr(estimator, "random_state"):
        try:
            params = estimator.get_params()
            second = _make_estimator(
                "minibatch_kmeans" if isinstance(estimator, MiniBatchKMeans) else "kmeans",
                int(params["n_clusters"]), seed + 101, count,
            )
            labels2 = second.fit_predict(sample)
            result["stability"] = float(adjusted_rand_score(labels[valid], labels2[valid]))
        except Exception:
            result["stability"] = 0.0
    return result


def _normalise(values: list[float | None], higher_is_better: bool = True) -> list[float]:
    valid = [value for value in values if value is not None and np.isfinite(value)]
    if not valid:
        return [0.5] * len(values)
    low, high = min(valid), max(valid)
    result: list[float] = []
    for value in values:
        if value is None or not np.isfinite(value) or high == low:
            result.append(0.5)
            continue
        score = (value - low) / (high - low)
        result.append(score if higher_is_better else 1 - score)
    return result


def train_model(
    db: Session,
    params: dict[str, Any],
    callback: Callable[[int, str], None] | None = None,
) -> dict[str, Any]:
    """Train, compare and persist the best clustering candidate."""
    started = time.perf_counter()
    dataset_id = params.get("dataset_id")
    row = db.get(Dataset, dataset_id) if dataset_id else datasets.get_active_dataset(db)
    if row is None or row.status != "ready":
        raise ModelError("No cleaned dataset is available for training.")

    caps = datasets.dataset_capabilities(row)
    frame = datasets.load_cleaned(row.id)
    reference = params.get("reference_date")
    customer_features, meta = build_customer_features(frame, caps, reference_date=reference)
    allowed = available_features(caps)
    requested = params.get("features") or [name for name in DEFAULT_FEATURES if name in allowed]
    chosen = [name for name in requested if name in allowed and name in customer_features.columns]
    if len(chosen) < 2:
        raise ModelError("At least two supported features are required for clustering.")
    X = customer_features[chosen].astype(float)
    if len(X) < 10:
        raise ModelError(f"Only {len(X)} customers are available; at least 10 are required for meaningful clustering.")

    seed = int(settings.random_state)
    k_min = max(2, min(int(params.get("k_min", 2)), len(X) // 5 or 2))
    k_max = min(int(params.get("k_max", 10)), max(k_min, len(X) // 3))
    max_samples = int(params.get("max_samples", 5000))
    sample_n = min(len(X), max(1000, max_samples))
    sample = X.sample(n=sample_n, random_state=seed).to_numpy()
    preprocessor = FeaturePreprocessor(chosen).fit(X)
    scaled_sample = preprocessor.transform(pd.DataFrame(sample, columns=chosen))

    algorithms = [a for a in params.get("algorithms", ["kmeans", "minibatch_kmeans", "agglomerative", "gmm"]) if a in {"kmeans", "minibatch_kmeans", "agglomerative", "dbscan", "gmm"}]
    if not algorithms:
        algorithms = ["kmeans"]

    candidates: list[dict[str, Any]] = []
    total = len(algorithms) * (k_max - k_min + 1)
    step = 0
    _progress(callback, 5, f"Preparing {len(X):,} customers and {len(chosen)} features")
    for algorithm in algorithms:
        for k in range(k_min, k_max + 1):
            step += 1
            try:
                if algorithm == "dbscan":
                    from sklearn.neighbors import NearestNeighbors

                    neighbours = NearestNeighbors(n_neighbors=min(8, sample_n)).fit(scaled_sample)
                    distances, _ = neighbours.kneighbors(scaled_sample)
                    eps = float(np.percentile(distances[:, -1], 70))
                    estimator: Any = DBSCAN(eps=max(eps, 0.1), min_samples=5)
                else:
                    estimator = _make_estimator(algorithm, k, seed, sample_n)
                metrics = _evaluate(estimator, scaled_sample, seed)
                if metrics["clusters"] < 2 or metrics["noise_share"] > 0.2:
                    continue
                candidates.append({
                    "algorithm": algorithm, "k": k, "params": estimator.get_params(deep=False),
                    "metrics": metrics,
                })
            except Exception as exc:  # a candidate failing must not abort the search
                logger.debug("Candidate %s k=%s failed: %s", algorithm, k, exc)
            _progress(callback, 5 + int(55 * step / max(1, total)), f"Evaluated {algorithm} with k={k}")

    if not candidates:
        raise ModelError("No candidate model produced a usable clustering. Try different features or k range.")

    sil = _normalise([c["metrics"]["silhouette"] for c in candidates], True)
    db_norm = _normalise([c["metrics"]["davies_bouldin"] for c in candidates], False)
    ch = _normalise([c["metrics"]["calinski_harabasz"] for c in candidates], True)
    stab = _normalise([c["metrics"]["stability"] for c in candidates], True)
    for index, candidate in enumerate(candidates):
        penalty = 0.25 if candidate["metrics"]["min_cluster_share"] < 0.02 else 0.0
        candidate["score"] = round(
            0.40 * sil[index] + 0.20 * db_norm[index] + 0.20 * ch[index]
            + 0.20 * stab[index] - penalty, 4
        )
    candidates.sort(key=lambda item: (-item["score"], -(item["metrics"]["silhouette"] or 0)))
    best = candidates[0]
    _progress(callback, 65, f"Refitting {best['algorithm']} on all customers")

    chosen_k = int(best["metrics"]["clusters"])
    preprocessor = FeaturePreprocessor(chosen).fit(X)
    scaled = preprocessor.transform(X)
    if best["algorithm"] == "dbscan":
        final = best["params"]
        estimator = DBSCAN(**{key: value for key, value in final.items() if key in {"eps", "min_samples"}})
    else:
        estimator = _make_estimator(best["algorithm"], chosen_k, seed, len(X))
    labels = estimator.fit_predict(scaled)
    valid = labels >= 0
    if valid.sum() < 10 or len(np.unique(labels[valid])) < 2:
        raise ModelError("The selected configuration failed on the full dataset. Retrain with different settings.")

    # Compact noise points into their own labelled cluster so every customer
    # receives a consistent, auditable assignment.
    if not valid.all():
        labels = np.where(valid, labels, chosen_k)
    chosen_k = int(len(np.unique(labels)))
    final_metrics = _evaluate(
        _make_estimator("kmeans", chosen_k, seed, len(scaled)) if best["algorithm"] != "agglomerative" else AgglomerativeClustering(n_clusters=chosen_k),
        scaled, seed,
    ) if len(scaled) <= 3000 else {}
    final_metrics.update({
        "silhouette_sample": float(silhouette_score(scaled, labels, sample_size=min(3000, len(scaled)), random_state=seed)),
        "davies_bouldin": float(davies_bouldin_score(scaled, labels)),
        "calinski_harabasz": float(calinski_harabasz_score(scaled, labels)),
        "n_customers": int(len(X)),
        "n_features": len(chosen),
        "cluster_sizes": {str(int(k)): int(v) for k, v in zip(*np.unique(labels, return_counts=True))},
    })

    # Feature contribution = mean absolute centroid deviation in scaled space,
    # normalised. This is a descriptive separation measure, not causal importance.
    try:
        centres = np.asarray(
            getattr(estimator, "cluster_centers_", getattr(estimator, "means_", np.array([])))
        )
        if centres.size:
            contribution = np.abs(centres - centres.mean(axis=0)).mean(axis=0)
            contribution = contribution / max(float(contribution.sum()), 1e-12)
            final_metrics["feature_contribution"] = {name: round(float(value), 4) for name, value in zip(chosen, contribution)}
    except Exception:
        pass

    iso = fit_ood_detector(scaled, seed)
    centroids = np.asarray(
        getattr(estimator, "cluster_centers_", getattr(estimator, "means_", np.zeros((chosen_k, len(chosen)))))
    )
    if centroids.shape[0] != chosen_k:
        centroids = np.array([scaled[labels == c].mean(axis=0) for c in range(chosen_k)])
    distances = np.linalg.norm(scaled - centroids[labels], axis=1)
    bundle = {
        "format_version": 1,
        "algorithm": best["algorithm"],
        "estimator": estimator,
        "preprocessor": preprocessor,
        "features": chosen,
        "cluster_count": chosen_k,
        "metrics": jsonable(final_metrics),
        "candidates": jsonable(candidates),
        "ood": {
            "detector": iso["detector"],
            "bounds": feature_bounds(X, chosen),
        },
        "training_distribution": {
            name: [float(value) for value in np.percentile(X[name], np.arange(0, 101, 10))]
            for name in chosen
        },
        "centroids": centroids,
        "distance_percentiles": {
            str(c): [float(value) for value in np.percentile(distances[labels == c], [50, 90, 95, 99])]
            for c in range(chosen_k) if np.any(labels == c)
        },
        "training_meta": jsonable(meta),
        "reference_date": meta["reference_date"],
        "trained_at": datetime.utcnow().isoformat(),
        "random_state": seed,
    }

    timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
    version = f"v{timestamp}-{best['algorithm'][:4]}"
    path = settings.model_dir / f"{version}.joblib"
    joblib.dump(bundle, path, compress=3)
    _progress(callback, 85, "Building segment profiles")

    profiles = segments.build_profiles(X, labels)
    model_row = ModelVersion(
        version=version,
        algorithm=best["algorithm"],
        params_json=json.dumps(jsonable(best["params"])),
        features_json=json.dumps(chosen),
        metrics_json=json.dumps(jsonable(final_metrics | {"selection_candidates": candidates})),
        cluster_count=chosen_k,
        customer_count=len(X),
        dataset_id=row.id,
        model_path=str(path.relative_to(settings.data_dir)),
        status="candidate",
        is_approved=False,
        training_seconds=round(time.perf_counter() - started, 2),
        notes=str(params.get("notes", "")),
    )
    db.add(model_row)
    db.flush()
    for profile in profiles:
        db.add(SegmentLabel(
            model_version_id=model_row.id,
            cluster_id=profile["cluster_id"],
            label=profile["auto_label"],
        ))
    db.commit()
    db.refresh(model_row)
    _progress(callback, 100, f"Model {version} saved as a candidate")
    return model_dict(model_row)


def model_dict(row: ModelVersion) -> dict[str, Any]:
    return {
        "id": row.id,
        "version": row.version,
        "algorithm": row.algorithm,
        "status": row.status,
        "is_approved": row.is_approved,
        "cluster_count": row.cluster_count,
        "customer_count": row.customer_count,
        "features": json.loads(row.features_json),
        "metrics": json.loads(row.metrics_json),
        "params": json.loads(row.params_json),
        "training_seconds": row.training_seconds,
        "dataset_id": row.dataset_id,
        "trained_at": row.trained_at.isoformat() if row.trained_at else None,
        "notes": row.notes,
    }


def list_models(db: Session) -> list[dict[str, Any]]:
    rows = db.scalars(select(ModelVersion).order_by(ModelVersion.trained_at.desc())).all()
    return [model_dict(row) for row in rows]


def get_model(db: Session, model_id: int | None = None) -> ModelVersion:
    if model_id is not None:
        row = db.get(ModelVersion, model_id)
        if row is None:
            raise ModelError(f"Model {model_id} was not found.")
        return row
    row = db.scalar(select(ModelVersion).where(ModelVersion.status == "active"))
    if row is None:
        raise ModelError("No active model. Train and activate a model first.")
    return row


def get_active_model(db: Session) -> ModelVersion | None:
    return db.scalar(select(ModelVersion).where(ModelVersion.status == "active"))


def load_bundle(row: ModelVersion) -> dict[str, Any]:
    return joblib.load(settings.data_dir / row.model_path)


def store_predictions(db: Session, model: ModelVersion) -> int:
    """Persist customer assignments for fast, consistent dashboard filtering."""
    bundle = load_bundle(model)
    if model.dataset_id is None:
        raise ModelError("Model has no associated dataset.")
    frame = datasets.load_cleaned(model.dataset_id)
    caps_row = db.get(Dataset, model.dataset_id)
    caps = datasets.dataset_capabilities(caps_row)
    customer_features, _ = build_customer_features(frame, caps, reference_date=bundle.get("reference_date"))
    features_list = bundle["features"]
    X = customer_features[features_list].astype(float)
    scaled = bundle["preprocessor"].transform(X)
    estimator = bundle["estimator"]
    labels = estimator.predict(scaled) if hasattr(estimator, "predict") else estimator.fit_predict(scaled)
    labels = np.asarray(labels)
    outlier, _ = ood_flags(X, features_list, bundle["preprocessor"], bundle["ood"]["bounds"], bundle["ood"])
    db.execute(CustomerPrediction.__table__.delete().where(CustomerPrediction.model_version_id == model.id))
    rows = []
    for index, customer in enumerate(X.index):
        rows.append(CustomerPrediction(
            dataset_id=model.dataset_id,
            model_version_id=model.id,
            customer_id=str(customer),
            cluster_id=int(labels[index]),
            features_json=json.dumps(jsonable(X.iloc[index].to_dict())),
            revenue=float(X["monetary"].iloc[index]) if "monetary" in X else 0.0,
            is_ood=bool(outlier[index]),
        ))
    db.bulk_save_objects(rows)
    db.commit()
    return len(rows)


def activate_model(db: Session, model_id: int, approve: bool = True) -> dict[str, Any]:
    row = db.get(ModelVersion, model_id)
    if row is None:
        raise ModelError(f"Model {model_id} was not found.")
    for other in db.scalars(select(ModelVersion).where(ModelVersion.status == "active")).all():
        other.status = "archived"
    row.status = "active"
    row.is_approved = bool(approve)
    db.commit()
    count = store_predictions(db, row)
    db.refresh(row)
    result = model_dict(row)
    result["stored_predictions"] = count
    return result


def custom_labels(db: Session, model_id: int) -> dict[int, str]:
    rows = db.scalars(select(SegmentLabel).where(SegmentLabel.model_version_id == model_id)).all()
    return {row.cluster_id: row.label for row in rows}


def set_custom_label(db: Session, model_id: int, cluster_id: int, label: str) -> dict[str, Any]:
    row = db.scalar(select(SegmentLabel).where(
        SegmentLabel.model_version_id == model_id, SegmentLabel.cluster_id == cluster_id
    ))
    if row is None:
        row = SegmentLabel(model_version_id=model_id, cluster_id=cluster_id, label=label)
        db.add(row)
    else:
        row.label = label
    db.commit()
    return {"model_version_id": model_id, "cluster_id": cluster_id, "label": label}


def model_profiles(db: Session, model_id: int | None = None) -> dict[str, Any]:
    model = get_model(db, model_id)
    bundle = load_bundle(model)
    if model.dataset_id is None:
        raise ModelError("Model has no dataset.")
    frame = datasets.load_cleaned(model.dataset_id)
    caps = datasets.dataset_capabilities(db.get(Dataset, model.dataset_id))
    X, _ = build_customer_features(frame, caps, reference_date=bundle.get("reference_date"))
    estimator = bundle["estimator"]
    scaled = bundle["preprocessor"].transform(X[bundle["features"]].astype(float))
    labels = estimator.predict(scaled) if hasattr(estimator, "predict") else estimator.fit_predict(scaled)
    labels = np.asarray(labels)
    profiles = segments.build_profiles(
        X[bundle["features"]].astype(float), labels, custom_labels=custom_labels(db, model.id)
    )
    try:
        pca = PCA(n_components=2, random_state=int(settings.random_state)).fit(scaled)
        projected = pca.transform(scaled)
        scatter = [
            {"x": float(point[0]), "y": float(point[1]), "cluster": int(label), "customer": str(customer)}
            for customer, label, point in zip(X.index, labels, projected[:3000])
        ]
        explained = [float(value) for value in pca.explained_variance_ratio_]
    except Exception:
        scatter = []
        explained = []
    return {
        "model": model_dict(model),
        "profiles": profiles,
        "scatter": scatter,
        "pca_variance_explained": explained,
        "training_meta": bundle.get("training_meta", {}),
    }


def delete_model(db: Session, model_id: int) -> bool:
    row = db.get(ModelVersion, model_id)
    if row is None:
        return False
    if row.status == "active":
        raise ModelError("The active model cannot be deleted. Activate another version first.")
    db.execute(CustomerPrediction.__table__.delete().where(CustomerPrediction.model_version_id == model_id))
    db.delete(row)
    db.commit()
    try:
        (settings.data_dir / row.model_path).unlink(missing_ok=True)
    except OSError:
        pass
    return True


def auto_ensure_model(db: Session, dataset_id: int) -> dict[str, Any] | None:
    """Train and activate a fast baseline segmentation model if none exists for this dataset."""
    existing = db.scalar(
        select(ModelVersion).where(
            ModelVersion.dataset_id == dataset_id,
            ModelVersion.status == "active",
        )
    )
    if existing is not None:
        return model_dict(existing)
    row = db.get(Dataset, dataset_id)
    if row is None or row.status != "ready":
        return None
    caps = datasets.dataset_capabilities(row)
    if not caps.customer:
        return None
    try:
        model = train_model(
            db,
            {
                "dataset_id": dataset_id,
                "algorithms": ["kmeans", "minibatch_kmeans", "gmm"],
                "k_min": 2,
                "k_max": 5,
                "max_samples": 2000,
                "notes": "Auto-trained baseline segmentation model on dataset activation",
            },
        )
        return activate_model(db, model["id"])
    except Exception as exc:
        logger.info("Auto-training skipped for dataset %s: %s", dataset_id, exc)
        return None
