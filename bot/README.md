# Бот: запуск и обслуживание

## 1. Установка

```bash
cd binop/bot
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Заполнить `.env`:

- `BOT_TOKEN` — токен **нового** бота (старый из `bonus_bot/bot.py` сначала отозвать);
- `ADMIN_IDS` — твой Telegram ID и ID того, кто будет отправлять сигналы;
- `BROKER_NAME`, `BROKER_LINK` — партнёрская ссылка, `{subid}` подставится;
- `PUBLIC_BASE_URL` — адрес сервера, если нужен трекинг кликов;
- `POSTBACK_SECRET` — случайная строка;
- `PAYOUT_PERCENT` — выплата брокера, для расчёта безубытка.

## 2. Запуск

```bash
python -m app.main
```

Поднимется long polling и сервер на `http://0.0.0.0:8080`.

Проверка:

```bash
curl http://127.0.0.1:8080/health
```

## 3. Команды

Пользователь:

- `/start` — старт, 18+, меню;
- `/signals` — последние 10 сигналов;
- `/stats` — винрейт и точка безубытка;
- `/course` — 7 уроков;
- `/broker` — ссылка с дисклеймером.

Админ:

- `/signal EURUSD buy 12:35 1.0850 1.0845 отбой от поддержки` — создать и разослать;
- `/close 12 win` — закрыть сигнал (`win` / `lose` / `void`);
- `/export` — CSV со всеми сигналами;
- `/adminstats` — пользователи, клики, винрейт, события партнёрки.

Партнёры:

- `/partner_add 1 35 Канал Ивана` — добавить партнёра (ID, доля, название);
- `/partner_access 1 123456789` — выдать партнёру доступ к `/mystats`;
- `/partner_link 1` — ссылка вида `https://t.me/<bot>?start=p01` и отчёт;
- `/partners` — список партнёров со статистикой;
- `/partner_report 1` — детальный отчёт по партнёру;
- `/mystats` — команда для самого партнёра.

Метка партнёра в ссылке: `p01` или `p01_tgpost`. Она сохраняется за пользователем навсегда и уходит в брокера как subid.

## 4. Постбэк

```
https://<домен>/postback?secret=<секрет>&sub1={sub1}&event=ftd&sum={sum}
```

Проверка локально:

```bash
curl "http://127.0.0.1:8080/postback?secret=change-me-please&sub1=123&event=ftd&sum=50"
```

## 5. Тесты

```bash
.venv/bin/pytest
```

22 теста: БД, парсинг сигналов, расчёт безубытка, постбэки, редирект кликов.

## 6. VPS (после первых денег)

```bash
# Ubuntu, Python 3.11+
apt update && apt install -y python3-venv
git clone <repo> /opt/binop && cd /opt/binop/bot
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env && nano .env
```

systemd-юнит `/etc/systemd/system/binop.service`:

```ini
[Unit]
Description=binop signal bot
After=network.target

[Service]
WorkingDirectory=/opt/binop/bot
ExecStart=/opt/binop/bot/.venv/bin/python -m app.main
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

```bash
systemctl enable --now binop
journalctl -u binop -f
```

## 7. Если что-то сломалось

- Бот молчит — проверить токен и `journalctl`.
- Кнопка брокера не работает — `BROKER_LINK` пуст или без `{subid}`.
- Постбэки не приходят — секрет, URL, метод (GET/POST), доступность сервера извне.
- Статистика пустая — сигналы не закрыты: `/close <id> win|lose`.
