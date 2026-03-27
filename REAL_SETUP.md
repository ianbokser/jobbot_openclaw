# JobBot - Setup real para uso personal

## Objetivo
Dejar JobBot listo para empezar a usarlo con datos reales y maximizar chances de entrevista.

## Paso 1 — CV real
Necesito un CV tuyo en alguno de estos formatos:
- Markdown (.md)
- texto (.txt)
- PDF (menos ideal, pero sirve para extraer)

Ideal:
- un CV base general
- opcionalmente variantes (backend, data, producto, etc.)

## Paso 2 — perfil profesional real
Hay que definir:
- nombre
- email
- roles objetivo
- skills reales
- seniority
- idiomas
- preferencia remoto o no
- ubicaciones aceptables

## Paso 3 — fuentes reales
Definir qué fuentes querés usar primero:
- LinkedIn jobs
- Greenhouse boards
- Lever boards
- páginas de careers
- RSS de jobs
- empresas objetivo

## Paso 4 — workflow real
Flujo recomendado:
1. cargar perfil
2. cargar CV
3. agregar fuentes reales
4. ingerir ofertas
5. revisar queue
6. generar tailoring
7. generar mensaje
8. marcar outcome real

## Comandos base
### iniciar app
```bash
bash /jobbot/scripts/run-app.sh
```

### crear perfil real
```bash
python3 /jobbot/app/jobbot.py set-profile --user ian --name "Ian" --email "tu_mail" --roles backend python --skills python sql docker api --seniority junior --languages es en --remote true
```

### importar CV real
```bash
python3 /jobbot/app/jobbot.py import-cv --user ian --file /ruta/cv.md
```

### agregar fuentes
```bash
python3 /jobbot/app/jobbot.py add-source --user ian --kind web --url 'https://boards.greenhouse.io/empresa' --label 'Empresa'
python3 /jobbot/app/jobbot.py add-source --user ian --kind web --url 'https://jobs.lever.co/empresa' --label 'Empresa Lever'
python3 /jobbot/app/jobbot.py add-source --user ian --kind rss --url 'https://ejemplo.com/jobs.rss' --label 'RSS Jobs'
```

### ingerir y rankear
```bash
python3 /jobbot/app/jobbot.py ingest-sources --user ian
python3 /jobbot/app/jobbot.py rank-offers --user ian
python3 /jobbot/app/jobbot.py build-review-queue --user ian --limit 20
```

### tailoring
```bash
python3 /jobbot/app/jobbot.py tailor-cv --user ian --offer-id OFFER_ID
python3 /jobbot/app/jobbot.py generate-message --user ian --offer-id OFFER_ID --template message.md
```

### aprendizaje real
```bash
python3 /jobbot/app/jobbot.py record-outcome --user ian --offer-id OFFER_ID --outcome interview
python3 /jobbot/app/jobbot.py learning-report --user ian
```

## Qué necesito de vos para seguir en serio
1. tu CV
2. roles objetivo
3. skills reales
4. si querés remoto o híbrido o presencial
5. países/ciudades aceptables
6. fuentes o empresas que quieras priorizar

Con eso ya podemos empezar a usar JobBot con datos reales.
