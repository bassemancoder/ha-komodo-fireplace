"""Constants for the Komodo / Source Pro Fireplace integration."""

DOMAIN = "komodo_fireplace"
READ_ONLY_URL = "https://github.com/bassemancoder/ha-komodo-fireplace#read-only-models"

CONF_KEEP_CONNECTED = "keep_connected"
CONF_POLL_INTERVAL = "poll_interval"

DEFAULT_NAME = "Fireplace"
DEFAULT_KEEP_CONNECTED = False
DEFAULT_POLL_INTERVAL = 60
MIN_POLL_INTERVAL = 15
MAX_POLL_INTERVAL = 600

# Setpoint used when the heater is turned on before any setpoint is known.
DEFAULT_TARGET_TEMP = {True: 22, False: 72}  # keyed by "fireplace is in Celsius"
