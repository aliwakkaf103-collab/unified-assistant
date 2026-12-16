"""Exact public South American culture catalog references, without personal data or access checks."""
from __future__ import annotations

import re

from app.catalog_ckan import exact_public_catalog
from app.catalog_common import fail
from app.catalog_socrata import exact_socrata_catalog
from app.catalog_static_page import fixed_document_reference


def montevideo_cultural_spaces_catalog(text: str) -> str | None:
    if not re.fullmatch(r'(montevideo cultural spaces dataset|فهرس مساحات مونتيفيديو الثقافية)[؟?]?',text.strip(),re.I):
        return None
    ar=bool(re.search(r'[\u0600-\u06ff]',text))
    try:
        u=exact_public_catalog('https://catalogodatos.gub.uy/api/3/action/package_show','intendencia-montevideo-espacios-culturales',
                               'Espacios Culturales','c56493bf-e946-41ba-8b8f-ca2d1c05ef5a','intendencia-montevideo')
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من سجل المساحات الثقافية.', 'The Montevideo cultural spaces catalog could not be verified.')
    note='سجل البيانات فقط، بدون عناوين أو أوقات زيارة.' if ar else 'Dataset catalog only, no venues, addresses, or opening hours checked.'
    return f'Espacios Culturales (Intendencia de Montevideo)\n{u}\n{note}'


def chile_digital_library_reference(text: str) -> str | None:
    url='https://www.patrimoniocultural.gob.cl/servicios/accede-la-biblioteca-publica-digital'
    return fixed_document_reference(text,r'(chile digital public library reference|مرجع المكتبة الرقمية العامة في تشيلي)',url,
                                    'Accede a la Biblioteca Pública Digital | Servicio Nacional del Patrimonio Cultural',
                                    'Biblioteca Pública Digital (official service reference only)',expected_og_url=url)


def cartagena_museum_network_catalog(text: str) -> str | None:
    return exact_socrata_catalog(text,r'(cartagena museum network dataset|فهرس شبكة متاحف قرطاجنة)',
                                  'https://www.datos.gov.co/api/views/t4gn-wpiq','t4gn-wpiq',
                                  'Vista Red de Museos de Cartagena y Bolivar Departamento Bolivar','Cultura')


ROUTES=(
    ('montevideo-cultural-spaces-catalog',montevideo_cultural_spaces_catalog,'Uruguay Open Data Catalog'),
    ('chile-digital-library-reference',chile_digital_library_reference,'Chile National Cultural Heritage Service'),
    ('cartagena-museum-network-catalog',cartagena_museum_network_catalog,'Colombia National Open Data Portal'),
)
