"""Integration tests against a fake easyVerein API (needs Home Assistant)."""

import re
from datetime import timedelta

import aiohttp
import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.selector import TextSelector, TextSelectorType
from homeassistant.util import dt as dt_util
from multidict import CIMultiDict, CIMultiDictProxy
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
    AiohttpClientMockResponse,
)
from yarl import URL

from custom_components.easyverein.const import DOMAIN

CUSTOM_FILTERS = [
    {"id": 1, "name": "Offene Rechnungen", "model": "invoiceFilter"},
    {"id": 2, "name": "Vorstand", "model": "userFilter"},
    {"id": 3, "name": "Logs", "model": "loginLogsFilter"},  # unsupported, skipped
]


def fake_api(forbidden: tuple[str, ...] = ()):
    """Returns an aiohttp mock side effect that behaves like the easyVerein API."""
    start = dt_util.now() + timedelta(days=1)
    event = {
        "id": 10,
        "name": "Training",
        "start": start.isoformat(),
        "end": (start + timedelta(hours=2)).isoformat(),
        "all_day": False,
        "location_name": "Halle",
    }

    async def handler(method, url, data):
        endpoint = url.path.rstrip("/").rsplit("/", 1)[-1]
        query = url.query
        if endpoint in forbidden:
            return AiohttpClientMockResponse(method, url, status=403, json={})
        if endpoint == "refresh-token":
            body = {"Bearer": "tok"}
        elif endpoint == "member":
            if query.get("is_application") == "true":
                count = 4
            elif "resignation_notice_date__isnull" in query:
                count = 2
            elif "join_date__gte" in query:
                count = 6
            elif query.get("custom_filter") == "2":
                count = 9
            else:
                count = 120
            body = {"count": count, "results": [], "next": None}
        elif endpoint == "invoice":
            body = {"count": 3, "results": [], "next": None}
        elif endpoint == "custom-filter":
            body = {"results": CUSTOM_FILTERS, "next": None}
        elif endpoint == "calendar":
            body = {"results": [{"id": 5, "name": "Jugend"}], "next": None}
        elif endpoint == "event":
            body = {"results": [event], "next": None}
        else:
            return AiohttpClientMockResponse(method, url, status=404, json={})
        return AiohttpClientMockResponse(method, url, json=body)

    return handler


@pytest.fixture(autouse=True)
def _enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture
def entry(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, data={"token": "tok"})
    entry.add_to_hass(hass)
    return entry


async def setup(hass, entry, aioclient_mock: AiohttpClientMocker, **kwargs):
    aioclient_mock.get(re.compile(r".*"), side_effect=fake_api(**kwargs))
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def state_of(hass, entry, domain, suffix):
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id(
        domain, DOMAIN, f"{entry.entry_id}_{suffix}"
    )
    return hass.states.get(entity_id) if entity_id else None


async def test_sensors(hass, entry, aioclient_mock):
    await setup(hass, entry, aioclient_mock)

    assert state_of(hass, entry, "sensor", "members").state == "120"
    assert state_of(hass, entry, "sensor", "applications").state == "4"
    assert state_of(hass, entry, "sensor", "resignations").state == "2"
    assert state_of(hass, entry, "sensor", "new_members").state == "6"
    assert state_of(hass, entry, "sensor", "filter_1").state == "3"
    assert (
        state_of(hass, entry, "sensor", "filter_1").name
        == "easyVerein Offene Rechnungen"
    )
    assert state_of(hass, entry, "sensor", "filter_2").state == "9"
    assert state_of(hass, entry, "sensor", "filter_3") is None  # unsupported model
    next_event = state_of(hass, entry, "sensor", "next_event")
    assert next_event.attributes["name"] == "Training"
    assert next_event.attributes["location"] == "Halle"


async def test_calendars(hass, entry, aioclient_mock):
    await setup(hass, entry, aioclient_mock)

    all_events = state_of(hass, entry, "calendar", "calendar")
    youth = state_of(hass, entry, "calendar", "calendar_5")
    assert all_events.attributes["message"] == "Training"
    assert youth.name == "easyVerein Jugend"
    assert youth.attributes["message"] == "Training"


async def test_missing_rights_only_hide_what_is_forbidden(hass, entry, aioclient_mock):
    await setup(hass, entry, aioclient_mock, forbidden=("invoice", "calendar"))

    assert state_of(hass, entry, "sensor", "members").state == "120"
    assert state_of(hass, entry, "sensor", "filter_1") is None
    assert state_of(hass, entry, "sensor", "filter_2").state == "9"
    assert state_of(hass, entry, "calendar", "calendar_5") is None
    assert state_of(hass, entry, "calendar", "calendar") is not None


async def test_options_hide_filter_and_change_interval(hass, entry, aioclient_mock):
    await setup(hass, entry, aioclient_mock)
    assert state_of(hass, entry, "sensor", "filter_2") is not None

    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"], {"scan_interval": 10, "excluded_filters": ["2"]}
    )
    await hass.async_block_till_done()

    assert state_of(hass, entry, "sensor", "filter_2") is None
    assert state_of(hass, entry, "sensor", "filter_1") is not None
    assert entry.runtime_data.update_interval == timedelta(minutes=10)


async def test_config_flow(hass, aioclient_mock):
    aioclient_mock.get(re.compile(r".*"), side_effect=fake_api())
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"token": " tok "}
    )
    assert result["type"] == "create_entry"
    assert result["data"] == {"token": "tok"}



def _token_selector(result):
    return next(
        value for key, value in result["data_schema"].schema.items() if key == "token"
    )


async def test_config_flows_mask_the_token(hass, entry):
    reauth = await entry.start_reauth_flow(hass)
    await hass.config_entries.async_remove(entry.entry_id)
    user = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    for result in (user, reauth):
        selector = _token_selector(result)
        assert isinstance(selector, TextSelector)
        assert selector.config["type"] == TextSelectorType.PASSWORD

async def test_config_flow_invalid_token(hass, aioclient_mock):
    aioclient_mock.get(
        "https://easyverein.com/api/v3.0/refresh-token", status=401, json={}
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"token": "bad"}
    )
    assert result["errors"] == {"base": "invalid_auth"}


REFRESH_URL = "https://easyverein.com/api/v3.0/refresh-token"


async def _submit_user_token(hass, token="tok"):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {"token": token}
    )


async def test_config_flow_cannot_connect(hass, aioclient_mock):
    aioclient_mock.get(REFRESH_URL, exc=aiohttp.ClientConnectionError())
    result = await _submit_user_token(hass)
    assert result["type"] == "form"
    assert result["errors"] == {"base": "cannot_connect"}
    assert result["description_placeholders"]["detail"] == "ClientConnectionError"


async def test_config_flow_http_error(hass, aioclient_mock):
    aioclient_mock.get(REFRESH_URL, status=500, json={})
    result = await _submit_user_token(hass)
    assert result["type"] == "form"
    assert result["errors"] == {"base": "http_error"}
    assert result["description_placeholders"]["detail"] == "HTTP 500"


async def test_config_flow_recovers_after_an_error(hass, aioclient_mock):
    aioclient_mock.get(REFRESH_URL, status=401, json={})
    result = await _submit_user_token(hass, "bad")
    assert result["errors"] == {"base": "invalid_auth"}

    aioclient_mock.clear_requests()
    aioclient_mock.get(re.compile(r".*"), side_effect=fake_api())
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"token": "tok"}
    )
    assert result["type"] == "create_entry"
    assert result["data"] == {"token": "tok"}


async def test_config_flow_allows_only_one_entry(hass, entry):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    assert result["type"] == "abort"
    assert result["reason"] == "single_instance_allowed"


async def test_reauth_saves_the_new_token(hass, entry, aioclient_mock):
    aioclient_mock.get(REFRESH_URL, json={"Bearer": "rotated"})
    aioclient_mock.get(re.compile(r".*"), side_effect=fake_api())
    result = await entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"token": " new "}
    )
    assert result["type"] == "abort"
    assert result["reason"] == "reauth_successful"
    await hass.async_block_till_done()
    assert entry.data == {"token": "rotated"}


async def test_reauth_rejects_an_invalid_token(hass, entry, aioclient_mock):
    aioclient_mock.get(REFRESH_URL, status=401, json={})
    result = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"token": "bad"}
    )
    assert result["type"] == "form"
    assert result["errors"] == {"base": "invalid_auth"}
    assert entry.data == {"token": "tok"}


@pytest.mark.parametrize("status", [429, 500])
async def test_config_flow_keeps_the_token_out_of_the_log(
    hass, aioclient_mock, caplog, status
):
    headers = CIMultiDict({"Authorization": "Bearer secret-token"})
    request = aiohttp.RequestInfo(
        URL(REFRESH_URL), "GET", CIMultiDictProxy(headers), URL(REFRESH_URL)
    )
    aioclient_mock.get(
        REFRESH_URL,
        exc=aiohttp.ClientResponseError(request, (), status=status),
    )
    result = await _submit_user_token(hass, "secret-token")
    assert result["errors"] == {"base": "http_error"}
    assert f"HTTP {status}" in caplog.text
    assert "secret-token" not in caplog.text


async def test_config_flow_timeout(hass, aioclient_mock):
    aioclient_mock.get(REFRESH_URL, exc=TimeoutError())
    result = await _submit_user_token(hass)
    assert result["errors"] == {"base": "cannot_connect"}


async def test_config_flow_rate_limited(hass, aioclient_mock):
    aioclient_mock.get(REFRESH_URL, status=429, headers={"Retry-After": "13"})
    result = await _submit_user_token(hass)
    assert result["errors"] == {"base": "http_error"}
    assert result["description_placeholders"]["detail"] == "HTTP 429"


async def test_rate_limit_waits_as_long_as_easyverein_asks(hass, entry, aioclient_mock):
    await setup(hass, entry, aioclient_mock)
    coordinator = entry.runtime_data

    aioclient_mock.clear_requests()
    aioclient_mock.get(
        re.compile(r".*"), status=429, json={}, headers={"Retry-After": "13"}
    )
    await coordinator.async_refresh()
    assert coordinator.last_update_success is False
    assert coordinator.last_exception.retry_after == 13
    assert state_of(hass, entry, "sensor", "members").state == "unavailable"

    await coordinator.async_refresh()
    assert coordinator.last_exception.retry_after is None

    aioclient_mock.clear_requests()
    aioclient_mock.get(re.compile(r".*"), side_effect=fake_api())
    await coordinator.async_refresh()
    assert state_of(hass, entry, "sensor", "members").state == "120"


async def test_unreachable_server_is_retried(hass, entry, aioclient_mock):
    aioclient_mock.get(re.compile(r".*"), exc=aiohttp.ClientConnectionError())
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_rejected_token_asks_for_a_new_one(hass, entry, aioclient_mock):
    aioclient_mock.get(re.compile(r".*"), status=401, json={})
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    [flow] = hass.config_entries.flow.async_progress()
    assert flow["context"]["source"] == "reauth"


async def test_rotated_token_is_saved(hass, entry, aioclient_mock):
    aioclient_mock.get(REFRESH_URL, json={"Bearer": "rotated"})
    aioclient_mock.get(re.compile(r".*"), side_effect=fake_api())
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.data == {"token": "rotated"}


async def test_unload(hass, entry, aioclient_mock):
    await setup(hass, entry, aioclient_mock)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_calendar_events_of_a_period(hass, entry, aioclient_mock):
    await setup(hass, entry, aioclient_mock)
    request = {
        "entity_id": state_of(hass, entry, "calendar", "calendar").entity_id,
        "start_date_time": dt_util.now().isoformat(),
        "end_date_time": (dt_util.now() + timedelta(days=7)).isoformat(),
    }

    async def get_events():
        return await hass.services.async_call(
            "calendar", "get_events", request, blocking=True, return_response=True
        )

    [events] = (await get_events()).values()
    assert [e["summary"] for e in events["events"]] == ["Training"]

    aioclient_mock.clear_requests()
    aioclient_mock.get(re.compile(r".*"), status=429, json={})
    with pytest.raises(HomeAssistantError) as error:
        await get_events()
    assert error.value.translation_key == "events_unavailable"
    assert not hass.config_entries.flow.async_progress()

    aioclient_mock.clear_requests()
    aioclient_mock.get(re.compile(r".*"), status=401, json={})
    with pytest.raises(HomeAssistantError):
        await get_events()
    await hass.async_block_till_done()
    [flow] = hass.config_entries.flow.async_progress()
    assert flow["context"]["source"] == "reauth"


async def test_vanished_filter_and_calendar_remove_their_entities(
    hass, entry, aioclient_mock
):
    await setup(hass, entry, aioclient_mock)
    aioclient_mock.clear_requests()
    aioclient_mock.get(
        re.compile(r".*"), side_effect=fake_api(("custom-filter", "calendar"))
    )
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert state_of(hass, entry, "sensor", "filter_1") is None
    assert state_of(hass, entry, "calendar", "calendar_5") is None
    assert state_of(hass, entry, "sensor", "members").state == "120"
