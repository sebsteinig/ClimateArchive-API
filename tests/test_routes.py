from app import app


def test_only_the_documented_routes_are_exposed():
    routes = {rule.rule for rule in app.url_map.iter_rules() if rule.endpoint != "static"}

    assert routes == {"/health", "/get_mean_data_bridge", "/get_ts_data_cmip"}
