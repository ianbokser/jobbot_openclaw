# JobBot

Sistema reusable de scouting laboral + matching + tailoring de CV + cola de revisión + aprendizaje por feedback.

## Estado
Base funcional endurecida y ya orientada a app local persistente.

## Arranque simple
```bash
bash /jobbot/scripts/run-app.sh
```
Eso inicializa SQLite y levanta el panel web.

## Componentes
- CLI: `/jobbot/app/jobbot.py`
- Panel web local: `/jobbot/app/web.py`
- Datos JSON por usuario: `/jobbot/data/users/<user_id>/`
- DB SQLite principal: `/jobbot/data/jobbot.db`
- Plantillas globales: `/jobbot/templates/`
- Operación: `/jobbot/OPERATIONS.md`

## Mejoras recientes
- SQLite para ofertas, aplicaciones y review queue
- panel web más usable
- fuentes `rss` y `web`
- tests con `unittest`
- app arrancable con un comando
