"""Read values of single grid cells from the model data.

The data live outside the container, which has them mounted as DATA_DIR:

    bridge_hadcm3.nc    all HadCM3 simulations, made with pack_bridge_data.py
    cmip6/*.nc          CMIP6 multi-model means
"""
import os
from functools import lru_cache
from pathlib import Path

import netCDF4
import numpy as np

DATA_DIR = Path(os.environ.get("DATA_DIR", "/data"))

SCENARIOS = ("ssp126", "ssp245", "ssp370", "ssp585", "PI")
# decimal places of the monthly route; dry places need more for changes in percent
DECIMALS = {"tas": 2, "pr": 4}


@lru_cache(maxsize=None)
def open_file(name):
    file = netCDF4.Dataset(DATA_DIR / name)
    file.set_auto_mask(False)
    return file


@lru_cache(maxsize=None)
def simulations():
    """Position of each HadCM3 simulation in the packed file"""
    return {model: number for number, model in enumerate(open_file("bridge_hadcm3.nc")["model"][:])}


def nearest_cell(file, lat, lon):
    lats, lons = file["lat"][:].astype(float), file["lon"][:].astype(float)
    distance = np.abs(lats - lat)
    # halfway between two rows: use the northern one
    row = max(np.flatnonzero(distance == distance.min()), key=lambda i: lats[i])
    # the grid starts at Greenwich, so the first column is also the neighbour of the last one
    column = np.argmin(np.abs((lons - lon + 180) % 360 - 180))
    return row, column


def convert(values, variable, decimals):
    """From K to degrees Celsius, or from kg/m2/s to mm/day"""
    values = values.astype(float)
    values = values - 273.15 if variable == "tas" else values * 86400
    return [round(value, decimals) for value in values.tolist()]


def monthly_data(model_ids, locations):
    """Annual and monthly means of both variables, for each pair of simulation and location"""
    file = open_file("bridge_hadcm3.nc")
    results = []
    for model, (lat, lon) in zip(model_ids, locations):
        cell = (simulations()[model], *nearest_cell(file, lat, lon))
        result = {}
        for variable, decimals in DECIMALS.items():
            annual, *monthly = convert(file[variable][cell], variable, decimals)
            result[variable] = {"annual": annual, "monthly": monthly}
        results.append(result)
    return results


def annual_data(model_ids, locations, variable):
    """Annual mean for each pair of simulation and location"""
    file = open_file("bridge_hadcm3.nc")
    values = [
        file[variable][(simulations()[model], *nearest_cell(file, lat, lon), 0)]
        for model, (lat, lon) in zip(model_ids, locations)
    ]
    return convert(np.array(values), variable, 2)


def scenario_data(model_id, location, variable, frequency):
    """Time series of a CMIP6 scenario: 20-year means that end in each of the years 2000 to 2100.
    'PI' is the mean of 1850 to 1900."""
    period = "mean.1850-1900" if model_id == "PI" else "runmean.2000-2100"
    file = open_file(f"cmip6/{variable}_mon_mod_{model_id}_192_ave.{period}.{frequency}.nc")
    row, column = nearest_cell(file, *location)
    return convert(file[variable][:, row, column], variable, 2)
