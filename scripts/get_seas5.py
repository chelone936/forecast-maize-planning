"""Download one SEAS5 file per year and keep going after a restart.

Years 2017-2025 are submitted first. 2026 is last. A file already on disk is not requested again.
Request ids are written to data/raw/seas5/requests.json before this process waits.
"""

import json
import logging
import sys

from agrisage_data.seas5 import (
    EVALUATION_YEARS,
    cds_client,
    check_downloaded_year,
    katumani_area,
    run_queue,
)
from agrisage_data.site import ROOT


def _dismiss_previous(client) -> None:
    """Drop the earlier one-variable jobs so they do not sit ahead of the yearly requests."""
    path = ROOT / "outputs" / "checks" / "seas5_jobs.json"
    if not path.is_file():
        return
    jobs = json.loads(path.read_text(encoding="utf-8"))
    dismissed = 0
    for row in jobs.values():
        request_id = str(row.get("id") or "")
        if not request_id:
            continue
        try:
            client.get_remote(request_id).delete()
            dismissed += 1
        except Exception as exc:
            logging.warning("Could not dismiss an old SEAS5 job: %s", exc.__class__.__name__)
    logging.info("Dismissed %s old single-variable jobs", dismissed)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    folder = ROOT / "data" / "raw" / "seas5"
    log_path = ROOT / "outputs" / "checks" / "seas5_combined.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    handle = logging.FileHandler(log_path, encoding="utf-8")
    handle.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    logging.getLogger().addHandler(handle)
    client = cds_client()
    _dismiss_previous(client)
    area = katumani_area()
    logging.info("SEAS5 area N,W,S,E = %s", area)
    counts = run_queue(
        client,
        EVALUATION_YEARS,
        folder,
        area=area,
        checker=check_downloaded_year,
        one_at_a_time=True,
    )
    logging.info("SEAS5 finished: %s", counts["by_year"])
    return 0 if counts["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
