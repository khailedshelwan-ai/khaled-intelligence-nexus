"""Test fixtures. All network access is replaced by SYNTHETIC fixtures (clearly labelled).
The database is PostgreSQL + pgvector (TEST_DATABASE_URL)."""
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TOKEN_ADMIN = "test-admin-token-0123456789abcdef"
TOKEN_VIEWER = "test-viewer-token-0123456789abcdef"


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", os.environ.get("TEST_DATABASE_URL", "postgresql://kin:kin@127.0.0.1:5432/kin_test"))
    monkeypatch.setenv("KOSINT_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("KOSINT_API_KEYS", f"{TOKEN_ADMIN}:admin,{TOKEN_VIEWER}:viewer")
    monkeypatch.setenv("KOSINT_LLM_PROVIDER", "none")
    monkeypatch.setenv("KOSINT_RATE_LIMIT_PER_MIN", "1000")
    monkeypatch.setenv("SUPABASE_JWT_SECRET", "")
    monkeypatch.setenv("KIN_REQUIRE_PUBLISH_APPROVAL", "false")
    from app.agents import orchestrator
    from app.config import get_settings
    from app.db import get_conn, reset_migration_cache, truncate_all
    from app.llm.adapter import set_llm_override

    get_settings.cache_clear()
    reset_migration_cache()
    set_llm_override(None)
    orchestrator._running.clear()
    with get_conn() as conn:
        truncate_all(conn)
    yield
    get_settings.cache_clear()
    reset_migration_cache()
    set_llm_override(None)
    orchestrator._running.clear()


# ---- SYNTHETIC test corpus (fictional wording about real actors; not real reporting) ----
SYNTHETIC_DOCS = [
    dict(url="https://www.reuters.com/world/synthetic-1", title="SYNTHETIC: Saudi Arabia urges restraint after Iran strike threat",
         content=("RIYADH, Nov 10 (Reuters) - Saudi Arabia urged restraint on Monday after Iran threatened to strike United States bases in the Gulf, the Saudi foreign ministry said. "
                  "Saudi Foreign Minister Faisal bin Farhan met Iranian Foreign Minister Abbas Araghchi in Riyadh on Monday to discuss de-escalation. "
                  "Officials said 12 drones were intercepted over the Strait of Hormuz. The Houthis attacked a tanker in the Red Sea, according to the US Central Command. "
                  "Oman mediated indirect talks between Iran and the United States earlier this month.") * 1,
         published_at="2026-11-10T09:00:00+00:00", publisher_hint="Reuters"),
    dict(url="https://www.msn.com/en-us/news/synthetic-copy", title="SYNTHETIC copy: Saudi Arabia urges restraint after Iran strike threat",
         content=("RIYADH, Nov 10 (Reuters) - Saudi Arabia urged restraint on Monday after Iran threatened to strike United States bases in the Gulf, the Saudi foreign ministry said. "
                  "Saudi Foreign Minister Faisal bin Farhan met Iranian Foreign Minister Abbas Araghchi in Riyadh on Monday to discuss de-escalation. "
                  "Officials said 12 drones were intercepted over the Strait of Hormuz. The Houthis attacked a tanker in the Red Sea, according to the US Central Command. "
                  "Oman mediated indirect talks between Iran and the United States earlier this month. Reporting by a synthetic correspondent."),
         published_at="2026-11-10T10:00:00+00:00", publisher_hint="Reuters"),
    dict(url="https://www.bbc.co.uk/news/synthetic-2", title="SYNTHETIC: Gulf states call for calm as Iran and US trade threats",
         content=("Saudi Arabia called for restraint on Monday after Iran threatened to strike US bases in the Gulf. "
                  "The Saudi foreign minister met Iranian Foreign Minister Abbas Araghchi in Riyadh on Monday for talks on de-escalation. "
                  "Officials said 30 drones were intercepted over the Strait of Hormuz overnight. "
                  "Qatar welcomed the meeting and said diplomacy remained the only path. The Pentagon deployed additional forces to the region."),
         published_at="2026-11-10T12:00:00+00:00", publisher_hint=None),
    dict(url="https://www.aljazeera.com/news/synthetic-3", title="SYNTHETIC: Iran denies plan to strike US bases",
         content=("Iran denied on Tuesday that it planned to strike United States bases in the Gulf, Iranian Foreign Ministry spokesman Esmaeil Baghaei said. "
                  "Iran did not threaten to strike US bases, Baghaei said, accusing Washington of escalation. "
                  "The Islamic Revolutionary Guard Corps warned Israel against any attack on Iranian nuclear facilities at Fordow."),
         published_at="2026-11-11T08:00:00+00:00", publisher_hint=None),
    dict(url="https://www.aljazeera.net/news/synthetic-4", title="اختباري: السعودية تدعو إلى ضبط النفس",
         content=("دعت المملكة العربية السعودية يوم الاثنين إلى ضبط النفس بعد تهديد إيران بضرب قواعد أمريكية في الخليج. "
                  "والتقى وزير الخارجية السعودي الأمير فيصل بن فرحان نظيره الإيراني عباس عراقجي في الرياض لبحث خفض التصعيد. "
                  "وقال المتحدث باسم الخارجية الإيرانية إسماعيل بقائي إن طهران لا تسعى إلى الحرب."),
         published_at="2026-11-10T13:00:00+00:00", publisher_hint=None),
]
