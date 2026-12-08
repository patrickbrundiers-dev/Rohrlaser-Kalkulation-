# Feste Zahlentypen für den Simplex der Schnittmuster, nur beim Übersetzen mit Cython (kompilieren.py); als Python
# läuft optimierung.py unverändert. Die Zeilen sind array("d"), übersetzt als Speicheransicht (double[:]) gelesen
# und geschrieben. Jede Zahl ist ein double wie ein Python-float, gerechnet wird dieselbe Operation in derselben
# Reihenfolge: das Ergebnis ist bitgleich (Supportpaket 04.12.2026, Nesting-Vergleich).
import cython


@cython.locals(j=cython.Py_ssize_t, zv=cython.double[:])
cpdef Py_ssize_t _simplex_spalte(z, Py_ssize_t bis)


@cython.locals(r=cython.Py_ssize_t, i=cython.Py_ssize_t, best=cython.double, v=cython.double, q=cython.double)
cpdef tuple _simplex_zeile(list tab, Py_ssize_t m, Py_ssize_t e, list basis)


@cython.locals(p=cython.double, y=cython.double, j=cython.Py_ssize_t, zv=cython.double[:], nz=list)
cpdef tuple _simplex_pivotzeile(tr, Py_ssize_t e)


@cython.locals(lz=cython.Py_ssize_t, i=cython.Py_ssize_t, j=cython.Py_ssize_t, f=cython.double, tv=cython.double[:],
               zv=cython.double[:])
cpdef _simplex_schritt(list tab, z, Py_ssize_t m, Py_ssize_t r, Py_ssize_t e, zeile, list nz)


@cython.locals(j=cython.Py_ssize_t, tv=cython.double[:], zv=cython.double[:])
cpdef _abziehen(ziel, double f, zeile, list nz)
