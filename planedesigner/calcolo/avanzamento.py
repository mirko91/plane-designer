"""Avanzamento dei calcoli lunghi: una funzione `avanza(quota da 0 a 1, testo)` che chi calcola chiama a ogni passo. Può sollevare `Interrotto`."""


def nessuno(*a):
    """Per chi non vuole saperlo."""


def tratto(avanza, a, b, testo=None):
    """L'avanzamento di una parte del lavoro, che va da `a` a `b` del totale. Con `testo` non si leggono quelli della parte."""
    return lambda q, t="": avanza(a + (b - a) * q, testo or t)
