# Trading Bot — README

This repository contains a paper-trading bot that uses the Alpaca API, Telegram notifications, and optional AI features (LSTM model + LLM-based strategy agent).

This README explains how to securely provide API keys (no hardcoded secrets), how to run the bot safely, and recommended safety checks.

## Security: environment variables (required)
All sensitive credentials must be provided via environment variables. Do NOT hardcode keys in files.

Required environment variables for running the bots:

- `ALPACA_API_KEY` — your Alpaca API key (paper account recommended)
- `ALPACA_SECRET_KEY` — your Alpaca secret key
- `TELEGRAM_BOT_TOKEN` — token for your Telegram bot
- `TELEGRAM_CHAT_ID` — chat ID to send messages to

Optional provider keys (used by `strategy_agent.py`):
- `GEMINI_API_KEY` — Google Gemini (generative AI) API key (optional)
- `OPENAI_API_KEY` — OpenAI API key (optional)
- `GROQ_API_KEY` — Groq API key (optional)
- `HUGGINGFACE_API_KEY` — Hugging Face API key (optional)

Example (zsh):

```bash
export ALPACA_API_KEY="your-alpaca-key"
export ALPACA_SECRET_KEY="your-alpaca-secret"
export TELEGRAM_BOT_TOKEN="123456:ABCDEF"
export TELEGRAM_CHAT_ID="123456789"
# Optional LLM provider keys
export OPENAI_API_KEY="sk-..."
export GEMINI_API_KEY="..."
```

Tip: for local development, use a secure method like `direnv` or a secrets manager. Avoid committing `.env` files to the repo.

## How to run

- Advanced bot (with model & Telegram commands):

```bash
# Make sure env vars are set
export AUTO_START=false     # to avoid auto-running the main loop if you want to test
python3 "trade_bot_with_commands.py"
```

- Simple fixed bot:

```bash
python3 "trade_bot_fixed.py"
```

- Model training/utility scripts (require Alpaca keys):

```bash
python3 train_model.py
python3 optimize_threshold.py
```

## New behavior (security hardening)
- The codebase now requires credentials to be provided via environment variables. If required variables are missing, scripts will exit with a clear error explaining which variables are missing.
- `strategy_agent.py` reads LLM provider keys from environment variables; providers are optional and the agent will fall back depending on which keys are present.

## Safety & operational notes
- The bots are configured to use Alpaca's `paper-api.alpaca.markets` by default, which performs *paper trading*. Verify the keys belong to a paper account before running.
- The bot may place market orders. Review `implement_strategy()` and backtesting logic before enabling live runs.
- Use `AUTO_START=false` to prevent auto-start when launching interactively.
- Consider adding a `DRY_RUN=true` env var and adding logic to the code to never send orders when set (not implemented by default).

## Optional next steps (recommended)
- Add a `/status` Telegram command that returns model health, account balances, and current market status.
- Integrate an exchange holiday calendar (Alpaca Market Calendar) to correctly flag market holidays.
- Implement a `DRY_RUN` flag to simulate order placement without sending them to Alpaca.

If you want, I can implement any of the optional improvements above (e.g., `DRY_RUN` mode or `/status` command).
