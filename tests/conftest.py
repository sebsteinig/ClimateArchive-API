"""Small synthetic data files on the real grids. Every cell has its own value, so a wrong cell is noticed."""
import netCDF4
import numpy as np
import pytest

import get_model_data
from pack_bridge_data import FIELDS, pack

HADCM3_LAT = np.arange(90, -91, -2.5, dtype="f4")
HADCM3_LON = np.arange(0, 360, 3.75, dtype="f4")
CMIP_LAT = np.arange(-89.375, 90, 1.25, dtype="f4")
CMIP_LON = np.arange(0, 360, 1.875, dtype="f4")

# IDs that differ only by upper and lower case exist in the real data
MODELS = ("tfksa", "tfksA", "texpa1")


def hadcm3_field(model, field, variable):
    """Kelvin or kg/m2/s"""
    cells = np.arange(HADCM3_LAT.size * HADCM3_LON.size).reshape(HADCM3_LAT.size, HADCM3_LON.size)
    number = cells / 100 + FIELDS.index(field) * 0.25 + MODELS.index(model) * 100
    return (200 + number if variable == "temp_mm_1_5m" else number * 1e-6).astype("f4")


def cmip_field(variable, times):
    cells = np.arange(CMIP_LAT.size * CMIP_LON.size).reshape(1, CMIP_LAT.size, CMIP_LON.size)
    number = cells / 100 + np.arange(times).reshape(-1, 1, 1) / 10
    return (200 + number if variable == "tas" else number * 1e-7).astype("f4")


def write(path, lat, lon, fields, **storage):
    path.parent.mkdir(parents=True, exist_ok=True)
    with netCDF4.Dataset(path, "w") as file:
        for name, values in (lat, lon):
            file.createDimension(name, values.size)
            file.createVariable(name, "f4", (name,))[:] = values
        for name, (dimensions, values) in fields.items():
            for dimension, size in zip(dimensions, values.shape):
                if dimension not in file.dimensions:
                    file.createDimension(dimension, size)
            variable = file.createVariable(name, "f4", dimensions, **storage)
            variable[:] = values
            # as in the original files, where the noted range is narrower than that of the data
            variable.valid_min, variable.valid_max = np.percentile(values, [10, 90]).astype("f4")


@pytest.fixture(scope="session")
def data_dir(tmp_path_factory):
    root = tmp_path_factory.mktemp("data")
    originals = tmp_path_factory.mktemp("originals")
    for number, model in enumerate(MODELS):
        for field in FIELDS:
            # one folder per number, as the disk of a Mac cannot tell tfksa from tfksA
            write(
                originals / str(number) / model / "climate" / f"{model}a.pdcl{field}.nc",
                ("latitude", HADCM3_LAT),
                ("longitude", HADCM3_LON),
                {
                    "temp_mm_1_5m": (("t", "ht", "latitude", "longitude"), hadcm3_field(model, field, "temp_mm_1_5m")[None, None]),
                    "precip_mm_srf": (("t", "surface", "latitude", "longitude"), hadcm3_field(model, field, "precip_mm_srf")[None, None]),
                },
            )
    pack([originals / str(number) / model for number, model in enumerate(MODELS)], root / "bridge_hadcm3.nc")

    for variable in ("tas", "pr"):
        for period, times in (("PI_192_ave.mean.1850-1900.mm", 12), ("ssp585_192_ave.runmean.2000-2100.mm", 24)):
            write(
                root / "cmip6" / f"{variable}_mon_mod_{period}.nc",
                ("lat", CMIP_LAT),
                ("lon", CMIP_LON),
                {variable: (("time", "lat", "lon"), cmip_field(variable, times))},
                chunksizes=(1, CMIP_LAT.size, CMIP_LON.size),  # as in the original files
            )
    return root


@pytest.fixture
def client(data_dir, monkeypatch):
    from app import app

    monkeypatch.setattr(get_model_data, "DATA_DIR", data_dir)
    yield app.test_client()
    get_model_data.close_files()
