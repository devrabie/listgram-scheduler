# listgram-scheduler

Background Python service that drains MySQL command queues and POSTs to each bot's PHP `cron.php`.

## Queues

| Table | Source | Notes |
|-------|--------|--------|
| `Schedules` → `ext_tim` | `jobs/schedules_processor.py` | Due one-shot schedules promoted every 10s |
| `ext_tim` | List bots / Hndltim / lista-web | Main execution queue |
| `ext_up` / `ext_up_pro` | BotFactory via `SndClaas::dbext_up` | Formerly drained by PHP `Upext*` / `Uextpro*` `heduled()` |

## Flow

```
MySQL queues → Executor → HTTPS POST cron.php?Command=…&cron_secret=…
                         → PHP command → BotListAPI / Telegram
```

## Setup

```bash
cp .env.example .env
# fill DB_*, CRON_SECRET (must match bot-factory), TELEGRAM_*
pip install -r requirements.txt
python main.py
```

`CRON_SECRET` is required for web hits to `cron.php` after the bot-factory security hardening.
