from datetime import date, timedelta

import numpy as np
import pytest

from jobs import train
from jobs.estimators import MODELS, ModelBundle, fit_models
from jobs.forecasting import HORIZON, History, chronological_folds, examples, metrics


def test_training_examples_end_at_cutoff_and_use_past_features() -> None:
    values = np.arange(117, dtype=np.float32)[None, :]
    features, targets = examples(values)
    assert targets[-1, 0] == 89
    assert targets[-1, -1] == 116
    assert np.expm1(features[-1, 27]) == pytest.approx(88)


def test_holdout_actuals_cannot_affect_fit_or_model_selection(monkeypatch) -> None:
    observed = []

    class Estimators:
        def predict(self, history):
            shape = (len(history), HORIZON)
            return {name: np.full(shape, index) for index, name in enumerate(MODELS)}

    def fit(history):
        observed.append(history.copy())
        return Estimators()

    monkeypatch.setattr(train, "fit_models", fit)
    n_days = 300
    dates = tuple(date(2020, 1, 1) + timedelta(days=offset) for offset in range(n_days))
    values = np.zeros((2, n_days))
    selection, original = train.evaluate(History(("a", "b"), dates, values))
    values[:, -HORIZON:] = 100
    repeated, revised = train.evaluate(History(("a", "b"), dates, values))
    assert selection == repeated == "seasonal_naive"
    assert original["validation"] == revised["validation"]
    assert original["holdout"]["metrics"] != revised["holdout"]["metrics"]
    assert [slice_.shape[1] for slice_ in observed] == [
        fold.train_end for fold in chronological_folds(n_days)
    ] * 2
    assert all(not slice_.any() for slice_ in observed)


def test_all_models_round_trip_and_keep_weekly_season(tmp_path) -> None:
    history = np.tile(np.arange(7, dtype=np.float32), (2, 20))
    bundle = fit_models(history)
    before = bundle.predict(history)
    bundle.save(tmp_path)
    after = ModelBundle.load(tmp_path).predict(history)
    for model in MODELS:
        assert after[model].shape == (2, HORIZON)
        assert (after[model] >= 0).all()
        np.testing.assert_allclose(before[model], after[model])
    np.testing.assert_array_equal(after["seasonal_naive"][0], np.tile(np.arange(7), 4))


def test_zero_volume_has_undefined_wape() -> None:
    result = metrics(np.zeros((2, HORIZON)), np.ones((2, HORIZON)))
    assert result == {"mae": 1.0, "rmse": 1.0, "wape": None, "observations": 56}
