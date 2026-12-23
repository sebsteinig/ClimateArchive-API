"""API of climatearchive.org: climate model data for single locations. See README.md for the routes."""
import logging
import math
import time

import psutil
from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException

import get_model_data as data

MAX_LOCATIONS = 500
VARIABLES = ("tas", "pr")
FREQUENCIES = ("mm", "ym")

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
logger = logging.getLogger("climate_api")

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 200_000


class BadRequest(Exception):
    """The request cannot be answered. The message is sent to the user."""


@app.errorhandler(BadRequest)
def bad_request(error):
    return jsonify({"error": str(error)}), 400


@app.errorhandler(Exception)
def server_error(error):
    if isinstance(error, HTTPException):
        return jsonify({"error": error.description}), error.code
    # details such as file paths belong in the log only
    logger.exception("Request to %s failed", request.path)
    return jsonify({"error": "The data could not be read"}), 500


@app.before_request
def refuse_when_out_of_memory():
    request.start_time = time.time()
    if psutil.virtual_memory().percent > 95:
        logger.error("Memory almost full, request refused")
        return jsonify({"error": "Server is under heavy load, please try again later", "status": "overloaded"}), 503


@app.after_request
def log_request(response):
    if request.path != "/health":
        logger.info("%s %s %s in %.3f s", request.method, request.path, response.status_code, time.time() - request.start_time)
    return response


#########################################################################################
# Checks of the input
#########################################################################################

def read_request(*keys):
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or not all(key in body for key in keys):
        raise BadRequest(f"The request must be JSON with these keys: {', '.join(keys)}")
    return [body[key] for key in keys]


def one_of(options, value, name):
    if not isinstance(value, str) or value not in options:
        raise BadRequest(f"Unknown {name}. Supported are: {', '.join(options)}")


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def check_location(location):
    if not isinstance(location, list) or len(location) != 2 or not all(map(is_number, location)):
        raise BadRequest("A location must be a list of two numbers: latitude and longitude")
    lat, lon = location
    if abs(lat) > 90 or abs(lon) > 360:
        raise BadRequest(f"There is no location with latitude {lat} and longitude {lon}")


def check_simulations(model_ids, locations):
    if not isinstance(model_ids, list) or not isinstance(locations, list) or len(model_ids) != len(locations):
        raise BadRequest("model_ids and locations must be lists of the same length")
    if not 0 < len(model_ids) <= MAX_LOCATIONS:
        raise BadRequest(f"model_ids and locations must have between 1 and {MAX_LOCATIONS} entries")
    for location in locations:
        check_location(location)
    for model in model_ids:
        if not isinstance(model, str) or model not in data.simulations():
            raise BadRequest(f"Unknown model_id: {str(model)[:50]}")


#########################################################################################
# Routes
#########################################################################################

@app.get("/health")
def health():
    memory = psutil.virtual_memory()
    megabytes = 1024 * 1024
    return jsonify({
        "status": "healthy" if memory.percent < 80 else "degraded",
        "memory": {
            "percent": memory.percent,
            "used_mb": round(memory.used / megabytes, 2),
            "total_mb": round(memory.total / megabytes, 2),
            "available_mb": round(memory.available / megabytes, 2),
        },
        "timestamp": time.time(),
        "api_version": "2.0.0",
    })


@app.post("/get_monthly_data")
def get_monthly_data():
    model_ids, locations = read_request("model_ids", "locations")
    check_simulations(model_ids, locations)
    return jsonify(data.monthly_data(model_ids, locations))


@app.post("/get_mean_data_bridge")
def get_mean_data_bridge():
    model_ids, locations, variable = read_request("model_ids", "locations", "variable")
    one_of(VARIABLES, variable, "variable")
    check_simulations(model_ids, locations)
    return jsonify(data.annual_data(model_ids, locations, variable))


@app.post("/get_ts_data_cmip")
def get_ts_data_cmip():
    model_id, location, variable, frequency = read_request("model_id", "location", "variable", "frequency")
    one_of(data.SCENARIOS, model_id, "model_id")
    one_of(VARIABLES, variable, "variable")
    one_of(FREQUENCIES, frequency, "frequency")
    check_location(location)
    return jsonify(data.scenario_data(model_id, location, variable, frequency))


if __name__ == "__main__":
    # for development only, the container runs gunicorn
    app.run(port=4000, debug=True)
