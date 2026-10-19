"""Interactive local setup. No API calls, no key in command-line history."""
import getpass
import json
import warnings

from retrieval.config import CONFIG_PATH, ConfigError, save_deepseek_key
from retrieval.llm import LLMRecall

def main():
    try:
        print("Configure a NEW DeepSeek key locally. It will be stored in the Git-ignored .env.local.")
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            key = getpass.getpass("New DeepSeek API key (hidden): ")
        save_deepseek_key(key)
        print("Saved local configuration. No API request was made.")
        print(json.dumps(LLMRecall().configuration_status(), ensure_ascii=False, indent=2))
        print("Environment variables override this file. Restart an already-running server.")
        return 0
    except (ConfigError, EOFError, getpass.GetPassWarning):
        print("Configuration failed. Run interactively in a local terminal and enter a valid new key; key not displayed.")
        return 1
    except KeyboardInterrupt:
        print("\nCancelled.")
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
