from pipeline.masking import mask_text


def test_company_ticker_ceo_masked():
    t = "NVIDIA Corporation (NVDA) CEO Jensen Huang said NVIDIA CORP ORATION and Nvidia beat estimates."
    m = mask_text(t)
    for w in ("NVIDIA", "Nvidia", "NVDA", "Huang"):
        assert w.lower() not in m.lower()
    assert "Company X" in m and "XXXX" in m


def test_identifiers_and_products_masked():
    t = ("CIK 0001045810; 2788 San Tomas Expressway, Santa Clara, California; Colette Kress; Huang; "
         "Blackwell GB200 NVL72, H20, H100, GeForce RTX, CUDA, Spectrum-X; nvidianews.nvidia.com")
    m = mask_text(t).lower()
    for w in ("1045810", "san tomas", "santa clara", "kress", "huang", "blackwell", "gb200", "nvl72", "h20", "h100",
              "geforce", "cuda", "spectrum", "nvidia"):
        assert w not in m, w


def test_masking_keeps_ordinary_text():
    t = "Revenue grew 56% year over year in the second quarter; H1 results and Q2 guidance were strong."
    assert mask_text(t) == t
