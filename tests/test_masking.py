from pipeline.masking import mask_text


def test_company_ticker_ceo_masked():
    t = "NVIDIA Corporation (NVDA) CEO Jensen Huang said NVIDIA CORP ORATION and Nvidia beat estimates."
    m = mask_text(t)
    for w in ("NVIDIA", "Nvidia", "NVDA", "Huang"):
        assert w.lower() not in m.lower()
    assert "Company X" in m and "XXXX" in m
