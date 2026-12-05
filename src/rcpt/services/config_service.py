import json
import os

CONFIG_PATH = os.path.join(os.getcwd(), "config.json")

DEFAULT_CONFIG = {
    "ssh_username": "admin",
    "ssh_port": 22,
    "default_subnet": "192.168.1.0/24",
    "db_uri": "sqlite:///rcpt.db",
    "template_dir": "templates/",
    "timeout_seconds": 10,
    # Trust a router's SSH host key the first time RCPT connects to it (a *changed* key is still refused).
    "ssh_trust_first_use": False,
}


class ConfigService:

    @staticmethod
    def load_config() -> dict:
        # Always hand out a copy: callers update() the result, which must never change the module defaults.
        if not os.path.exists(CONFIG_PATH):
            ConfigService.save_config(DEFAULT_CONFIG)
            return dict(DEFAULT_CONFIG)
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                return {**DEFAULT_CONFIG, **data}
        except Exception:
            return dict(DEFAULT_CONFIG)

    @staticmethod
    def save_config(config_data: dict) -> bool:
        try:
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(config_data, f, indent=4)
            return True
        except Exception:
            return False