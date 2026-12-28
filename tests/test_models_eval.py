"""Tests for the reference-model evaluation helpers in ``models/eval``.

``eval_detector`` and ``eval_forecaster`` load a pickled model from a model
directory, score it on an Edge-IIoTset CSV, and return a metrics dict with a
pass or fail gate. These tests run both helpers on the committed 5k-row
fixture with constant scikit-learn baselines (``DummyClassifier`` and
``DummyRegressor``) written to ``tmp_path``. Constant models make every
metric derivable by hand, so the assertions check the arithmetic of the
helpers (AUC, F1, per-class rates, MAE, RMSE, reduction and gate) rather than
the quality of a trained model. The CLI entry points are exercised through
``main()`` with a patched ``sys.argv``. No network, GPU or committed model
artefact is needed.
"""

from __future__ import annotations

import json
import pickle
import sys
from pathlib import Path

import numpy as np
import pytest
from sklearn.dummy import DummyClassifier, DummyRegressor

from jetson_edge_ai_security.datasets.edge_iiotset import (
    ATTACK_TYPES,
    NUMERIC_FEATURE_COLS,
    load_edge_iiotset,
)
from jetson_edge_ai_security.features.temporal_binning import (
    bin_dataframe,
    make_sequences,
)
from jetson_edge_ai_security.models.eval import eval_detector as detector_mod
from jetson_edge_ai_security.models.eval import eval_forecaster as forecaster_mod
from jetson_edge_ai_security.models.eval.eval_detector import eval_detector
from jetson_edge_ai_security.models.eval.eval_forecaster import eval_forecaster
from jetson_edge_ai_security.models.training.train_forecaster import (
    _build_lag_features,
)

FIXTURE = Path(__file__).parent / "fixtures" / "edge_iiotset_sample_5k.csv"
LOOKBACK = 20
HORIZON = 6


@pytest.fixture(scope="module")
def fixture_frame():
    return load_edge_iiotset(FIXTURE)


def _detector_matrix(df) -> tuple[np.ndarray, np.ndarray]:
    x56 = df[NUMERIC_FEATURE_COLS].values.astype(np.float32)
    x = np.concatenate([x56, np.ones((len(df), 1), dtype=np.float32)], axis=1)
    return x, df["attack_label"].values.astype(int)


def _write_detector(model_dir: Path, df, constant: int) -> None:
    x, y = _detector_matrix(df)
    clf = DummyClassifier(strategy="constant", constant=constant).fit(x, y)
    with (model_dir / "gbm_detector.pkl").open("wb") as fh:
        pickle.dump(clf, fh)


def _forecast_arrays(df) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (lag features, future targets, lag-1 values) as eval_forecaster builds them."""
    binned = bin_dataframe(df, bin_seconds=5.0)
    x_all, _, _ = make_sequences(binned, seq_len=LOOKBACK + HORIZON, stride=1)
    x_look = x_all[:, :LOOKBACK, :]
    y_multi = np.clip(x_all[:, LOOKBACK:, 56], 0.0, None).astype(np.float32)
    lag1 = np.clip(x_look[:, -1, 56], 0.0, None)
    return _build_lag_features(x_look), y_multi, lag1


def _write_forecaster(model_dir: Path, df, constant: float) -> None:
    x_feat, y_multi, _ = _forecast_arrays(df)
    reg = DummyRegressor(strategy="constant", constant=constant).fit(
        x_feat, y_multi.mean(axis=1)
    )
    with (model_dir / "ar_forecaster.pkl").open("wb") as fh:
        pickle.dump(reg, fh)


# Detector -------------------------------------------------------------------


def test_eval_detector_metrics_for_always_attack_model(tmp_path: Path, fixture_frame) -> None:
    _write_detector(tmp_path, fixture_frame, constant=1)
    _, y = _detector_matrix(fixture_frame)

    metrics = eval_detector(FIXTURE, tmp_path, n_cv_splits=2, seed=0)

    assert set(metrics) == {"if_auc", "gbc_auc", "delta_auc", "f1", "per_class_fpr", "gate"}
    # A constant score carries no ranking information.
    assert metrics["gbc_auc"] == pytest.approx(0.5)
    assert 0.0 <= metrics["if_auc"] <= 1.0
    assert metrics["delta_auc"] == pytest.approx(
        metrics["gbc_auc"] - metrics["if_auc"], abs=2e-4
    )
    # Predicting every row as an attack: precision = prevalence, recall = 1.
    prevalence = y.mean()
    assert metrics["f1"] == pytest.approx(2 * prevalence / (prevalence + 1), abs=1e-4)


def test_eval_detector_per_class_rates(tmp_path: Path, fixture_frame) -> None:
    _write_detector(tmp_path, fixture_frame, constant=1)

    rates = eval_detector(FIXTURE, tmp_path, n_cv_splits=2, seed=0)["per_class_fpr"]

    present = set(fixture_frame["attack_type"].unique())
    assert set(rates) == present & set(ATTACK_TYPES)
    # Every normal row is a false positive; no attack row is missed.
    assert rates["Normal"] == pytest.approx(1.0, abs=1e-4)
    for cls, rate in rates.items():
        if cls != "Normal":
            assert rate == pytest.approx(0.0, abs=1e-4), cls


def test_eval_detector_always_normal_model_misses_every_attack(
    tmp_path: Path, fixture_frame
) -> None:
    _write_detector(tmp_path, fixture_frame, constant=0)

    metrics = eval_detector(FIXTURE, tmp_path, n_cv_splits=2, seed=0)

    assert metrics["f1"] == 0.0
    assert metrics["per_class_fpr"]["Normal"] == pytest.approx(0.0, abs=1e-4)
    for cls, rate in metrics["per_class_fpr"].items():
        if cls != "Normal":
            assert rate == pytest.approx(1.0, abs=1e-4), cls


def test_eval_detector_gate_follows_delta_auc(tmp_path: Path, fixture_frame) -> None:
    _write_detector(tmp_path, fixture_frame, constant=1)

    metrics = eval_detector(FIXTURE, tmp_path, n_cv_splits=2, seed=0)

    gate = metrics["gate"]
    assert gate["criterion"] == "delta_auc >= 0.05"
    expected = "PASS" if metrics["delta_auc"] >= 0.05 else "FAIL"
    assert gate["result"] == expected


def test_eval_detector_is_deterministic_for_a_seed(tmp_path: Path, fixture_frame) -> None:
    _write_detector(tmp_path, fixture_frame, constant=1)

    first = eval_detector(FIXTURE, tmp_path, n_cv_splits=2, seed=7)
    second = eval_detector(FIXTURE, tmp_path, n_cv_splits=2, seed=7)

    assert first == second


def test_eval_detector_missing_model_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        eval_detector(FIXTURE, tmp_path, n_cv_splits=2)


def test_eval_detector_cli_prints_json(
    tmp_path: Path, fixture_frame, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    _write_detector(tmp_path, fixture_frame, constant=1)
    monkeypatch.setattr(detector_mod, "eval_detector", _fast_detector(detector_mod.eval_detector))
    monkeypatch.setattr(
        sys,
        "argv",
        ["eval_detector", "--dataset", str(FIXTURE), "--model-dir", str(tmp_path), "--seed", "3"],
    )

    detector_mod.main()

    printed = json.loads(capsys.readouterr().out)
    assert printed["gbc_auc"] == pytest.approx(0.5)
    assert printed["gate"]["result"] in {"PASS", "FAIL"}


def _fast_detector(real):
    """Wrap eval_detector so the CLI test uses two folds instead of five."""

    def wrapper(dataset, model_dir, seed=42):
        return real(dataset, model_dir, n_cv_splits=2, seed=seed)

    return wrapper


# Forecaster -----------------------------------------------------------------


def test_eval_forecaster_metrics_for_zero_model(tmp_path: Path, fixture_frame) -> None:
    _write_forecaster(tmp_path, fixture_frame, constant=0.0)
    _, y_multi, lag1 = _forecast_arrays(fixture_frame)
    lag1_pred = np.tile(lag1[:, None], (1, HORIZON))
    lag1_mae = float(np.abs(lag1_pred - y_multi).mean())
    lag1_rmse = float(np.sqrt(np.mean((lag1_pred - y_multi) ** 2)))
    zero_mae = float(np.abs(y_multi).mean())
    zero_rmse = float(np.sqrt(np.mean(y_multi**2)))

    metrics = eval_forecaster(FIXTURE, tmp_path, lookback_bins=LOOKBACK, forecast_bins=HORIZON)

    assert set(metrics) == {
        "lag1_mae",
        "lag1_rmse",
        "ridge_mae",
        "ridge_rmse",
        "mae_reduction_pct",
        "gate",
    }
    assert metrics["lag1_mae"] == pytest.approx(lag1_mae, abs=1e-6)
    assert metrics["lag1_rmse"] == pytest.approx(lag1_rmse, abs=1e-6)
    assert metrics["ridge_mae"] == pytest.approx(zero_mae, abs=1e-6)
    assert metrics["ridge_rmse"] == pytest.approx(zero_rmse, abs=1e-6)
    reduction = (lag1_mae - zero_mae) / (lag1_mae + 1e-9) * 100
    assert metrics["mae_reduction_pct"] == pytest.approx(reduction, abs=0.01)


def test_eval_forecaster_gate_follows_reduction(tmp_path: Path, fixture_frame) -> None:
    """The gate reads mae_reduction_pct against 20 percent."""
    _write_forecaster(tmp_path, fixture_frame, constant=0.0)

    metrics = eval_forecaster(FIXTURE, tmp_path, lookback_bins=LOOKBACK, forecast_bins=HORIZON)

    gate = metrics["gate"]
    assert gate["criterion"] == "mae_reduction_pct >= 20.0"
    expected = "PASS" if metrics["mae_reduction_pct"] >= 20.0 else "FAIL"
    assert gate["result"] == expected


def test_eval_forecaster_worse_model_fails_gate(tmp_path: Path, fixture_frame) -> None:
    _, y_multi, _ = _forecast_arrays(fixture_frame)
    far_off = float(y_multi.max()) * 10 + 1000.0
    _write_forecaster(tmp_path, fixture_frame, constant=far_off)

    metrics = eval_forecaster(FIXTURE, tmp_path, lookback_bins=LOOKBACK, forecast_bins=HORIZON)

    assert metrics["ridge_mae"] > metrics["lag1_mae"]
    assert metrics["mae_reduction_pct"] < 0
    assert metrics["gate"]["result"] == "FAIL"


def test_eval_forecaster_missing_model_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        eval_forecaster(FIXTURE, tmp_path)


def test_eval_forecaster_cli_prints_json(
    tmp_path: Path, fixture_frame, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    _write_forecaster(tmp_path, fixture_frame, constant=0.0)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "eval_forecaster",
            "--dataset",
            str(FIXTURE),
            "--model-dir",
            str(tmp_path),
            "--lookback-bins",
            str(LOOKBACK),
            "--forecast-bins",
            str(HORIZON),
        ],
    )

    forecaster_mod.main()

    printed = json.loads(capsys.readouterr().out)
    assert printed["gate"]["criterion"] == "mae_reduction_pct >= 20.0"
    assert printed["ridge_mae"] >= 0.0
