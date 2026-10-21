import consistency


def test_bigrams_and_has():
    assert consistency._has("expected value", "The Expected Value of voting")
    assert not consistency._has("risk", "asterisk")
    b = consistency.bigrams("the traditional rationality of science", consistency.STOP_EN)
    assert "traditional rationality" in b and "the traditional" not in b
