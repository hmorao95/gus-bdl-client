"""This module tests :class:`gusbdl.BDLClient`, against recorded and synthetic answers."""

from __future__ import annotations  # For postponed evaluation of annotations

import logging  # For the DEBUG level and the package logger
import warnings  # For turning warnings into errors

import pandas as pd  # For expected timestamps and missing values
import pytest  # For approx and raises
import requests  # For a caller's own session
import responses  # For mocking the BDL API
from wrapkit.http import RateLimitError  # For the rate-limit error

from gusbdl import (
    ANONYMOUS_LIMIT,  # For the anonymous limit
    REGISTERED_LIMIT,  # For the registered limit
    BDLClient,  # For the client under test
    BDLHTTPError,  # For the HTTP error
    BlockedError,  # For the blocked-answer error
    NotFoundError,  # For the not-found error
    QuotaExceededError,  # For the quota error
)
from gusbdl.client import (
    CLIENT_ID_ENV,  # For the API key's environment variable name
    USER_AGENT,  # For the client's User-Agent
    _error_detail,  # For reading error answers
    _frame,  # For building frames
    _results,  # For reading results
    _retry_seconds,  # For reading Retry-After
    _var_ids,  # For checking variable ids
    _with_name,  # For adding variable names
    _with_teryt,  # For adding TERYT codes
)
from tests.conftest import (
    BASE,  # For the API base URL
    KRAKOWSKI,  # For the Krakowski unit id
    POPULATION,  # For the population variable id
    add_measures,  # For registering the measures answer
    add_route,  # For registering mocked answers
    last_page,  # For trimming paged answers
    load,  # For loading recorded answers
    query,  # For the exact query of a request
)

# The example key of the BDL methods description, not a real one.
FAKE_ID = "1A6B2AB1-0DF0-4DAC-74A3-07D7C07FC3BE"


# -- configuration -------------------------------------------------------------


def test_bad_language():
    """This function checks that only ``en`` and ``pl`` are accepted."""
    with pytest.raises(ValueError, match="lang must be"):
        BDLClient(lang="de")


def test_anonymous_by_default(client):
    """This function checks that without a key the client uses the anonymous limits."""
    assert not client.registered
    assert client.limit is ANONYMOUS_LIMIT
    assert ANONYMOUS_LIMIT.interval == pytest.approx(9.0)
    assert repr(client) == "BDLClient(lang='en', registered=False)"


def test_key_from_environment(monkeypatch):
    """This function checks that the key is read from GUS_BDL_CLIENT_ID and switches to the higher limits."""
    monkeypatch.setenv(CLIENT_ID_ENV, FAKE_ID)
    client = BDLClient()
    assert client.registered
    assert client.limit is REGISTERED_LIMIT
    assert REGISTERED_LIMIT.interval == pytest.approx(1.8)
    assert FAKE_ID not in repr(client)


def test_too_fast_is_refused():
    """This function checks that a rate above the limit raises RateLimitError."""
    with pytest.raises(RateLimitError):
        BDLClient(requests_per_second=1.0)


def test_key_rules(monkeypatch):
    """This function checks that an empty client_id ignores the environment; a blank key is no key."""
    monkeypatch.setenv(CLIENT_ID_ENV, FAKE_ID)
    assert not BDLClient(client_id="").registered
    assert BDLClient(client_id=f"  {FAKE_ID} ")._api_key == FAKE_ID
    monkeypatch.setenv(CLIENT_ID_ENV, "   ")
    assert not BDLClient().registered


def test_registered_rate():
    """This function checks that with a key the client may go as fast as the registered limit."""
    with pytest.raises(RateLimitError):
        BDLClient(requests_per_second=0.5)
    client = BDLClient(client_id=FAKE_ID, requests_per_second=0.5)
    assert client._throttle.interval == pytest.approx(2.0)


def test_close_keeps_a_callers_session():
    """This function checks that a session passed in is not closed by the client."""
    session = requests.Session()
    with BDLClient(session=session) as client:
        assert client._session is session
    assert not client._owns_session


@responses.activate
def test_key_sent_as_header_and_never_logged(caplog):
    """This function checks that the key goes out as X-ClientId and is masked in the log."""
    route = add_route("levels", "levels", params=query())
    client = BDLClient(client_id=FAKE_ID)
    with caplog.at_level(logging.DEBUG, logger="gusbdl"):
        client.levels()
        logging.getLogger("gusbdl").debug("key %s", FAKE_ID)
    sent = route.calls[0].request
    assert sent.headers["X-ClientId"] == FAKE_ID
    assert sent.headers["User-Agent"] == USER_AGENT
    assert FAKE_ID not in str(sent.url)
    assert FAKE_ID not in caplog.text
    assert "key ***" in caplog.text


@responses.activate
def test_anonymous_sends_no_key(client):
    """This function checks that an anonymous client sends no X-ClientId header."""
    route = add_route("levels", "levels", params=query())
    client.levels()
    assert route.calls[0].request.headers.get("X-ClientId") is None


@responses.activate
def test_own_user_agent_and_encoded_log_line(caplog):
    """This function checks that the client's User-Agent wins over a session's; the query is logged encoded."""
    route = add_route(
        "subjects/search",
        "synthetic_subjects_g7",
        params=query([("name", "ludność")], page=0),
    )
    session = requests.Session()
    session.headers["User-Agent"] = "custom/1.0"
    client = BDLClient(session=session, client_id="")
    with caplog.at_level(logging.DEBUG, logger="gusbdl"):
        client.search_subjects("ludność")
    assert route.calls[0].request.headers["User-Agent"] == USER_AGENT
    assert (
        "GET subjects/search name=ludno%C5%9B%C4%87&page-size=100&page=0"
        "&format=json&lang=en" in caplog.text
    )


@responses.activate
def test_throttle_spaces_requests(client, wrapkit_sleeps):
    """This function checks that consecutive requests wait for the anonymous spacing (9 s)."""
    add_route("levels", "levels", params=query())
    client.levels()
    client.levels()
    assert wrapkit_sleeps
    assert wrapkit_sleeps[-1] == pytest.approx(9.0, abs=0.5)


# -- errors --------------------------------------------------------------------


@responses.activate
def test_not_found(client):
    """This function checks that an unknown id raises NotFoundError with the API's message and code."""
    add_route("variables/999999999", "error_not_found", status=404)
    with pytest.raises(NotFoundError, match="The resource does not exist") as info:
        client.variable(999999999)
    assert info.value.status_code == 404
    assert info.value.error_code == 3


@responses.activate
def test_validation_error(client):
    """This function checks that a refused parameter raises BDLHTTPError with the API's message."""
    add_route("levels", "error_page_size", status=412)
    with pytest.raises(BDLHTTPError, match="pageSize") as info:
        client.levels()
    assert info.value.error_code == 8
    assert not isinstance(info.value, NotFoundError)


@responses.activate
def test_quota_is_not_retried(client):
    """This function checks that HTTP 429 raises QuotaExceededError at once, with the Retry-After."""
    route = add_route(
        "levels", "error_quota", status=429, headers={"Retry-After": "21724 sec"}
    )
    with pytest.raises(QuotaExceededError, match="1000 per 12 h") as info:
        client.levels()
    assert info.value.retry_after == 21724
    assert "6.0 h" in str(info.value)
    assert route.call_count == 1


@responses.activate
def test_short_quota_wait(client):
    """This function checks that a short Retry-After is shown in seconds; a missing one is left out."""
    add_route(
        "levels", {"errorResult": "slow down"}, status=429, headers={"Retry-After": "2"}
    )
    with pytest.raises(QuotaExceededError, match="Retry in 2 s"):
        client.levels()
    assert str(QuotaExceededError("x")).startswith(
        "BDL request quota exceeded: x A free"
    )


@responses.activate
def test_html_page_is_blocked(client):
    """This function checks that an HTML answer (a challenge or block page) raises BlockedError."""
    responses.add(
        responses.GET,
        f"{BASE}/levels",
        body="<html>Just a moment...</html>",
        status=403,
        content_type="text/html",
    )
    with pytest.raises(BlockedError, match="HTML page"):
        client.levels()


@responses.activate
def test_server_error_is_retried(client):
    """This function checks that a 5xx is retried, then the answer is used."""
    responses.add(responses.GET, f"{BASE}/levels", status=503, body="")
    add_route("levels", "levels")
    assert len(client.levels()) == 8


@responses.activate
def test_error_without_json_body(client):
    """This function checks that a non-JSON error body is quoted, shortened."""
    responses.add(responses.GET, f"{BASE}/levels", status=400, body="Bad   request")
    with pytest.raises(BDLHTTPError, match="Bad request"):
        client.levels()


@responses.activate
def test_success_not_json(client):
    """This function checks that a success answer that is not JSON is a ValueError."""
    responses.add(responses.GET, f"{BASE}/levels", status=200, body="nope")
    with pytest.raises(ValueError, match="not JSON"):
        client.levels()


@responses.activate
def test_success_not_an_object(client):
    """This function checks that a success answer that is not a JSON object is a ValueError."""
    add_route("levels", [1, 2])
    with pytest.raises(ValueError, match="expected a JSON object"):
        client.levels()


def test_results_must_be_objects():
    """This function checks that ``results`` must be a list of objects."""
    assert _results({}) == []
    with pytest.raises(ValueError, match="results"):
        _results({"results": [1]})


def test_error_detail_shapes():
    """This function checks that both error shapes are read; anything else gives no detail."""
    assert _error_detail(None) == ("", None)
    assert _error_detail({"errors": ["x"]}) == ("", None)
    assert _error_detail({"errorResult": "quota"}) == ("quota", None)
    assert _error_detail(load("error_not_found"))[1] == 3


def test_retry_seconds():
    """This function checks that ``Retry-After`` is read as "N sec" or a number."""
    assert _retry_seconds("21724 sec") == 21724
    assert _retry_seconds("5") == 5
    assert _retry_seconds(None) is None
    assert _retry_seconds("Fri, 11 Dec 2026 16:00:00 GMT") is None


# -- subjects ------------------------------------------------------------------


@responses.activate
def test_subjects_top_level(client):
    """This function checks that the top-level subjects come back, with list fields as text."""
    add_route("subjects", last_page(load("subjects_top_en")), params=query(page=0))
    frame = client.subjects()
    assert frame["id"].tolist() == ["K15", "K43", "K27", "K47", "K11"]
    assert frame.loc[0, "name"] == "PRICES"
    assert frame.loc[0, "children"] == "G186, G187, G188, G189, G405"
    assert frame.loc[2, "levels"] == "3, 5, 6"
    assert not frame.loc[0, "has_variables"]


@responses.activate
def test_subjects_follow_pages(client):
    """This function checks that pages are fetched until there is no ``next`` link."""
    first = load("subjects_top_en")
    second = last_page(load("subjects_top_en"))
    second["results"] = [{"id": "K99", "name": "LAST"}]
    add_route("subjects", first, params=query(page=0))
    add_route("subjects", second, params=query(page=1))
    frame = client.subjects()
    assert len(frame) == 6
    assert frame["id"].iloc[-1] == "K99"


@responses.activate
def test_paging_stops_at_total(client):
    """This function checks that paging stops once ``totalRecords`` are in, even with a ``next`` link."""
    page = load("subjects_top_en")
    page["totalRecords"] = 5
    add_route("subjects", page, params=query(page=0))
    assert len(client.subjects()) == 5


@responses.activate
def test_children_and_search(client):
    """This function checks that ``parent_id`` and ``search_subjects`` send the right query."""
    add_route(
        "subjects", "synthetic_subjects_k3", params=query([("parent-id", "K3")], page=0)
    )
    add_route(
        "subjects/search",
        "synthetic_subjects_g7",
        params=query([("name", "sex")], page=0),
    )
    assert client.subjects("K3")["parent_id"].tolist() == ["K3", "K3"]
    found = client.search_subjects("sex")
    assert found.loc[0, "dimensions"] == "sex"


@responses.activate
def test_subject(client):
    """This function checks that one subject comes back as the API's object."""
    add_route("subjects/G7", {"id": "G7", "name": "POPULATION"}, params=query())
    assert client.subject("G7")["name"] == "POPULATION"


@responses.activate
def test_subject_tree(client):
    """This function checks that the tree is walked depth first, below a subject."""
    add_route(
        "subjects", "synthetic_subjects_k3", params=query([("parent-id", "K3")], page=0)
    )
    add_route(
        "subjects", "synthetic_subjects_g7", params=query([("parent-id", "G7")], page=0)
    )
    tree = client.subject_tree("K3")
    assert tree["id"].tolist() == ["G7", "P2137", "G8"]
    assert tree["depth"].tolist() == [1, 2, 1]


@responses.activate
def test_subject_tree_depth(client):
    """This function checks that ``max_depth`` stops the walk."""
    add_route(
        "subjects", "synthetic_subjects_k3", params=query([("parent-id", "K3")], page=0)
    )
    assert client.subject_tree("K3", max_depth=1)["id"].tolist() == ["G7", "G8"]
    with pytest.raises(ValueError, match="max_depth"):
        client.subject_tree("K3", max_depth=0)


# -- variables -----------------------------------------------------------------


@responses.activate
def test_search_variables(client):
    """This function checks that variables are found by name, with the joined ``name``."""
    add_route(
        "variables/search",
        last_page(load("variables_search_population_en")),
        params=query(
            [
                ("name", "population"),
                ("subject-id", "P1350"),
                ("level", "6"),
                ("year", "2024"),
            ],
            page=0,
        ),
    )
    frame = client.search_variables(
        "population", subject_id="P1350", level=6, years=2024
    )
    assert frame["id"].tolist() == [9179, 1365239, 498816]
    assert frame.loc[1, "name"] == "total net migration per 1000 population | total"
    assert frame.loc[0, "name"] == "concerning self-taxation of the population"
    assert frame.loc[1, "measure_unit_name"] == "person"


@responses.activate
def test_variables_of_subject(client):
    """This function checks that ``variables`` filters by subject and years."""
    add_route(
        "variables",
        last_page(load("variables_search_population_en")),
        params=query(
            [("subject-id", "P2137"), ("year", "2023"), ("year", "2024")], page=0
        ),
    )
    assert len(client.variables("P2137", years="2023-2024")) == 3


@responses.activate
def test_no_variables(client):
    """This function checks that an empty list gives an empty frame."""
    add_route("variables", {"totalRecords": 0, "results": []}, params=query(page=0))
    assert client.variables().empty


@responses.activate
def test_variable(client):
    """This function checks that one variable's description comes back."""
    add_route(f"variables/{POPULATION}", "variable_72305_en", params=query())
    item = client.variable(POPULATION)
    assert item["subjectId"] == "P2137"
    assert item["years"][0] == 1995


# -- units ---------------------------------------------------------------------


@responses.activate
def test_units_with_teryt(client):
    """This function checks that voivodeships carry their 2-digit TERYT code."""
    add_route(
        "units",
        last_page(load("units_level2_en")),
        params=query([("level", "2")], page=0),
    )
    frame = client.units(level=2)
    assert frame["name"].tolist() == ["MAŁOPOLSKIE", "ŚLĄSKIE", "LUBUSKIE"]
    assert frame["teryt"].tolist() == ["12", "24", "08"]
    assert frame.loc[0, "parent_id"] == "010000000000"


@responses.activate
def test_units_by_parent(client):
    """This function checks that ``parent_id`` is sent as ``parent-id``."""
    add_route(
        "units",
        {"totalRecords": 0, "results": []},
        params=query([("parent-id", "010000000000")], page=0),
    )
    assert client.units("010000000000").empty


@responses.activate
def test_search_units(client):
    """This function checks that units are found by name, with gmina and powiat TERYT codes."""
    add_route(
        "units/search",
        "synthetic_units_search",
        params=query(
            [("name", "Bochnia"), ("level", "6"), ("year", "2024"), ("kind", "1")],
            page=0,
        ),
    )
    frame = client.search_units("Bochnia", level=6, years=[2024], kind="1")
    assert frame["teryt"].tolist() == ["1201011", "1201"]


@responses.activate
def test_unit(client):
    """This function checks that one unit comes back, with its TERYT code added."""
    add_route("units/011212001011", "synthetic_unit", params=query())
    assert client.unit("011212001011")["teryt"] == "1201011"


# -- dictionaries ----------------------------------------------------------------


@responses.activate
def test_dictionaries(client):
    """This function checks that levels, attributes, measures, aggregates and years come back as frames."""
    add_route("levels", "levels", params=query())
    add_route("attributes", "attributes_en", params=query())
    add_measures()
    add_route("aggregates", "synthetic_aggregates", params=query())
    add_route("years", "synthetic_years", params=query())
    assert client.levels().loc[2, "name"] == "Poziom Województw"
    attributes = client.attributes()
    assert attributes.set_index("id").loc[4, "symbol"] == "x"
    assert client.measures().set_index("id").loc[26, "name"] == "person"
    assert client.aggregates()["level"].tolist() == [6, 6]
    assert client.years()["id"].tolist() == [2023, 2024]


@responses.activate
def test_polish(client):
    """This function checks that ``lang="pl"`` asks for Polish."""
    add_route("levels", "levels", params=query(lang="pl"))
    assert len(BDLClient(lang="PL").levels()) == 8


# -- data ------------------------------------------------------------------------


def _by_variable_params(page: int) -> dict[str, object]:
    """This function returns the query of the voivodeship population request."""
    return query([("unit-level", "2"), ("year", "2023"), ("year", "2024")], page=page)


@responses.activate
def test_data_by_variable(client):
    """This function checks that one variable for voivodeships comes back in the tidy shape."""
    add_route(
        f"data/by-variable/{POPULATION}",
        last_page(load("data_by_variable_72305_level2_en")),
        params=_by_variable_params(0),
    )
    add_measures()
    frame = client.data_by_variable(POPULATION, unit_level=2, years=[2024, 2023])
    assert frame.columns.tolist() == [
        "date",
        "variable_id",
        "unit_id",
        "unit_name",
        "teryt",
        "attr_id",
        "attr_symbol",
        "value",
        "unit",
    ]
    assert len(frame) == 6
    first = frame.iloc[0]
    assert first["unit_id"] == "011200000000"
    assert first["unit_name"] == "MAŁOPOLSKIE"
    assert first["teryt"] == "12"
    assert first["date"] == pd.Timestamp("2023-01-01")
    assert first["value"] == 3429632
    assert first["unit"] == "person"
    assert first["attr_id"] == "1"
    assert pd.isna(first["attr_symbol"])
    assert frame["value"].dtype == "float64"


@responses.activate
def test_data_by_variable_pages(client):
    """This function checks that all pages of units are fetched."""
    first = load("data_by_variable_72305_level2_en")
    second = last_page(load("data_by_variable_72305_level2_en"))
    second["results"] = [
        {
            "id": "021400000000",
            "name": "MAZOWIECKIE",
            "values": [{"year": "2024", "val": 5.5e6, "attrId": 1}],
        }
    ]
    add_route(f"data/by-variable/{POPULATION}", first, params=_by_variable_params(0))
    add_route(f"data/by-variable/{POPULATION}", second, params=_by_variable_params(1))
    add_measures()
    frame = client.data_by_variable(POPULATION, unit_level=2, years="2023,2024")
    assert len(frame) == 7
    assert "14" in frame["teryt"].tolist()


@responses.activate
def test_missing_values_are_masked(client):
    """This function checks that values flagged as not available become NaN, unless kept."""
    payload = last_page(load("data_by_variable_72305_level2_en"))
    payload["results"][0]["values"][0] = {"year": "2023", "val": 0, "attrId": 4}
    params = query(
        [("unit-parent-id", "010000000000"), ("aggregate-id", "1"), ("year", "2023")],
        page=0,
    )
    add_route(f"data/by-variable/{POPULATION}", payload, params=params)
    add_route(f"data/by-variable/{POPULATION}", payload, params=params)
    add_measures()
    masked = client.data_by_variable(
        POPULATION, unit_parent_id="010000000000", aggregate_id=1, years=2023
    )
    row = masked[
        (masked["unit_id"] == "011200000000") & (masked["date"].dt.year == 2023)
    ]
    assert pd.isna(row["value"].iloc[0])
    assert row["attr_symbol"].iloc[0] == "x"
    kept = client.data_by_variable(
        POPULATION,
        unit_parent_id="010000000000",
        aggregate_id=1,
        years=2023,
        mask_missing=False,
    )
    row = kept[(kept["unit_id"] == "011200000000") & (kept["date"].dt.year == 2023)]
    assert row["value"].iloc[0] == 0


@responses.activate
def test_data_by_variable_wide(client):
    """This function checks that ``wide=True`` gives one row per unit, one column per year."""
    add_route(
        f"data/by-variable/{POPULATION}",
        last_page(load("data_by_variable_72305_level2_en")),
        params=_by_variable_params(0),
    )
    add_measures()
    wide = client.data_by_variable(
        POPULATION, unit_level=2, years=[2023, 2024], wide=True
    )
    assert wide.columns.tolist() == ["unit_id", "unit_name", "teryt", "2023", "2024"]
    assert len(wide) == 3
    assert wide.loc[wide["teryt"] == "24", "2024"].item() == 4291441


@responses.activate
def test_data_by_variable_empty(client):
    """This function checks that no data gives the empty tidy (or wide) frame."""
    empty = {"totalRecords": 0, "measureUnitId": 26, "results": []}
    add_route(f"data/by-variable/{POPULATION}", empty, params=query(page=0))
    add_measures()
    frame = client.data_by_variable(POPULATION)
    assert frame.empty
    assert "teryt" in frame.columns
    wide = client.data_by_variable(POPULATION, wide=True)
    assert wide.columns.tolist() == ["unit_id", "unit_name", "teryt"]


@responses.activate
def test_data_by_variable_polars(client):
    """This function checks that ``as_polars=True`` returns a polars frame."""
    add_route(
        f"data/by-variable/{POPULATION}",
        last_page(load("data_by_variable_72305_level2_en")),
        params=_by_variable_params(0),
    )
    add_measures()
    frame = client.data_by_variable(
        POPULATION, unit_level=2, years=[2023, 2024], as_polars=True
    )
    assert frame.height == 6


def _unit(unit_id, name, flags):
    """This function returns one unit (or variable) of a data answer, a value per flagged year."""
    values = [
        {"year": str(year), "val": year - 2000, "attrId": flag}
        for year, flag in flags.items()
    ]
    return {"id": unit_id, "name": name, "values": values}


def _by_unit_params(ids, page=0, years=("2023", "2024")):
    """This function returns the query of a by-unit request."""
    return query(
        [*(("var-id", str(v)) for v in ids), *(("year", y) for y in years)], page=page
    )


@responses.activate
def test_data_by_unit(client):
    """This function checks that several variables for one unit come back, tidy and wide."""
    add_route(
        f"data/by-unit/{KRAKOWSKI}",
        "data_by_unit_011212000000_en",
        params=_by_unit_params([72305, 60559]),
    )
    add_measures()
    frame = client.data_by_unit(KRAKOWSKI, "72305,60559", years="2023-2024")
    assert len(frame) == 4
    assert set(frame["unit_name"]) == {"SUBREGION KRAKOWSKI"}
    assert frame["teryt"].isna().all()
    assert frame["variable_id"].tolist() == ["60559", "60559", "72305", "72305"]
    assert frame["unit"].tolist() == ["person"] * 4

    wide = client.data_by_unit(KRAKOWSKI, [72305, 60559], years=[2023, 2024], wide=True)
    assert wide.columns.tolist() == ["date", "60559", "72305"]
    assert wide.loc[1, "72305"] == 774757


@responses.activate
def test_data_by_unit_in_chunks(client):
    """This function checks that more than 50 variables are asked for in several requests."""
    ids = list(range(1, 53))
    head = {"unitId": KRAKOWSKI, "unitName": "X"}
    first = add_route(
        f"data/by-unit/{KRAKOWSKI}",
        {**head, "results": [_unit(i, None, {2024: 1}) for i in ids[1:50]]},
        params=_by_unit_params(ids[:50], years=()),
    )
    second = add_route(
        f"data/by-unit/{KRAKOWSKI}",
        {**head, "results": [_unit(51, None, {2024: 1})]},
        params=_by_unit_params(ids[50:], years=()),
    )
    with pytest.warns(UserWarning, match=r"variable\(s\) 1, 52 of unit"):
        frame = client.data_by_unit(KRAKOWSKI, ids)
    assert len(frame) == 50
    assert first.call_count == second.call_count == 1


@responses.activate
def test_data_by_unit_empty_wide(client):
    """This function checks that no data gives a wide frame with only ``date``."""
    empty = {"totalRecords": 0, "results": []}
    add_route(f"data/by-unit/{KRAKOWSKI}", empty, params=_by_unit_params([5], years=()))
    with pytest.warns(UserWarning, match=r"variable\(s\) 5 of unit"):
        wide = client.data_by_unit(KRAKOWSKI, 5, wide=True)
    assert wide.columns.tolist() == ["date"]


@responses.activate
def test_data_by_unit_polars_and_no_measure(client):
    """This function checks that a value without a measure id or flag still parses; polars works."""
    payload = {
        "totalRecords": 1,
        "unitId": KRAKOWSKI,
        "unitName": "SUBREGION KRAKOWSKI",
        "results": [{"id": 5, "values": [{"year": "2024", "val": 1.5}]}],
    }
    add_route(
        f"data/by-unit/{KRAKOWSKI}", payload, params=_by_unit_params([5], years=())
    )
    frame = client.data_by_unit(KRAKOWSKI, [5], as_polars=True)
    assert frame["value"].to_list() == [1.5]
    assert frame["attr_id"].to_list() == [None]


# Years whose flags are not in the order of the years: 2015 is not available.
FLAGGED = {2013: 1, 2014: 11, 2015: 4, 2016: 1, 2017: 9, 2018: 1}


@responses.activate
@pytest.mark.parametrize("as_polars", [False, True])
def test_flagged_years_stay_in_date_order(client, as_polars):
    """This function checks that a year with another attribute flag keeps its place in the series."""
    by_variable = {
        "totalRecords": 2,
        "results": [
            _unit("012400000000", "ŚLĄSKIE", FLAGGED),
            _unit("011200000000", "MAŁOPOLSKIE", FLAGGED),
        ],
    }
    by_unit = {
        "totalRecords": 2,
        "unitId": KRAKOWSKI,
        "results": [_unit(7, None, FLAGGED), _unit(5, None, FLAGGED)],
    }
    add_route(f"data/by-variable/{POPULATION}", by_variable, params=query(page=0))
    add_route(
        f"data/by-unit/{KRAKOWSKI}", by_unit, params=_by_unit_params([7, 5], years=())
    )
    units = client.data_by_variable(POPULATION, as_polars=as_polars)
    variables = client.data_by_unit(KRAKOWSKI, [7, 5], as_polars=as_polars)
    years = list(FLAGGED)
    assert [d.year for d in units["date"]] == [*years, *years]
    assert list(units["unit_id"]) == ["011200000000"] * 6 + ["012400000000"] * 6
    assert [d.year for d in variables["date"]] == [*years, *years]
    assert list(variables["variable_id"]) == ["5"] * 6 + ["7"] * 6


@responses.activate
def test_gminas_without_their_parts_add_up(client):
    """This function checks the documented filter that counts everybody in a gmina once."""
    answer = {
        "totalRecords": 9,
        "results": [
            {
                "id": unit_id,
                "name": name,
                "values": [{"year": "2024", "val": people, "attrId": 1}],
            }
            for unit_id, name, people in (
                ("011212000000", "SUBREGION", 149),
                ("011212099000", "Powiat", 49),
                ("011212061000", "City with powiat status", 100),
                ("011212061011", "City", 100),  # the same city as a gmina
                ("011212099011", "Town", 30),  # an urban gmina
                ("011212099022", "Village", 5),  # a rural gmina
                ("011212099033", "Both", 14),  # an urban-rural gmina
                ("011212099034", "Both - urban area", 3),  # its town
                ("011212099035", "Both - rural area", 11),  # its rural part
            )
        ],
    }
    # Without unit_level: every level in one frame, as the BDL sends it.
    params = query([("year", "2024")], page=0)
    add_route(f"data/by-variable/{POPULATION}", answer, params=params)
    frame = client.data_by_variable(POPULATION, years=2024)
    # Nothing the BDL sends is dropped: the choice is the caller's.
    assert len(frame) == 9
    once = frame[frame["unit_id"].str[-1].isin(["1", "2", "3"])]
    assert once["value"].sum() == 149
    powiat = once[once["unit_id"].str.startswith("011212099")]
    assert powiat["value"].sum() == 49


@responses.activate
def test_data_by_unit_names_the_variables_left_out(client, caplog):
    """This function checks that a variable without values is named: the BDL just leaves it out."""
    payload = {
        "totalRecords": 2,
        "unitId": KRAKOWSKI,
        "results": [_unit(5, None, {2024: 1}), _unit(6, None, {})],
    }
    ids = [5, 6, 999999999]
    add_route(
        f"data/by-unit/{KRAKOWSKI}", payload, params=_by_unit_params(ids, years=())
    )
    with (
        caplog.at_level(logging.INFO, logger="gusbdl"),
        pytest.warns(
            UserWarning, match=r"variable\(s\) 6, 999999999 of unit"
        ) as caught,
    ):
        frame = client.data_by_unit(KRAKOWSKI, ids)
    assert frame["variable_id"].tolist() == ["5"]
    # The warning points at the caller's line, not into the package.
    assert [w.filename for w in caught] == [__file__]
    assert "Fetched 1 values of 1 variables" in caplog.text
    with pytest.warns(UserWarning, match="999999999"):
        wide = client.data_by_unit(KRAKOWSKI, ids, wide=True)
    assert wide.columns.tolist() == ["date", "5"]


@responses.activate
def test_many_variables_left_out_give_one_short_warning(client):
    """This function checks that a call over several requests warns once and names ten ids."""
    ids = list(range(1, 113))
    for start in (0, 50, 100):
        add_route(
            f"data/by-unit/{KRAKOWSKI}",
            {"unitId": KRAKOWSKI, "results": []},
            params=_by_unit_params(ids[start : start + 50], years=()),
        )
    with pytest.warns(UserWarning, match="No data came back") as caught:
        client.data_by_unit(KRAKOWSKI, ids)
    assert len(caught) == 1
    named = "variable(s) 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 and 102 more of unit"
    assert named in str(caught[0].message)


@responses.activate
@pytest.mark.parametrize(
    "switch", [{"message": "No data came back"}, {"category": UserWarning}]
)
def test_warning_can_be_switched_off(client, switch):
    """This function checks the documented filter where warnings are turned into errors."""
    empty = {"unitId": KRAKOWSKI, "results": []}
    add_route(f"data/by-unit/{KRAKOWSKI}", empty, params=_by_unit_params([5], years=()))
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        with pytest.raises(UserWarning, match="No data came back"):
            client.data_by_unit(KRAKOWSKI, 5)
        warnings.filterwarnings("ignore", **switch)
        assert client.data_by_unit(KRAKOWSKI, 5).empty


@responses.activate
@pytest.mark.parametrize(
    "years", [[], (), "", " , ", range(0), pd.Series(dtype="int64")]
)
def test_empty_years_are_refused_before_any_request(client, years):
    """This function checks that an empty selection of years does not fetch every year."""
    calls = [
        lambda: client.data_by_variable(POPULATION, years=years),
        lambda: client.data_by_unit(KRAKOWSKI, 5, years=years),
        lambda: client.variables("P2137", years=years),
        lambda: client.search_variables("population", years=years),
        lambda: client.search_units("Bochnia", years=years),
    ]
    for call in calls:
        with pytest.raises(ValueError, match="at least one year"):
            call()
    assert len(responses.calls) == 0


@responses.activate
def test_variable_id_from_a_column_with_gaps(client):
    """This function checks that an id pandas made a float is labelled as the whole number it is."""
    payload = {
        "totalRecords": 1,
        "unitId": KRAKOWSKI,
        "results": [_unit(POPULATION, None, {2024: 1})],
    }
    by_variable = {"results": [_unit(KRAKOWSKI, "X", {2024: 1})]}
    add_route(f"data/by-variable/{POPULATION}", by_variable, params=query(page=0))
    add_route(
        f"data/by-unit/{KRAKOWSKI}", payload, params=_by_unit_params([72305], years=())
    )
    add_route(f"variables/{POPULATION}", "variable_72305_en", params=query())
    column = pd.Series([POPULATION, None]).dropna()
    assert column.dtype == "float64"
    var_id = column.iloc[0]
    assert client.data_by_variable(var_id)["variable_id"].tolist() == ["72305"]
    assert client.data_by_unit(KRAKOWSKI, var_id)["variable_id"].tolist() == ["72305"]
    assert client.data_by_unit(KRAKOWSKI, column)["variable_id"].tolist() == ["72305"]
    assert client.variable(var_id)["id"] == POPULATION


@responses.activate
@pytest.mark.parametrize(
    "bad", [72305.7, float("nan"), "72305.7", "72305.0", -5, -5.0, True, None]
)
def test_variable_id_must_be_a_whole_number(client, bad):
    """This function checks that an id with decimals is refused, not cut to another variable."""
    for call in (client.data_by_variable, client.variable):
        with pytest.raises(ValueError, match="whole numbers"):
            call(bad)
    with pytest.raises(ValueError, match="whole numbers"):
        client.data_by_unit(KRAKOWSKI, [bad])
    assert len(responses.calls) == 0


def test_var_ids():
    """This function checks that variable ids are validated and de-duplicated."""
    assert _var_ids("1, 2,1") == [1, 2]
    assert _var_ids((3, "4")) == [3, 4]
    with pytest.raises(ValueError, match="whole numbers"):
        _var_ids("a")
    with pytest.raises(ValueError, match="at least one"):
        _var_ids([])


def test_frame_helpers_on_empty():
    """This function checks that the column helpers leave an empty frame alone."""
    assert _with_name(_frame([])).empty
    assert _with_teryt(_frame([])).empty


# -- cache -----------------------------------------------------------------------


@responses.activate
def test_no_cache_by_default(client):
    """This function checks that without a cache every call asks the API."""
    route = add_route("levels", "levels", params=query())
    client.levels()
    client.levels()
    assert route.call_count == 2


@responses.activate
def test_opt_in_cache(tmp_path, caplog):
    """This function checks that with ``cache_dir`` the second call is a cache hit."""
    route = add_route("levels", "levels", params=query())
    client = BDLClient(cache_dir=tmp_path / "cache")
    with caplog.at_level(logging.DEBUG, logger="gusbdl"):
        client.levels()
        client.levels()
    assert route.call_count == 1
    assert "Cache hit" in caplog.text


@responses.activate
def test_cache_keeps_only_json_objects(tmp_path):
    """This function checks that an answer that is not a JSON object is refused and never cached."""
    route = add_route("levels", [1, 2])
    client = BDLClient(cache_dir=tmp_path / "cache")
    for _ in range(2):
        with pytest.raises(ValueError, match="expected a JSON object"):
            client.levels()
    assert route.call_count == 2
