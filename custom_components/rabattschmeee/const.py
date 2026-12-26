"""Konstanten für Rabattschmeee."""
DOMAIN = "rabattschmeee"

CONF_SHOPS = "shops"
CONF_SHOPPING = "shopping_list"
CONF_EXPENSES = "expenses_list"
CONF_THRESHOLD = "threshold"
CONF_INTERVAL = "interval_hours"
CONF_TOP_N = "top_n"
CONF_LIDL = "lidl_entities"  # weitere Angebots-Sensoren (Name aus Kompatibilitätsgründen)
CONF_AUTO_SOURCES = "auto_sources"

DEFAULT_SHOPS = ["billa", "penny"]
DEFAULT_SHOPPING = "todo.wg_einkaufsliste"
DEFAULT_EXPENSES = "todo.wg_ausgaben"
DEFAULT_THRESHOLD = 25
DEFAULT_INTERVAL = 6
DEFAULT_TOP_N = 15

MAX_WATCHED = 40
REQUEST_DELAY = 1.0
STORAGE_VERSION = 1
