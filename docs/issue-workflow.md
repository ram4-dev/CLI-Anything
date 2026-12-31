# Flujo de issues

El trabajo del port a Blood vive en la rama `blood`, la principal de este fork. `main` es una copia de `HKUDS/CLI-Anything` y no se toca. Las reglas para trabajar están en [`blood/AGENTS.md`](../blood/AGENTS.md).

## Perfil rstack

| Clave | Valor |
|---|---|
| dueño | `ram4-dev` |
| labels | `agent:ready`, `agent:running`, `agent:question`, `agent:review`, `agent:failed` |
| complejidad | `complexity:low`: hasta unas 1.000 líneas de Python · `complexity:medium`: hasta unas 3.000 · `complexity:high`: más, o piezas compartidas, concurrencia o formatos propios |
| preparar | `. blood/env.sh && (cd blood && "$BLOOD" pkg fetch)` (desde la raíz; trae el compilador y `uv`; el manifiesto vive en `blood/`). Una vez por máquina, `.rstack/machine-setup.sh`, que en Linux pide administrador |
| verificar | `blood/verify.sh`, sin argumentos: compara contra `origin/blood` y corre lo que el cambio toca. Con `heavy-turn --mem 2G` si está: el pico medido es 1,5 GB, y un adaptador solo tarda menos de un minuto. `heavy-turn` puede hacer cola varios minutos: si mandás la salida a un archivo, mirala ahí antes de creer que se colgó |
| verificar formal | ninguna |
| UI | no hay |
| probar la PR | `gh pr checkout <PR> && . blood/env.sh && blood/build.sh NOMBRE && "blood/dist/$(python3 blood/tools/entry.py --prog NOMBRE)" --help` |
| merge | `gh pr merge <PR> --squash --match-head-commit <HEAD>` hacia `blood`, con `PASS` en ese HEAD y el check `linux` en verde. `macos` corre una vez por día sobre todo y a pedido: si falla, se abre un issue. Nunca hacia `main` ni hacia el repo original |
| checks a ignorar | ninguno |
| checks solo en lista | ninguno |
| prohibido | escribir en `HKUDS/CLI-Anything` · tocar `main` · editar `*/agent-harness/` · publicar paquetes o releases · usar cuentas, claves o datos reales · instalar extensiones de navegador |
| riesgo alto | credenciales, permisos, ejecución de código desde archivos y todo lo que borre o pise datos |

Límites propios:

- Las piezas compartidas (`kit`, `net`, `mcp`, `tools`, `parity/parity.py`, `package.lock`) las cambia de a un issue por vez.
- Una falla de seguridad que siga en el proyecto original no se describe en issues ni PRs: va por el Captain al dueño.
