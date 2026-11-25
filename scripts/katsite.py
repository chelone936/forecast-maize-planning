"""Shared settings. Site values live in config/site.yaml. This computer's paths live in config/local.yaml."""

from agrisage_data.site import load_local, load_site

_site = load_site()
SITE_NAME = _site["site_name"]
LAT = _site["lat"]
LON = _site["lon"]
YEARS = list(range(int(_site["study_years"][0]), int(_site["study_years"][1]) + 1))
LOCAL = load_local()
