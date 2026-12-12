"""Wave 8 route registration: one call from main.py wires every Wave 8 module (P21, P23, P24, P28)."""
from __future__ import annotations

from fastapi import FastAPI

from app.contacts_import import register_contacts_import
from app.documents_reindex import register_document_reindex
from app.knowledge_citations import register_knowledge_citations
from app.onboarding_api import register_onboarding


def register_wave8(app: FastAPI) -> None:
    register_contacts_import(app)
    register_document_reindex(app)
    register_knowledge_citations(app)
    register_onboarding(app)
