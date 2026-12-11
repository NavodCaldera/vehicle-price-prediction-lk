from scripts.export_catalogue import build_catalogue


def test_merges_case_and_space_variants():
    cat = build_catalogue([("cars", "toyota", "Aqua"), ("cars", "Toyota ", "aqua"), ("suvs", "TOYOTA", "Prado")],
                          base={"makes": []})
    [m] = cat["makes"]
    assert (m["name"], m["slug"]) == ("Toyota", "toyota")
    assert sorted(x["slug"] for x in m["models"]) == ["aqua", "prado"]
    assert sorted(m["vehicleTypes"]) == ["car", "suv"]


def test_skips_missing_make_and_keeps_base_entries():
    base = {"makes": [{"name": "Tata", "slug": "tata", "vehicleTypes": ["lorry"], "models": []}]}
    cat = build_catalogue([("cars", None, "X")], base)
    assert [m["slug"] for m in cat["makes"]] == ["tata"]


def test_slug_strips_symbols():
    cat = build_catalogue([("cars", "Mercedes-Benz", "C 200")], {"makes": []})
    assert cat["makes"][0]["slug"] == "mercedes-benz" and cat["makes"][0]["models"][0]["slug"] == "c-200"


def test_merges_into_base_make_and_keeps_base_display_name():
    base = {"makes": [{"name": "Toyota", "slug": "toyota", "vehicleTypes": ["car"], "models": [{"name": "Vitz", "slug": "vitz"}]}]}
    cat = build_catalogue([("vans", "TOYOTA", "HIACE")], base)
    [m] = cat["makes"]
    assert m["name"] == "Toyota"
    assert sorted(x["slug"] for x in m["models"]) == ["hiace", "vitz"]
    assert sorted(m["vehicleTypes"]) == ["car", "van"]


def test_most_common_spelling_wins_and_unknown_category_ignored():
    rows = [("cars", "Suzuki", "WagonR"), ("cars", "Suzuki", "WagonR"), ("cars", "Suzuki", "Wagonr"),
            ("boats", "Suzuki", "Wagonr")]
    cat = build_catalogue(rows, {"makes": []})
    [m] = cat["makes"]
    assert m["models"] == [{"name": "WagonR", "slug": "wagonr"}]
    assert m["vehicleTypes"] == ["car"]


def test_short_all_caps_brand_stays_upper_case():
    cat = build_catalogue([("heavy-duties", "DAF", "Bowser"), ("heavy-duties", "CAT", "D4E")], {"makes": []})
    assert [m["name"] for m in cat["makes"]] == ["CAT", "DAF"]


def test_other_placeholder_make_is_dropped():
    cat = build_catalogue([("heavy-duties", "Other", "Roller"), ("cars", "other", "X")], {"makes": []})
    assert cat["makes"] == []


def test_model_spacing_variants_merge():
    rows = [("cars", "Mercedes-Benz", "C 200"), ("cars", "Mercedes-Benz", "C200"), ("cars", "Mercedes-Benz", "C 200"),
            ("cars", "Suzuki", "Wagon R Custom Z"), ("cars", "Suzuki", "Wagonr Custom Z")]
    cat = build_catalogue(rows, {"makes": []})
    models = {m["slug"]: [x["name"] for x in m["models"]] for m in cat["makes"]}
    assert models["mercedes-benz"] == ["C 200"]
    assert models["suzuki"] == ["Wagon R Custom Z"]


def test_scraped_spacing_variant_merges_into_base_model():
    base = {"makes": [{"name": "Suzuki", "slug": "suzuki", "vehicleTypes": ["car"], "models": [{"name": "Wagon R", "slug": "wagon-r"}]}]}
    cat = build_catalogue([("cars", "Suzuki", "WagonR"), ("cars", "Suzuki", "Wagon-R")], base)
    assert cat["makes"][0]["models"] == [{"name": "Wagon R", "slug": "wagon-r"}]
