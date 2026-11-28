import pytest

from dead_stock import data, history, pipeline


@pytest.fixture(scope="session")
def tables():
    return data.load_sample()


@pytest.fixture(scope="session")
def truth():
    return data.load_sample(truth=True)


@pytest.fixture(scope="session")
def panel(tables):
    return history.daily(tables)


@pytest.fixture(scope="session")
def categories(tables):
    return tables["product_data"].set_index("product_id")["category"]


@pytest.fixture(scope="session")
def result(tables, truth):
    rate = data.shop_settings(folder=data.SAMPLE_DIR)["holding_cost_rate"]
    return pipeline.run(data.REPORT_SEED, tables=tables, truth=truth, holding_cost_rate=rate)
