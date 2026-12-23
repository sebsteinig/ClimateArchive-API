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

HADCM3 = "bridge_hadcm3.nc"
SCENARIOS = ("ssp126", "ssp245", "ssp370", "ssp585", "PI")
# decimal places of the monthly route; dry places need more for changes in percent
DECIMALS = {"tas": 2, "pr": 4}


# Read only the requested cell. By default, the library loads and keeps the maps of all time steps,
# which is slower and needs more than 500 MB per process.
netCDF4.set_chunk_cache(size=1000)

# Files stay open until the process ends. Do not limit the size of this cache: on Linux, the
# netCDF library crashes the process when Python itself closes a file that is no longer used.
open_files = {}


def open_file(name):
    if name not in open_files:
        file = netCDF4.Dataset(DATA_DIR / name)
        file.set_auto_mask(False)
        open_files[name] = file
    return open_files[name]


def close_files():
    for name in list(open_files):
        open_files.pop(name).close()
    simulations.cache_clear()
    grid.cache_clear()


@lru_cache(maxsize=None)
def grid(name):
    file = open_file(name)
    return file["lat"][:].astype(float), file["lon"][:].astype(float)


@lru_cache(maxsize=None)
def simulations():
    """Position of each HadCM3 simulation in the packed file"""
    return {model: number for number, model in enumerate(open_file(HADCM3)["model"][:])}


def nearest_cell(name, lat, lon):
    lats, lons = grid(name)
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
    file = open_file(HADCM3)
    results = []
    for model, (lat, lon) in zip(model_ids, locations):
        cell = (simulations()[model], *nearest_cell(HADCM3, lat, lon))
        result = {}
        for variable, decimals in DECIMALS.items():
            annual, *monthly = convert(file[variable][cell], variable, decimals)
            result[variable] = {"annual": annual, "monthly": monthly}
        results.append(result)
    return results


def annual_data(model_ids, locations, variable):
    """Annual mean for each pair of simulation and location"""
    file = open_file(HADCM3)
    values = [
        file[variable][(simulations()[model], *nearest_cell(HADCM3, lat, lon), 0)]
        for model, (lat, lon) in zip(model_ids, locations)
    ]
    return convert(np.array(values), variable, 2)


def scenario_data(model_id, location, variable, frequency):
    """Time series of a CMIP6 scenario: 20-year means that end in each of the years 2000 to 2100.
    'PI' is the mean of 1850 to 1900."""
    period = "mean.1850-1900" if model_id == "PI" else "runmean.2000-2100"
    name = f"cmip6/{variable}_mon_mod_{model_id}_192_ave.{period}.{frequency}.nc"
    row, column = nearest_cell(name, *location)
    return convert(open_file(name)[variable][:, row, column], variable, 2)
