# ClimateArchive-API

Flask (Python) API that returns climate model data for single locations. It is used by [climatearchive.org](https://climatearchive.org) and runs at `https://data.climatearchive.org/api/`.

## Routes

All data routes take a `POST` request with a JSON body. Temperature is in °C, precipitation in mm/day. Locations are `[latitude, longitude]`, with longitudes from -180 to 180 or 0 to 360. The value is that of the nearest grid cell.

| Route | Body | Answer |
|---|---|---|
| `/get_monthly_data` | `model_ids`, `locations` | For each pair: `{"tas": {"annual": …, "monthly": [12 values]}, "pr": {…}}` |
| `/get_mean_data_bridge` | `model_ids`, `locations`, `variable` | Annual mean for each pair |
| `/get_ts_data_cmip` | `model_id`, `location`, `variable`, `frequency` | Time series of a CMIP6 scenario |
| `/health` (`GET`) | | Status and memory of the server |

- `model_ids` and `locations` are lists of the same length, with up to 500 entries. IDs are those of the HadCM3 simulations of Valdes et al. (2021) and are case-sensitive.
- `variable` is `tas` (near-surface air temperature) or `pr` (precipitation).
- `model_id` is `ssp126`, `ssp245`, `ssp370`, `ssp585` or `PI`. Scenario values are 20-year means that end in each of the years 2000 to 2100. `PI` is the mean of 1850 to 1900.
- `frequency` is `mm` (monthly) or `ym` (yearly).

```
curl -X POST -H 'Content-Type: application/json' \
  -d '{"model_ids": ["tfksa"], "locations": [[51.5, -2.6]]}' \
  https://data.climatearchive.org/api/get_monthly_data
```

Errors have a matching HTTP status and the body `{"error": "…"}`. Cross-origin headers are added by nginx, not by the API.

## Data

The container expects the data in `/data`:

- `bridge_hadcm3.nc`: all HadCM3 simulations in one file, made with `python pack_bridge_data.py <folder with one folder per simulation> <output file>`
- `cmip6/`: CMIP6 multi-model means

## Development

```
pip install -r requirements-dev.txt
python -m pytest
DATA_DIR=/path/to/data python app.py
```

## Deployment

Every push to `main` is tested, built and stored on Docker Hub under its short commit hash. It does not go live by itself. On the server:

```
~/scripts/deploy_api.sh <commit>
```

An older version is started the same way. `monitor_api_health.sh` runs every minute and restarts the container if it does not answer.
