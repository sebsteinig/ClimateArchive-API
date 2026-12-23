"""Pack the climatologies of all HadCM3 simulations into the one file that the API reads.

    python pack_bridge_data.py <folder with one folder per simulation> <output file>

The original files are only read. Values are copied unchanged, in their original units.
"""
import os
import sys
from pathlib import Path

import netCDF4
import numpy as np

FIELDS = ("ann", "jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")

# name in the API: (name in the original files, unit)
# The original files say "kg m-2" for precipitation, but their title and values are a rate per second.
VARIABLES = {"tas": ("temp_mm_1_5m", "K"), "pr": ("precip_mm_srf", "kg m-2 s-1")}


def read_simulation(folder):
    """Returns the grid and, for each variable, an array of field x latitude x longitude"""
    model = folder.name
    grid, values = None, {name: [] for name in VARIABLES}
    for field in FIELDS:
        with netCDF4.Dataset(folder / "climate" / f"{model}a.pdcl{field}.nc") as file:
            # valid_max in the files is lower than some of their values, which would be masked
            file.set_auto_mask(False)
            this_grid = (np.asarray(file["latitude"][:]), np.asarray(file["longitude"][:]))
            grid = grid or this_grid
            if not same_grid(grid, this_grid):
                raise ValueError(f"{model}: the grid of {field} differs from the other months")
            for name, (original, _) in VARIABLES.items():
                data = file[original][:].squeeze().astype("f4")
                # missing values are marked with 2e20
                if data.shape != (grid[0].size, grid[1].size) or not (np.abs(data) < 1e10).all():
                    raise ValueError(f"{model}: {original} in {field} is incomplete")
                values[name].append(data)
    return grid, {name: np.stack(fields) for name, fields in values.items()}


def same_grid(one, other):
    return all(np.array_equal(a, b) for a, b in zip(one, other))


def pack(folders, output):
    # write under a temporary name, so that the output is always complete
    output = Path(output)
    temporary = output.with_name(output.name + ".tmp")
    grid = None
    try:
        with netCDF4.Dataset(temporary, "w") as packed:
            for number, folder in enumerate(folders):
                this_grid, values = read_simulation(Path(folder))
                if grid is None:
                    grid = this_grid
                    create(packed, [Path(folder).name for folder in folders], grid)
                if not same_grid(grid, this_grid):
                    raise ValueError(f"{Path(folder).name}: the grid differs from the other simulations")
                for name, data in values.items():
                    packed[name][number] = np.moveaxis(data, 0, -1)
        os.replace(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)


def create(packed, models, grid):
    packed.title = "Climatologies of the HadCM3 simulations of Valdes et al. (2021)"
    packed.createDimension("model", len(models))
    packed.createDimension("field", len(FIELDS))
    packed.createVariable("model", str, ("model",))[:] = np.array(models, dtype=object)
    packed.createVariable("field", str, ("field",))[:] = np.array(FIELDS, dtype=object)
    for name, values, unit in (("lat", grid[0], "degrees_north"), ("lon", grid[1], "degrees_east")):
        packed.createDimension(name, values.size)
        variable = packed.createVariable(name, "f4", (name,))
        variable.units = unit
        variable[:] = values
    for name, (original, unit) in VARIABLES.items():
        # all fields of a location are next to each other, so the API reads them in one go
        variable = packed.createVariable(name, "f4", ("model", "lat", "lon", "field"), contiguous=True)
        variable.units = unit
        variable.original_name = original


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    simulations = sorted(folder for folder in Path(sys.argv[1]).iterdir() if folder.is_dir())
    pack(simulations, sys.argv[2])
    print(f"Packed {len(simulations)} simulations into {sys.argv[2]}")
