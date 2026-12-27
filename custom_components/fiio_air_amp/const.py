"""Constants for the FiiO AIR AMP integration."""

from datetime import timedelta

DOMAIN = "fiio_air_amp"
NAME = "FiiO AIR AMP"

CONF_KEEP_CONNECTED = "keep_connected"
CONF_LINKED_PLAYERS = "linked_players"
CONF_MAX_LEVEL = "max_level"
CONF_MAX_RISE = "max_rise"
CONF_MOODE_HOST = "moode_host"
CONF_MOODE_INPUT = "moode_input"
CONF_RESTORE_LEVEL = "restore_level"
CONF_STEP = "step"
CONF_IR_HOST = "ir_host"
CONF_IR_BUTTON = "ir_button"
CONF_IR_SENSOR = "ir_sensor"
CONF_TILE = "tile"
CONF_TILE_PORT = "tile_port"

DEFAULT_KEEP_CONNECTED = False
DEFAULT_MAX_LEVEL = 90
DEFAULT_MAX_RISE = 20
DEFAULT_RESTORE_LEVEL = False
DEFAULT_STEP = 1

POLL_INTERVAL = timedelta(seconds=15)
POLL_INTERVAL_MOODE = timedelta(seconds=5)
POLL_INTERVAL_CONNECTED = timedelta(seconds=5)
