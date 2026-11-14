"""Errores del dominio del presupuestador. Sin datos personales en los mensajes."""


class ErrorDeDominio(Exception):
    """Base de los errores de reglas de negocio."""


class TransicionInvalida(ErrorDeDominio):
    """Un cambio de estado que el ciclo de vida del presupuesto no permite."""
