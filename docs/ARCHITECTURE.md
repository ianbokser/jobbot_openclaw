# Arquitectura JobBot

## Componentes
1. Perfil de usuario
2. Ingesta de ofertas
3. Matching
4. Tailoring de CV
5. Cola de revisión
6. Aprendizaje por feedback
7. Reset de aprendizaje

## Modelo reusable
Cada usuario tiene:
- profile.json
- cv-base.md / cv-base.txt / cv-base.json
- learning.json
- applications.json
- offers.json

Nada debe quedar hardcodeado a una sola persona.
