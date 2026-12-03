from dev.check_product_name import unexpected_mentions


def test_technical_repository_literal_is_allowed():
    assert not unexpected_mentions("Quelle: Levtos/wuschel", ("Levtos/wuschel",))


def test_product_name_beside_allowed_literal_is_rejected():
    matches = unexpected_mentions("WUSCHEL (Levtos/wuschel)", ("Levtos/wuschel",))
    assert [match.group() for match in matches] == ["WUSCHEL"]
