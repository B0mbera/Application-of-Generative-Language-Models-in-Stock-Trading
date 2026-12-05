import pandas as pd
import pytest
from pipeline.config import load_config


@pytest.fixture
def cfg():
    return load_config()


@pytest.fixture
def px():
    idx = pd.bdate_range("2025-01-01", periods=30)
    close = pd.Series([100 + i for i in range(30)], index=idx, dtype=float)
    return pd.DataFrame({"open": close - 0.5, "high": close + 1, "low": close - 1, "close": close,
                         "volume": 1, "adjclose": close})
