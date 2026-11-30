"""Ganze Konturen-Matrix (alle Profilarten × alle kritischen Konturen, 74 Teile), langsam: nur mit --langsam bzw. beim
Sammel-Release. Die Auswahl läuft bei jedem Pull Request (test_konturen_matrix.py).

Aufruf: python tests/test_konturen_matrix_alle.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import test_konturen_matrix as km  # noqa: E402

if __name__ == "__main__":
    n = km.pruefen(None)
    print(f"Konturen-Matrix: alle {n} Teile wie in der STEP.")
