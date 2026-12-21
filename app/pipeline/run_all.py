"""One weekly pass of the whole engine: collect -> group -> SoV -> content -> export.

Every step is idempotent, so running this again the same day updates data instead
of duplicating it. Used by the scheduler and the manual /run endpoint.
"""

from __future__ import annotations

import logging
from datetime import date

from sqlalchemy.orm import Session

from app.collectors.runner import collect_all
from app.collectors.competitors import collect as collect_websites
from app.config import get_settings
from app.pipeline.citations import measure
from app.exports import export_all
from app.pipeline.content import build_content_drafts
from app.pipeline.grouping import build_groups
from app.pipeline.sov import run_sov

logger = logging.getLogger(__name__)


def run_full_pipeline(db: Session) -> dict:
    run_date = date.today().isoformat()
    logger.info("pipeline start %s", run_date)

    result: dict = {"run_date": run_date}
    result["collect"] = collect_all(db)
    result["websites"] = collect_websites()
    result["grouping"] = build_groups(db)
    result["sov"] = run_sov(db, run_date=run_date)
    if get_settings().enable_citation_runs:
        result["citations"] = measure()
    if get_settings().advanced_batch_size:
        from app.pipeline.advanced import measure as measure_products
        result["advanced"] = measure_products(get_settings().advanced_batch_size)
    result["content"] = build_content_drafts(db)
    result["exports"] = export_all(db)

    from app.dashboard import export_assessment
    result["exports"]["assessment"] = export_assessment(db)
    logger.info("pipeline done %s", run_date)
    return result
