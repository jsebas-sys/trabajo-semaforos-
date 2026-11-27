"""
Runner para probar la ejecución completa de semaforos_inteligentes_barrio_cuba.ipynb
"""
import nbformat
import sys
import traceback
from pathlib import Path

nb_path = Path("semaforos_inteligentes_barrio_cuba.ipynb")
with open(nb_path, "r", encoding="utf-8") as f:
    nb = nbformat.read(f, as_version=4)

global_scope = {}

print(f"Iniciando ejecución de {nb_path.name} ({len(nb.cells)} celdas)...", flush=True)
code_cell_index = 0

for i, cell in enumerate(nb.cells):
    if cell.cell_type == "code":
        code_cell_index += 1
        source = cell.source
        clean_lines = []
        for line in source.splitlines():
            if line.strip().startswith("!"):
                clean_lines.append(f"# {line}")
            else:
                clean_lines.append(line)
        clean_code = "\n".join(clean_lines)

        print(f"\n--- Ejecutando Celda de Código #{code_cell_index} (Celda {i+1}/{len(nb.cells)}) ---", flush=True)
        try:
            exec(clean_code, global_scope)
            print(f"--- Fin Celda #{code_cell_index}: OK ---", flush=True)
        except Exception as e:
            print(f"ERROR en Celda #{code_cell_index}: {e}", flush=True)
            traceback.print_exc()
            sys.exit(1)

print("\n=======================================================", flush=True)
print("🎉 ¡TODAS LAS CELDAS SE EJECUTARON CON ÉXITO SIN ERRORES!", flush=True)
print("=======================================================", flush=True)
