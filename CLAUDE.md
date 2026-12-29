# Janus

- Todo el trabajo de esta carpeta se escribe en español rioplatense: código, comentarios, documentos y commits. El chat con David es en inglés.
- Janus es la solución para InmoPlus, una empresa ficticia. Los datos y el código de InmoPlus van en la carpeta `inmoplus`.
- Primero un MVP; la complejidad se suma cuando hace falta.
- El dominio de cada historia (`dominio.py`, o la carpeta `dominio/` si creció) no importa LangChain, Qdrant ni NVIDIA. Eso va en `adaptadores/`.
- Janus nunca aplica filtros de búsqueda por su cuenta: los elige la persona.
