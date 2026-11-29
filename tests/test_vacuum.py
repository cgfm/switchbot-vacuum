"""Tests for the SwitchBot S10 vacuum entity."""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.switchbot_vacuum.const import (
    CMD_GO_CHARGE,
    WORK_STATUS_CHARGE_DONE,
    WORK_STATUS_CHARGING,
    WORK_STATUS_CLEANING,
    WORK_STATUS_STANDBY,
)
from custom_components.switchbot_vacuum.vacuum import SwitchBotS10Vacuum


@pytest.fixture
def mock_coordinator():
    """Create a mock coordinator with data."""
    coord = MagicMock()
    coord.data = {
        "online": True,
        "battery": 85,
        "work_status": WORK_STATUS_CHARGE_DONE,
        "error_code": 0,
        "clean_mode": {"fan_level": 2, "times": 1, "type": "sweep_mop", "water_level": 1},
        "clean_summary": {"clean_area": 45, "clean_time": 30, "duration": 1800},
        "firmware": "1.1.061",
        "rooms": {"ROOM_001": "Table", "ROOM_013": "Kitchen"},
    }
    coord.device_mac = "AABBCCDDEEFF"
    coord.device_name = "S10 B6"
    coord.async_send_command = AsyncMock(return_value={"resultCode": 100})
    coord.async_request_refresh = AsyncMock()
    return coord


class TestVacuumState:
    """Test vacuum state mapping."""

    def test_activity_docked_when_charging(self, mock_coordinator):
        """Test charging maps to DOCKED."""
        mock_coordinator.data["work_status"] = WORK_STATUS_CHARGING
        vac = SwitchBotS10Vacuum(mock_coordinator)
        assert vac.activity.value == "docked"

    def test_activity_docked_when_charge_done(self, mock_coordinator):
        """Test charge done maps to DOCKED."""
        mock_coordinator.data["work_status"] = WORK_STATUS_CHARGE_DONE
        vac = SwitchBotS10Vacuum(mock_coordinator)
        assert vac.activity.value == "docked"

    def test_activity_cleaning(self, mock_coordinator):
        """Test cleaning status maps to CLEANING."""
        mock_coordinator.data["work_status"] = WORK_STATUS_CLEANING
        vac = SwitchBotS10Vacuum(mock_coordinator)
        assert vac.activity.value == "cleaning"

    def test_activity_paused(self, mock_coordinator):
        """Test paused status maps to PAUSED."""
        mock_coordinator.data["work_status"] = 11  # S10 paused
        vac = SwitchBotS10Vacuum(mock_coordinator)
        assert vac.activity.value == "paused"

    def test_activity_returning(self, mock_coordinator):
        """Test go charge maps to RETURNING."""
        mock_coordinator.data["work_status"] = 15  # S10 returning to charge
        vac = SwitchBotS10Vacuum(mock_coordinator)
        assert vac.activity.value == "returning"

    def test_activity_idle_when_sleeping(self, mock_coordinator):
        """Test the S10 sleeping state maps to IDLE."""
        mock_coordinator.data["work_status"] = 21  # S10 sleeping
        vac = SwitchBotS10Vacuum(mock_coordinator)
        assert vac.activity.value == "idle"

    def test_activity_idle_when_standby(self, mock_coordinator):
        """Test the S10 standby state maps to IDLE instead of unknown."""
        mock_coordinator.data["work_status"] = WORK_STATUS_STANDBY
        vac = SwitchBotS10Vacuum(mock_coordinator)
        assert vac.activity.value == "idle"

    def test_activity_paused_while_returning(self, mock_coordinator):
        """Test a pause on the way back to the dock maps to PAUSED."""
        mock_coordinator.data["work_status"] = 32  # S10 paused while returning to charge
        vac = SwitchBotS10Vacuum(mock_coordinator)
        assert vac.activity.value == "paused"

    def test_activity_none_for_unmapped_status(self, mock_coordinator):
        """Test a status with no mapping still reports no activity."""
        mock_coordinator.data["work_status"] = 99
        vac = SwitchBotS10Vacuum(mock_coordinator)
        assert vac.activity is None

    def test_fan_speed(self, mock_coordinator):
        """Test fan speed maps from fan_level."""
        vac = SwitchBotS10Vacuum(mock_coordinator)
        assert vac.fan_speed == "standard"

    def test_extra_state_attributes(self, mock_coordinator):
        """Test extra attributes include rooms and clean info."""
        vac = SwitchBotS10Vacuum(mock_coordinator)
        attrs = vac.extra_state_attributes
        assert attrs["water_level"] == 1
        assert attrs["clean_type"] == "sweep_mop"
        assert "rooms" in attrs
        assert attrs["rooms"]["ROOM_013"] == "Kitchen"


class TestVacuumCommands:
    """Test vacuum command methods."""

    @pytest.mark.asyncio
    async def test_start(self, mock_coordinator):
        """Test start sends clean_all."""
        vac = SwitchBotS10Vacuum(mock_coordinator)
        await vac.async_start()
        mock_coordinator.async_send_command.assert_called_once()
        args = mock_coordinator.async_send_command.call_args
        assert args[0][0] == 1001  # CMD_CLEAN
        assert args[0][1]["0"] == "clean_all"

    @pytest.mark.asyncio
    async def test_stop(self, mock_coordinator):
        """Test stop sends stop command."""
        vac = SwitchBotS10Vacuum(mock_coordinator)
        await vac.async_stop()
        args = mock_coordinator.async_send_command.call_args
        assert args[0][0] == 1009  # CMD_CONTROL
        assert args[0][1]["0"] == "stop"

    @pytest.mark.asyncio
    async def test_pause(self, mock_coordinator):
        """Test pause sends pause command."""
        vac = SwitchBotS10Vacuum(mock_coordinator)
        await vac.async_pause()
        args = mock_coordinator.async_send_command.call_args
        assert args[0][1]["0"] == "pause"

    @pytest.mark.asyncio
    async def test_return_to_base(self, mock_coordinator):
        """Test return to base sends go charge."""
        vac = SwitchBotS10Vacuum(mock_coordinator)
        await vac.async_return_to_base()
        args = mock_coordinator.async_send_command.call_args
        assert args[0][0] == CMD_GO_CHARGE

    @pytest.mark.asyncio
    async def test_set_fan_speed(self, mock_coordinator):
        """Test set fan speed sends change mode."""
        vac = SwitchBotS10Vacuum(mock_coordinator)
        await vac.async_set_fan_speed("strong")
        args = mock_coordinator.async_send_command.call_args
        assert args[0][0] == 1043  # CMD_CHANGE_MODE
        assert args[0][1]["0"]["fan_level"] == 3

    @pytest.mark.asyncio
    async def test_clean_rooms_with_ids(self, mock_coordinator):
        """Test clean_rooms with room IDs."""
        vac = SwitchBotS10Vacuum(mock_coordinator)
        await vac.async_clean_rooms(
            rooms=["ROOM_013", "ROOM_008"],
            mode="mop",
            fan_level=1,
            water_level=2,
            times=1,
            force_order=True,
        )
        args = mock_coordinator.async_send_command.call_args
        assert args[0][0] == 1001
        params = args[0][1]
        assert params["0"] == "clean_rooms"
        assert len(params["1"]["rooms"]) == 2
        assert params["1"]["rooms"][0]["room_id"] == "ROOM_013"
        assert params["1"]["rooms"][0]["mode"]["type"] == "mop"


class TestRoomNameResolution:
    """Test that clean_rooms accepts room names, not just IDs."""

    @pytest.mark.asyncio
    async def test_resolve_room_names(self, mock_coordinator):
        """Test room names are resolved to IDs."""
        vac = SwitchBotS10Vacuum(mock_coordinator)
        await vac.async_clean_rooms(
            rooms=["Kitchen", "Table"],
            mode="mop",
            fan_level=1,
            water_level=2,
            times=1,
            force_order=True,
        )
        args = mock_coordinator.async_send_command.call_args
        rooms_sent = args[0][1]["1"]["rooms"]
        room_ids = [r["room_id"] for r in rooms_sent]
        assert "ROOM_013" in room_ids
        assert "ROOM_001" in room_ids

    @pytest.mark.asyncio
    async def test_mixed_names_and_ids(self, mock_coordinator):
        """Test mix of names and IDs."""
        vac = SwitchBotS10Vacuum(mock_coordinator)
        await vac.async_clean_rooms(
            rooms=["Kitchen", "ROOM_001"],
            mode="sweep_mop",
            fan_level=2,
            water_level=1,
            times=1,
            force_order=False,
        )
        args = mock_coordinator.async_send_command.call_args
        rooms_sent = args[0][1]["1"]["rooms"]
        room_ids = [r["room_id"] for r in rooms_sent]
        assert "ROOM_013" in room_ids
        assert "ROOM_001" in room_ids


class TestForceRefresh:
    """Test force_refresh service."""

    @pytest.mark.asyncio
    async def test_force_refresh(self, mock_coordinator):
        """Test force_refresh calls coordinator refresh methods."""
        mock_coordinator.async_refresh = AsyncMock()
        mock_coordinator.async_refresh_rooms = AsyncMock()
        vac = SwitchBotS10Vacuum(mock_coordinator)
        await vac.async_force_refresh()
        mock_coordinator.async_refresh_rooms.assert_called_once()
        mock_coordinator.async_refresh.assert_called_once()


class TestGetLastRoute:
    """Test the get_last_route response service."""

    @staticmethod
    def _map_data(track, **attributes):
        return {
            "_track": track,
            "_transform": ([1.5, -2.0, 0.25], 0.05, 425),
            "attributes": {"map_id": "test-map"} | attributes,
        }

    @staticmethod
    def _track(count):
        return tuple((float(i), 0.0, 0.0, i * 100, 0, 1) for i in range(count))

    @pytest.mark.asyncio
    async def test_returns_every_point_and_the_map_frame(self, mock_coordinator):
        route = {"kind": "historical", "task_id": "test-task", "point_count": 3}
        mock_coordinator.map_data = self._map_data(
            self._track(3), route_available=True, route_status="available", last_route=route
        )
        result = await SwitchBotS10Vacuum(mock_coordinator).async_get_last_route()
        assert result["status"] == "available"
        assert result["map_id"] == "test-map"
        assert result["route"] == route
        assert result["frame"] == {
            "origin": [1.5, -2.0, 0.25], "resolution": 0.05, "grid_height": 425,
            "pixels_per_cell": 4,
        }
        assert result["fields"] == ["x", "y", "heading", "time_offset_ms", "segment", "type"]
        assert result["point_count"] == 3
        assert result["points"] == [[0.0, 0.0, 0.0, 0, 0, 1], [1.0, 0.0, 0.0, 100, 0, 1],
                                    [2.0, 0.0, 0.0, 200, 0, 1]]
        assert result["route"] is not route
        assert json.loads(json.dumps(result)) == result
        same = await SwitchBotS10Vacuum(mock_coordinator).async_get_last_route(max_points=3)
        assert same["points"] == result["points"]

    @pytest.mark.asyncio
    @pytest.mark.parametrize("count", [2, 3, 10, 11, 99, 100, 101, 1000])
    @pytest.mark.parametrize("max_points", [2, 3, 7, 100])
    async def test_max_points_thins_evenly_and_keeps_both_ends(
        self, mock_coordinator, count, max_points
    ):
        track = self._track(count)
        mock_coordinator.map_data = self._map_data(
            track, route_available=True, route_status="available"
        )
        result = await SwitchBotS10Vacuum(mock_coordinator).async_get_last_route(max_points)
        points = result["points"]
        assert len(points) == min(count, max_points)
        assert points[0] == list(track[0])
        assert points[-1] == list(track[-1])
        assert [p[3] for p in points] == sorted({p[3] for p in points})
        gaps = {points[i + 1][3] - points[i][3] for i in range(len(points) - 1)}
        assert max(gaps) - min(gaps) <= 100
        assert result["point_count"] == count

    @pytest.mark.asyncio
    async def test_no_map_and_no_route_return_an_empty_list(self, mock_coordinator):
        vac = SwitchBotS10Vacuum(mock_coordinator)
        mock_coordinator.map_data = None
        assert await vac.async_get_last_route() == {"status": "no_map", "points": []}
        mock_coordinator.map_data = self._map_data(None, route_available=False)
        assert await vac.async_get_last_route() == {"status": "unavailable", "points": []}
        mock_coordinator.map_data = self._map_data(
            None, route_available=False, route_status="different_map"
        )
        assert await vac.async_get_last_route() == {"status": "different_map", "points": []}
        mock_coordinator.map_data = self._map_data(
            (), route_available=True, route_status="available"
        )
        assert await vac.async_get_last_route() == {"status": "unavailable", "points": []}

    @pytest.mark.asyncio
    async def test_k10_is_rejected(self, mock_coordinator):
        from homeassistant.exceptions import HomeAssistantError

        vac = SwitchBotS10Vacuum(mock_coordinator)
        vac._is_k10 = True
        with pytest.raises(HomeAssistantError):
            await vac.async_get_last_route()
