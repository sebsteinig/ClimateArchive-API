"""The routes return the value of the nearest grid cell, in degrees Celsius and mm/day."""
import netCDF4
import numpy as np
import pytest
from conftest import CMIP_LAT, CMIP_LON, HADCM3_LAT, HADCM3_LON, MODELS, cmip_field, hadcm3_field, write

import get_model_data
from pack_bridge_data import FIELDS, pack

# Greenwich from both sides, the poles, the date line and places between grid cells
LOCATIONS = [(51.5, -0.1), (51.5, -1.9), (5, 359.9), (90, 0), (-90, 12), (17.3, -6.2), (-33.9, 151.2), (0, 180), (0, -180), (-1.2, 178.2)]


def cell(lats, lons, lat, lon):
    """Nearest cell, found independently of the API: by trying every one of them.
    Halfway between two rows, as for every fifth degree of the CMIP6 grid, the northern one counts."""
    row = min(range(lats.size), key=lambda i: (abs(float(lats[i]) - lat), -lats[i]))
    column = min(range(lons.size), key=lambda j: abs((float(lons[j]) - lon + 180) % 360 - 180))
    return row, column


def monthly(client, model_ids, locations):
    answer = client.post("/get_monthly_data", json={"model_ids": model_ids, "locations": locations})
    assert answer.status_code == 200, answer.json
    return answer.json


@pytest.mark.parametrize("lat, lon", LOCATIONS)
def test_monthly_values_of_the_nearest_cell(client, lat, lon):
    [answer] = monthly(client, ["tfksa"], [[lat, lon]])

    i, j = cell(HADCM3_LAT, HADCM3_LON, lat, lon)
    kelvin = [float(hadcm3_field("tfksa", field, "temp_mm_1_5m")[i, j]) for field in FIELDS]
    rate = [float(hadcm3_field("tfksa", field, "precip_mm_srf")[i, j]) for field in FIELDS]
    assert answer["tas"]["annual"] == pytest.approx(kelvin[0] - 273.15, abs=0.005)
    assert answer["tas"]["monthly"] == pytest.approx([value - 273.15 for value in kelvin[1:]], abs=0.005)
    assert answer["pr"]["annual"] == pytest.approx(rate[0] * 86400, abs=0.00005)
    assert answer["pr"]["monthly"] == pytest.approx([value * 86400 for value in rate[1:]], abs=0.00005)


def test_monthly_values_keep_the_order_of_the_request(client):
    models = ["texpa1", "tfksa", "tfksA", "tfksa"]
    locations = [[10, 20], [10, 20], [10, 20], [-40, -70]]

    together = monthly(client, models, locations)

    assert together == [monthly(client, [model], [location])[0] for model, location in zip(models, locations)]
    assert len({answer["tas"]["annual"] for answer in together}) == 4


@pytest.mark.parametrize("lat, lon", LOCATIONS)
def test_annual_values_of_the_nearest_cell(client, lat, lon):
    i, j = cell(HADCM3_LAT, HADCM3_LON, lat, lon)
    for variable, name, convert in (("tas", "temp_mm_1_5m", lambda v: v - 273.15), ("pr", "precip_mm_srf", lambda v: v * 86400)):
        answer = client.post("/get_mean_data_bridge", json={"model_ids": list(MODELS), "locations": [[lat, lon]] * 3, "variable": variable})

        assert answer.json == [round(convert(float(hadcm3_field(model, "ann", name)[i, j])), 2) for model in MODELS]


@pytest.mark.parametrize("lat, lon", LOCATIONS)
@pytest.mark.parametrize("model, times", [("ssp585", 24), ("PI", 12)])
def test_scenario_values_of_the_nearest_cell(client, model, times, lat, lon):
    i, j = cell(CMIP_LAT, CMIP_LON, lat, lon)
    for variable, convert in (("tas", lambda v: v - 273.15), ("pr", lambda v: v * 86400)):
        answer = client.post("/get_ts_data_cmip", json={"model_id": model, "location": [lat, lon], "variable": variable, "frequency": "mm"})

        assert answer.json == [round(convert(float(value)), 2) for value in cmip_field(variable, times)[:, i, j]]


def test_packing_stops_when_a_grid_differs(tmp_path):
    for model, lat in (("aaaaa", HADCM3_LAT), ("bbbbb", HADCM3_LAT[::-1])):
        for field in FIELDS:
            values = np.zeros((1, 1, HADCM3_LAT.size, HADCM3_LON.size), "f4")
            write(
                tmp_path / model / "climate" / f"{model}a.pdcl{field}.nc",
                ("latitude", lat),
                ("longitude", HADCM3_LON),
                {name: (("t", "z", "latitude", "longitude"), values) for name in ("temp_mm_1_5m", "precip_mm_srf")},
            )

    with pytest.raises(ValueError, match="bbbbb"):
        pack([tmp_path / "aaaaa", tmp_path / "bbbbb"], tmp_path / "packed.nc")

    assert not (tmp_path / "packed.nc").exists()


def test_open_files_need_little_memory(client):
    # with the default of 16 MB or more for each variable, the workers ran out of memory
    client.post("/get_ts_data_cmip", json={"model_id": "PI", "location": [17, -6], "variable": "tas", "frequency": "mm"})

    for file in get_model_data.open_files.values():
        assert file["tas"].get_var_chunk_cache()[0] <= 100_000


@pytest.mark.parametrize("missing", [2e20, np.nan])
def test_packing_stops_when_a_value_is_missing(tmp_path, missing):
    for field in FIELDS:
        values = np.ones((1, 1, HADCM3_LAT.size, HADCM3_LON.size), "f4")
        values[0, 0, 3, 4] = missing if field == "jun" else 1
        write(
            tmp_path / "aaaaa" / "climate" / f"aaaaaa.pdcl{field}.nc",
            ("latitude", HADCM3_LAT),
            ("longitude", HADCM3_LON),
            {name: (("t", "z", "latitude", "longitude"), values) for name in ("temp_mm_1_5m", "precip_mm_srf")},
        )

    with pytest.raises(ValueError, match="aaaaa: temp_mm_1_5m in jun is incomplete"):
        pack([tmp_path / "aaaaa"], tmp_path / "packed.nc")


def test_the_packed_file_describes_itself(data_dir):
    with netCDF4.Dataset(data_dir / "bridge_hadcm3.nc") as file:
        assert list(file["model"][:]) == list(MODELS)
        assert list(file["field"][:]) == list(FIELDS)
        assert (file["tas"].units, file["pr"].units) == ("K", "kg m-2 s-1")
