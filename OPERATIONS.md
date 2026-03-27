# JobBot Operations

## Arranque
```bash
bash /jobbot/scripts/run-app.sh
```

## Healthchecks
```bash
python3 /jobbot/app/jobbot.py doctor --user demo3
python3 /jobbot/app/jobbot.py status --user demo3
python3 -m py_compile /jobbot/app/jobbot.py /jobbot/app/web.py
python3 -m unittest /jobbot/tests/test_jobbot.py
```

## Backup
```bash
python3 /jobbot/app/jobbot.py backup-user-data --user demo3
```

## Systemd
```bash
cp /jobbot/config/jobbot-web.service.example /etc/systemd/system/jobbot-web.service
systemctl daemon-reload
systemctl enable --now jobbot-web
```
