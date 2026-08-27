# listgram-scheduler

Background Python service that drains MySQL command queues and POSTs to each bot's PHP `cron.php`.

## Queues & Schedule Processing

| Table | Destination | Processor | Notes |
|---|---|---|---|
| `Schedule` (singular) | `ext_tim` | `jobs/schedules_processor.py` | Recurring weekly/daily schedules (`times` + active days). Enqueued once per minute using memory cache. Original row kept. |
| `Schedules` (plural) | `ext_tim` | `jobs/schedules_processor.py` | Due one-shot schedules (`tim <= now + 20s`). Deleted from `Schedules` upon queueing. |
| `features` | `ext_tim` | `jobs/schedules_processor.py` | Auto bot timings (`timspy` / `timlft`). Enqueued into `ext_tim` when due. |
| `ext_tim` | Bot HTTP `cron.php` | `jobs/executor.py` | Main execution queue. Task deleted on 200 OK. |
| `ext_up` / `ext_up_pro` | Bot HTTP `cron.php` | `jobs/executor.py` | Factory queue from `SndClaas::dbext_up`. Task deleted on 200 OK. |

## Flow

```
MySQL (Schedule / Schedules / features) 
       ↓ (promoted every 10s by jobs/schedules_processor.py)
MySQL (ext_tim / ext_up / ext_up_pro) 
       ↓ (drained by jobs/executor.py)
HTTPS POST cron.php?Command=…&update_id=…&cron_secret=…
       ↓
PHP Bot Command Execution → BotListAPI / Telegram API
```

See [SCHEDULING_ARCHITECTURE.md](../SCHEDULING_ARCHITECTURE.md) for full architectural documentation.

## Setup

```bash
cp .env.example .env
# fill DB_*, CRON_SECRET (must match bot-factory), TELEGRAM_*
pip install -r requirements.txt
python main.py
```

`CRON_SECRET` is required for web hits to `cron.php` after the bot-factory security hardening.

