"""Ejecuta y guarda los notebooks E1 con el Python del entorno invocante."""
import datetime as dt
import json
import os
from pathlib import Path
import sys
import time

import nbformat
from nbclient import NotebookClient
from jupyter_client import KernelManager
from jupyter_client.kernelspec import KernelSpecManager

ROOT = Path(__file__).resolve().parents[1]


def main():
    artifact = ROOT / 'artifacts/E1'
    kernels = artifact / 'jupyter/kernels'
    spec_dir = kernels / 'odd-local'
    spec_dir.mkdir(parents=True, exist_ok=True)
    environment = {'PYTHONUTF8': '1'}
    for variable, directory in [('IPYTHONDIR', 'ipython'), ('JUPYTER_RUNTIME_DIR', 'runtime'), ('JUPYTER_CONFIG_DIR', 'config')]:
        path = artifact / 'jupyter' / directory
        path.mkdir(parents=True, exist_ok=True)
        environment[variable] = str(path)
    (spec_dir / 'kernel.json').write_text(json.dumps({
        'argv': [sys.executable, '-m', 'ipykernel_launcher', '-f', '{connection_file}'],
        'display_name': 'Python (.venv tpi-ODD)', 'language': 'python', 'env': environment,
    }), encoding='utf-8')
    base = ROOT / 'notebooks/E1-ingenieria-datos'
    paths = [base/'00_reconocimiento_fuentes.ipynb',
             base/'bronze/01_ingesta_bronze.ipynb',
             base/'silver/02_normalizacion_silver.ipynb',
             base/'gold/03_modelado_gold.ipynb']
    runs = []
    for path in paths:
        print('Ejecutando', path.relative_to(ROOT), flush=True)
        notebook = nbformat.read(path, as_version=4)
        manager = KernelManager(kernel_name='odd-local', kernel_spec_manager=KernelSpecManager(kernel_dirs=[str(kernels)]))
        client = NotebookClient(notebook, km=manager, timeout=1200, resources={'metadata': {'path': str(path.parent)}})
        started = time.perf_counter()
        try:
            client.execute()
            nbformat.write(notebook, path)
            runs.append({'notebook': path.relative_to(ROOT).as_posix(), 'status': 'ok', 'seconds': round(time.perf_counter()-started, 2), 'executed_cells': sum(c.cell_type=='code' and c.execution_count is not None for c in notebook.cells)})
        except Exception as error:
            nbformat.write(notebook, path)
            runs.append({'notebook': path.relative_to(ROOT).as_posix(), 'status': 'error', 'error': str(error)})
            (artifact / 'ejecucion_notebooks.json').write_text(json.dumps({'at': dt.datetime.now(dt.timezone.utc).isoformat(), 'runs': runs}, ensure_ascii=False, indent=2), encoding='utf-8')
            raise
        finally:
            if manager.has_kernel:
                manager.shutdown_kernel(now=True)
    (artifact / 'ejecucion_notebooks.json').write_text(json.dumps({'at': dt.datetime.now(dt.timezone.utc).isoformat(), 'python': sys.executable, 'runs': runs}, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(runs, ensure_ascii=False, indent=2), flush=True)


if __name__ == '__main__':
    main()
