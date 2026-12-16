"""Shared delivery state for jobs that cannot safely retry an occurrence."""


class DeliveryUncertain(RuntimeError):
    """A send may have landed and the fallback failed; suppress automatic resend."""
