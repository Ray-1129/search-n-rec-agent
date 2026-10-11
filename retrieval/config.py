"""Small allowlisted local config loader. Environment overrides .env.local."""
import json
import os
from pathlib import Path

CONFIG_PATH = Path(__file__).resolve().parents[1] / ".env.local"
KEYS = {"RECALL_LLM_PROVIDER", "RECALL_LLM_URL", "RECALL_LLM_MODEL", "RECALL_LLM_API_KEY"}
KEYS |= {'QWEN_LLM_URL','QWEN_LLM_MODEL','QWEN_LLM_API_KEY'}
KEYS |= {'VISION_LLM_URL', 'VISION_LLM_MODEL', 'VISION_LLM_API_KEY'}
DEEPSEEK_URL = "https://api.deepseek.com/chat/completions"
DEEPSEEK_MODEL = "deepseek-flash"

class ConfigError(ValueError):
    pass

def load_config(path=CONFIG_PATH, environ=None):
    values = {}
    try:
        lines = Path(path).read_text(encoding="utf-8-sig").splitlines() if Path(path).exists() else []
        for number, line in enumerate(lines, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            key, separator, value = line.partition("=")
            key, value = key.strip(), value.strip()
            if key not in KEYS:
                continue
            if not separator:
                raise ConfigError(f"Invalid local config at line {number}; rerun tools.configure_deepseek.")
            if value.startswith('"'):
                try:
                    value = json.loads(value)
                except ValueError:
                    raise ConfigError(f"Invalid local config at line {number}; rerun tools.configure_deepseek.") from None
            elif value.startswith("'") and value.endswith("'"):
                value = value[1:-1]
            if not isinstance(value, str) or any(c in value for c in "\r\n"):
                raise ConfigError("Invalid local configuration value.")
            values[key] = value
    except OSError:
        raise ConfigError("Cannot read .env.local.") from None
    environment = os.environ if environ is None else environ
    for key in KEYS:
        if key in environment:
            values[key] = environment[key]
    return values

def save_deepseek_key(api_key, path=CONFIG_PATH):
    api_key = api_key.strip()
    if not api_key.startswith("sk-") or any(c.isspace() for c in api_key):
        raise ConfigError("Enter a valid DeepSeek secret key, without spaces.")
    values = {"RECALL_LLM_PROVIDER": "deepseek", "RECALL_LLM_URL": DEEPSEEK_URL,
              "RECALL_LLM_MODEL": DEEPSEEK_MODEL, "RECALL_LLM_API_KEY": api_key}
    values.update({k:v for k,v in load_config(path,environ={}).items() if k.startswith(('QWEN_', 'VISION_'))})
    target = Path(path)
    content = "# Local credentials. Never commit this file.\n" + "".join(f"{k}={json.dumps(v)}\n" for k, v in values.items())
    # Mode applies on POSIX; Windows uses the existing user-directory permissions.
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        stream.write(content)
