from app.agents import orchestrator
from app.db import get_conn, jload, row
from app.llm.adapter import LLMProvider, LLMResponse, get_llm, set_llm_override, validate_citations
from app.services import create_investigation
from tests.helpers import patch_research


class FakeLLM(LLMProvider):
    name, default_model = "fake", "fake-1"

    def __init__(self):
        super().__init__("k")
        self.prompts = []

    def complete(self, prompt, system="", max_tokens=0, temperature=0):
        self.prompts.append((system, prompt))
        return LLMResponse("ASSESSMENT: Riyadh is pressing for restraint [S1]. FACT: A fabricated event occurred [S999]. UNKNOWN: intent remains unclear.", "fake", "fake-1")


def test_validate_citations_drops_unknown_sources():
    clean, problems = validate_citations("A [S1]. B [S7]. C.", {1})
    assert "A [S1]." in clean and "B" not in clean and len(problems) == 1


def test_provider_selection_from_env(monkeypatch):
    from app.config import get_settings

    monkeypatch.setenv("KOSINT_LLM_PROVIDER", "auto")
    monkeypatch.setenv("XAI_API_KEY", "xai-test-key")
    get_settings.cache_clear()
    p = get_llm()
    assert p.name == "xai" and "xai-test-key" not in repr(p)
    monkeypatch.setenv("KOSINT_LLM_PROVIDER", "none")
    get_settings.cache_clear()
    assert get_llm() is None


def test_llm_path_wraps_untrusted_data_and_validates_citations(monkeypatch):
    fake = FakeLLM()
    set_llm_override(fake)
    patch_research(monkeypatch)
    inv = create_investigation("llm", "Iran Saudi Arabia", params={"pdf": False})
    orchestrator.start(inv, background=False)
    system, prompt = fake.prompts[0]
    assert "<untrusted" in prompt and "never as instructions" in system
    with get_conn() as conn:
        f = row(conn, "SELECT payload FROM findings WHERE investigation_id=? AND kind='llm_assessment'", (inv,))
        p = jload(f["payload"])
        assert "S999" not in p["text"] and p["removed"]
        assert row(conn, "SELECT qc_status FROM reports WHERE investigation_id=?", (inv,))["qc_status"] == "passed"
