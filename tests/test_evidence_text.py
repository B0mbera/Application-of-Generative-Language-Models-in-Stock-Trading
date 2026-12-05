from pipeline.evidence import compose_8k_body

COVER = "UNITED STATES SECURITIES AND EXCHANGE COMMISSION FORM 8-K NVIDIA CORP "


def test_8k_body_has_items_once_and_press_release():
    docs = {"main.htm": COVER + "Item 2.02 Results. The Company issued a press release. Item 9.01 Exhibits. SIGNATURES x",
            "pr.htm": "EX-99.1 2 pr.htm EX-99.1 Document Revenue of $46.7 billion."}
    body = compose_8k_body(docs, "main.htm")
    assert body.count("Item 2.02 Results") == 1
    assert "UNITED STATES" not in body and "SIGNATURES" not in body and "Item 9.01" not in body
    assert body.endswith("Revenue of $46.7 billion.")


def test_8k_body_without_exhibits_not_duplicated():
    docs = {"main.htm": COVER + "Item 5.02 Departure of Officers. Mr. X resigned. SIGNATURE y"}
    body = compose_8k_body(docs, "main.htm")
    assert body == "Item 5.02 Departure of Officers. Mr. X resigned."


def test_legal_exhibits_omitted():
    docs = {"main.htm": COVER + "Item 8.01 Other Events. Notes offering of $3.5 billion. Item 9.01 x",
            "ex11.htm": "EX-1.1 2 ex11.htm UNDERWRITING AGREEMENT boilerplate",
            "ex42.htm": "EX-4.2 3 ex42.htm INDENTURE boilerplate"}
    body = compose_8k_body(docs, "main.htm")
    assert "Notes offering" in body and "boilerplate" not in body
