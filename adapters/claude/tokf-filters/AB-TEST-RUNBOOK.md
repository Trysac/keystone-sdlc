# Runbook A/B de filtros tokf

Objetivo: adoptar un filtro solo si reduce tokens **sin** subir turnos ni coste. Si un filtro sube turnos o coste, se borra.

## Filtros
| Archivo | Comandos | Destino tokf |
|---|---|---|
| `docker.toml` | `docker build`, `buildx build`, `compose`, `pull` | `.tokf/filters/docker/` |
| `tests-js-py.toml` | `pytest`, `vitest`, `jest`, `npm/pnpm test` | `.tokf/filters/tests/` |
| `dotnet-unity.toml` | `dotnet build/test/restore`, Unity batchmode | `.tokf/filters/dotnet/` |

Ruta de usuario alternativa: `~/.config/tokf/filters/` (Windows: `%APPDATA%\tokf`). El filtro de proyecto tiene prioridad.

> Verificado contra el README de tokf (mpecan/tokf, rama main, 2026-11-27): claves `command`, `skip`, `dedup`, `strip_ansi`, `trim_lines`, `collapse_empty_lines`, `[on_success]`/`[on_failure]` con `tail`, y los comandos `tokf verify`, `tokf which`, `tokf gain`, `tokf history show`, `tokf hook install`.
> **No verificado** (CodeBurn no está instalado aquí): `codeburn optimize` y `codeburn act report`. Confirma su sintaxis con `codeburn --help` antes del primer A/B.

## Procedimiento (por filtro, 1 proyecto real)
1. **Preparar:** `tokf hook install` (sin `--global`, solo el proyecto). Copia el filtro a su destino. `tokf verify` y `tokf which "docker build ."` tienen que resolver al filtro nuevo.
2. **Brazo A (sin filtro):** retira el filtro y ejecuta 3 sesiones con la misma tarea tipo (por ejemplo, "arregla el test que falla"). Anota de cada sesión: turnos, tokens de entrada y coste.
   - `codeburn act report` *(no verificado)* para coste y turnos por sesión.
3. **Brazo B (con filtro):** las mismas 3 tareas con el filtro activo.
   - `tokf gain --by-filter` para el ahorro en bytes.
   - `tokf history show` para revisar qué recortó el filtro en cada ejecución.
4. **Sugerencias:** `codeburn optimize` *(no verificado)* sugiere qué comandos generan más ruido.
5. **Decidir:**
   | Resultado B frente a A | Acción |
   |---|---|
   | Menos tokens, mismos turnos o menos, coste igual o menor | Adoptar |
   | Más turnos (el modelo repite el comando o pide la salida completa) | **Borrar el filtro** |
   | Coste igual o mayor | **Borrar el filtro** |
   | Ahorro menor del 10 % | No merece la pena: borrar |
6. **Registrar** en `docs/forensic-baseline.md`: filtro, fecha, A y B (turnos, tokens, coste), decisión.

## Señales de filtro dañino
- `tokf raw last` muestra que el error real estaba en las líneas recortadas.
- El modelo vuelve a ejecutar el comando con `| cat`, `--verbose` o redirige a un archivo.
- Revisa cada trimestre junto con `just eval-prune`.
