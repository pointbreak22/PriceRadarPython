import numpy as np

from priceradar.advisor import advise
from priceradar.forecasting import GradientBoostingForecaster, SeasonalNaive, backtest, forecast_series
from priceradar.models import Verdict


def test_seasonal_naive_repeats_last_week(demo_series):
    pred = SeasonalNaive().fit(demo_series).predict(14)
    assert len(pred) == 14
    np.testing.assert_allclose(pred.to_numpy()[:7], demo_series.to_numpy()[-7:])
    assert pred.index[0] == demo_series.index[-1] + np.timedelta64(1, "D")


def test_gradient_boosting_forecast_is_sane(demo_series):
    pred = GradientBoostingForecaster().fit(demo_series).predict(14)
    assert len(pred) == 14
    assert pred.notna().all()
    lo, hi = demo_series.min(), demo_series.max()
    assert ((pred > 0.6 * lo) & (pred < 1.4 * hi)).all()


def test_backtest_reports_errors(demo_series):
    result = backtest(SeasonalNaive, demo_series, horizon=14)
    assert result is not None
    assert result.mae > 0
    assert result.rel_errors.shape[1] == 14


def test_forecast_series_has_monotonic_interval(demo_series):
    fc = forecast_series(demo_series, 14)
    assert fc.model in {"gradient_boosting", "seasonal_naive"}
    assert (fc.low <= fc.point).all() and (fc.point <= fc.high).all()
    width = (fc.high - fc.low) / fc.point
    assert (np.diff(width.to_numpy()) >= -0.01).all()
    if fc.model == "gradient_boosting":
        assert fc.mae <= fc.baseline_mae


def test_advice_waits_when_forecast_drops(demo_series):
    fc = forecast_series(demo_series, 14)
    fc.point[:] = demo_series.iloc[-1] * 0.8
    advice = advise(1, demo_series, fc)
    assert advice.verdict == Verdict.WAIT
    assert advice.expected_saving_pct == 20.0


def test_advice_buy_now_at_historic_low(demo_series):
    series = demo_series.copy()
    series.iloc[-1] = series.min() * 0.95
    fc = forecast_series(series, 14)
    fc.point[:] = series.iloc[-1] * 1.05
    advice = advise(1, series, fc)
    assert advice.verdict == Verdict.BUY_NOW
    assert advice.percentile_90d == 0


def test_advice_without_data(demo_series):
    assert advise(1, demo_series.iloc[:0], None).verdict == Verdict.NOT_ENOUGH_DATA
