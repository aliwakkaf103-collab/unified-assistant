"""Entrypoint of the dedicated staging-only rehearsal package. No fallback."""
from pilot_rehearsal import create_rehearsal_app

app = create_rehearsal_app()
