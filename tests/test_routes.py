import pytest

from app import app

MONTHLY = "/get_monthly_data"
ANNUAL = "/get_mean_data_bridge"
SCENARIO = "/get_ts_data_cmip"

valid = {
    MONTHLY: {"model_ids": ["tfksa"], "locations": [[17, -6]]},
    ANNUAL: {"model_ids": ["tfksa"], "locations": [[17, -6]], "variable": "tas"},
    SCENARIO: {"model_id": "PI", "location": [17, -6], "variable": "tas", "frequency": "mm"},
}


def test_only_the_documented_routes_are_exposed():
    routes = {rule.rule for rule in app.url_map.iter_rules() if rule.endpoint != "static"}

    assert routes == {"/health", MONTHLY, ANNUAL, SCENARIO}


@pytest.mark.parametrize("route", valid)
def test_a_valid_request_is_answered(client, route):
    assert client.post(route, json=valid[route]).status_code == 200


@pytest.mark.parametrize("route", valid)
def test_cross_origin_headers_are_left_to_nginx(client, route):
    # nginx adds them to every answer. Browsers refuse an answer that has them twice.
    for answer in (client.post(route, json=valid[route], headers={"Origin": "https://climatearchive.org"}), client.options(route)):
        assert answer.status_code == 200
        assert "Access-Control-Allow-Origin" not in answer.headers


# 999.99 is what GPlates answers for a time before the crust at a location existed
IMPOSSIBLE = [[999.99, 999.99], [90.1, 0], [0, 361], [None, 0], ["17", "-6"], [True, 0], [17], [1, 2, 3], "17,-6", None]


@pytest.mark.parametrize("location", IMPOSSIBLE)
def test_impossible_locations_are_rejected(client, location):
    for route, key, value in ((MONTHLY, "locations", [location]), (ANNUAL, "locations", [location]), (SCENARIO, "location", location)):
        answer = client.post(route, json={**valid[route], key: value})

        assert answer.status_code == 400, route
        assert "location" in answer.json["error"]


def test_nan_is_rejected(client):
    answer = client.post(MONTHLY, data='{"model_ids": ["tfksa"], "locations": [[NaN, 0]]}', content_type="application/json")

    assert answer.status_code == 400


@pytest.mark.parametrize("model", ["nosuchmodel", "TFKSA", "../../etc/passwd", "", 5, None, ["tfksa"]])
def test_unknown_simulations_are_rejected(client, model):
    for route, key, value in ((MONTHLY, "model_ids", [model]), (ANNUAL, "model_ids", [model]), (SCENARIO, "model_id", model)):
        answer = client.post(route, json={**valid[route], key: value})

        assert answer.status_code == 400, route
        assert "model" in answer.json["error"]


@pytest.mark.parametrize("route", valid)
@pytest.mark.parametrize("body", ["", "no json", "[]", "null", "5", "{}"])
def test_malformed_requests_are_rejected(client, route, body):
    answer = client.post(route, data=body, content_type="application/json")

    assert answer.status_code == 400
    assert answer.json["error"]


@pytest.mark.parametrize("route", [MONTHLY, ANNUAL])
def test_lists_must_match_and_have_a_limit(client, route):
    for models, locations in ((["tfksa"], []), ([], []), (["tfksa"] * 501, [[17, -6]] * 501)):
        answer = client.post(route, json={**valid[route], "model_ids": models, "locations": locations})

        assert answer.status_code == 400
        assert answer.json["error"]


@pytest.mark.parametrize("change", [{"variable": "wind"}, {"variable": ["tas"]}, {"frequency": "dd"}, {"frequency": None}])
def test_unknown_variables_and_frequencies_are_rejected(client, change):
    assert client.post(SCENARIO, json={**valid[SCENARIO], **change}).status_code == 400


def test_a_missing_file_does_not_reveal_paths(client):
    # the test data has no annual scenario files
    answer = client.post(SCENARIO, json={**valid[SCENARIO], "frequency": "ym"})

    assert answer.status_code == 500
    assert set(answer.json) == {"error"}
    assert ".nc" not in answer.json["error"]


def test_health(client):
    answer = client.get("/health")

    assert answer.status_code == 200
    assert answer.json["status"] in ("healthy", "degraded")
