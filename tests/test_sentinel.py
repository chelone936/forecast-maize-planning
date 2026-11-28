"""The forecast cut: agents never see satellite dates from 1 September onward."""

import pandas as pd

from agrisage_data.sentinel import available_to_agents


def test_available_to_agents_drops_the_issue_date_and_after():
    frame = pd.DataFrame({
        "date": ["2015-08-31", "2015-09-01", "2015-10-15"],
        "ndvi": [0.2, 0.4, 0.6],
    })
    kept = available_to_agents(frame, 2015)
    assert list(pd.to_datetime(kept["date"]).dt.strftime("%Y-%m-%d")) == ["2015-08-31"]
