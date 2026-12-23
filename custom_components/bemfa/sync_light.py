"""Support for bemfa service."""
from __future__ import annotations

from collections.abc import Mapping, Callable
from typing import Any
from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_BRIGHTNESS_PCT,
    ATTR_RGB_COLOR,
    ATTR_SUPPORTED_COLOR_MODES,
    DOMAIN,
    ColorMode,
)
from homeassistant.const import SERVICE_TURN_OFF, SERVICE_TURN_ON, STATE_ON
from homeassistant.util.read_only_dict import ReadOnlyDict
from .const import MSG_OFF, MSG_ON, TopicSuffix
from .utils import has_key
from .sync import SYNC_TYPES, ControllableSync


def _color_value(attributes: Mapping[str, Any]) -> int | str:
    """Return Kelvin or RGB, including states from older HA releases."""
    if attributes.get("color_temp_kelvin"):
        return attributes["color_temp_kelvin"]
    if attributes.get("color_temp"):
        return 1000000 // attributes["color_temp"]
    if has_key(attributes, ATTR_RGB_COLOR):
        red, green, blue = attributes[ATTR_RGB_COLOR]
        return red * 256 * 256 + green * 256 + blue
    return ""


def _color_temperature_data(
    kelvin: int, attributes: Mapping[str, Any]
) -> dict[str, int]:
    """Clamp temperature and use the unit supported by the light."""
    if attributes.get("min_color_temp_kelvin") and attributes.get(
        "max_color_temp_kelvin"
    ):
        return {
            "color_temp_kelvin": min(
                max(kelvin, attributes["min_color_temp_kelvin"]),
                attributes["max_color_temp_kelvin"],
            )
        }
    # Mired attributes are only present on older Home Assistant releases.
    if attributes.get("min_mireds") and attributes.get("max_mireds"):
        return {
            "color_temp": min(
                max(1000000 // max(1, kelvin), attributes["min_mireds"]),
                attributes["max_mireds"],
            )
        }
    return {"color_temp_kelvin": max(1, kelvin)}


@SYNC_TYPES.register("light")
class Light(ControllableSync):
    """Sync a hass light entity to bemfa light device."""

    @staticmethod
    def get_config_step_id() -> str:
        return "sync_config_light"

    @staticmethod
    def _get_topic_suffix() -> TopicSuffix:
        return TopicSuffix.LIGHT

    @staticmethod
    def _supported_domain() -> str:
        return DOMAIN

    def _msg_generators(
        self,
    ) -> list[Callable[[str, ReadOnlyDict[Mapping[str, Any]]], str | int]]:
        return [
            lambda state, attributes: MSG_ON if state == STATE_ON else MSG_OFF,
            lambda state, attributes: round(attributes[ATTR_BRIGHTNESS] / 2.55)
            if has_key(attributes, ATTR_BRIGHTNESS)
            else "",
            lambda state, attributes: _color_value(attributes),
        ]

    def _msg_resolvers(
        self,
    ) -> list[
        (
            int,
            int,
            Callable[
                [list[str | int], ReadOnlyDict[Mapping[str, Any]]],
                (str, str, dict[str, Any]),
            ],
        )
    ]:
        return [
            (
                0,
                3,
                lambda msg, attributes: (
                    DOMAIN,
                    SERVICE_TURN_ON if msg[0] == MSG_ON else SERVICE_TURN_OFF,
                    {
                        ATTR_BRIGHTNESS_PCT: msg[1],
                        **_color_temperature_data(msg[2], attributes),
                    }
                    if len(msg) > 2
                    and has_key(attributes, ATTR_SUPPORTED_COLOR_MODES)
                    and ColorMode.COLOR_TEMP in attributes[ATTR_SUPPORTED_COLOR_MODES]
                    else {
                        ATTR_BRIGHTNESS_PCT: msg[1],
                        ATTR_RGB_COLOR: [
                            msg[2] // 256 // 256,
                            msg[2] // 256 % 256,
                            msg[2] % 256,
                        ],
                    }
                    if len(msg) > 2
                    else {ATTR_BRIGHTNESS_PCT: msg[1]}
                    if len(msg) > 1
                    else {},
                ),
            )
        ]
