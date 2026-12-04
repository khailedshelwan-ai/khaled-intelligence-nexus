from app.nlp.dates import extract_event_date
from app.nlp.entities import extract_mentions, resolve_document
from app.nlp.lexicon import match_relations
from app.nlp.text import content_hash, detect_language, has_negation, norm_key, numbers, split_sentences


def test_sentence_split_handles_abbreviations_and_arabic():
    s = split_sentences("The U.S. Navy said on Monday it intercepted drones over the Gulf. Mr. Smith met Gen. Jones in Riyadh yesterday. "
                        "قال وزير الخارجية إن المحادثات مستمرة مع الجانب الإيراني.")
    assert s[0].startswith("The U.S. Navy") and s[1].startswith("Mr. Smith met Gen. Jones")
    assert s[2].startswith("قال")


def test_language_and_normalisation():
    assert detect_language("قال وزير الخارجية") == "ar" and detect_language("The minister said") == "en"
    assert norm_key("إيران") == norm_key("ايران")
    assert norm_key("The White House") == "white house"


def test_content_hash_is_whitespace_and_case_insensitive():
    assert content_hash("Hello   World") == content_hash("hello world")


def test_gazetteer_resolves_metonyms_demonyms_and_arabic_prefixes():
    names = {m.canonical for m in extract_mentions("Tehran rejected the Saudi proposal, the IRGC said near the Strait of Hormuz.")}
    assert {"Iran", "Saudi Arabia", "Islamic Revolutionary Guard Corps", "Strait of Hormuz"} <= names
    ar = {m.canonical for m in extract_mentions("وأكدت السعودية أن الرياض ترفض التصعيد ضد إيران وبالإمارات")}
    assert {"Saudi Arabia", "Iran", "United Arab Emirates"} <= ar


def test_case_sensitive_short_aliases_avoid_false_positives():
    names = {m.canonical for m in extract_mentions("Let us go to the market and ask them.")}
    assert "United States" not in names


def test_arabic_title_person_heuristic():
    ms = extract_mentions("التقى وزير الخارجية السعودي الأمير فيصل بن فرحان نظيره الإيراني في الرياض")
    assert any(m.canonical == "فيصل بن فرحان" and m.type == "person" for m in ms)


def test_in_document_surname_resolution():
    ms = extract_mentions("Iranian Foreign Minister Abbas Araghchi arrived in Doha.") + extract_mentions("Araghchi said talks would continue.")
    resolved = resolve_document(ms)
    assert sum(1 for m in resolved if m.canonical == "Abbas Araghchi") >= 1


def test_dates_relative_and_explicit():
    pub = "2026-11-14T10:00:00+00:00"  # Saturday
    assert extract_event_date("Iran said on Monday it would respond.", pub) == ("2026-11-09", "day")
    assert extract_event_date("The accord signed on November 3, 2026 was hailed.", pub) == ("2026-11-03", "day")
    assert extract_event_date("في 5 نوفمبر 2026 أعلن الوزير", pub) == ("2026-11-05", "day")
    assert extract_event_date("No temporal cue here.", pub) == ("2026-11-14", "publication_proxy")
    assert extract_event_date("No cue", None) == (None, "unknown")


def test_relation_lexicon_en_ar():
    types = {t for t, _, _ in match_relations("Saudi Arabia and Turkey urged restraint as the US considered strikes on Iran")}
    assert {"ATTACKED", "URGED_RESTRAINT"} <= types
    assert "CONDEMNED" in {t for t, _, _ in match_relations("أدانت قطر الهجوم على السفينة")}


def test_negation_and_numbers():
    assert has_negation("Iran denied the report") and has_negation("نفت إيران التقرير")
    assert not has_negation("Iran confirmed the report")
    assert numbers("12 drones and 1,500 troops in 2026") == [(12.0, ""), (1500.0, "")]


def _m(name, surface, typ="country", i=1):
    return {"entity_id": i, "canonical_name": name, "surface": surface, "type": typ}


def test_relations_modality_and_compound_modifiers():
    from app.agents.relationship import extract_relations

    rel = lambda s, ms: [(a["canonical_name"], t, b["canonical_name"]) for a, b, t, _ in extract_relations(s, ms)]
    # planned/conditional actions are not reported as having happened
    assert rel("Israel is planning fresh strikes on Iran next month.", [_m("Israel", "Israel", i=2), _m("Iran", "Iran", i=3)]) == [("Israel", "POTENTIAL_ATTACKED", "Iran")]
    # "Iran-backed Houthis" -> SUPPORTS; Iran is not treated as the party intercepting/attacking
    r = rel("Saudi Arabia says it intercepted missiles and drones from Iran-backed Houthis",
            [_m("Saudi Arabia", "Saudi Arabia", i=5), _m("Iran", "Iran", i=3), _m("Houthis", "Houthis", "armed_group", 4)])
    assert ("Iran", "SUPPORTS", "Houthis") in r and ("Saudi Arabia", "INTERCEPTED", "Houthis") in r
    # "Iran-backed group" (unnamed) must not produce Iran as a party
    r = rel("If the U.S. joins Saudi Arabia's strikes against the Iran-backed group, there will be a response.",
            [_m("United States", "U.S.", i=1), _m("Saudi Arabia", "Saudi Arabia", i=5), _m("Iran", "Iran", i=3)])
    assert all("Iran" not in (a, b) for a, _, b in r)


def test_forward_date_reference_keeps_year():
    assert extract_event_date("strikes after the Nov. 3 midterm elections", "2026-10-25T00:00:00+00:00") == ("2026-11-03", "day")
