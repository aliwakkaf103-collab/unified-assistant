"""Exact public consumer-price and education references."""
from __future__ import annotations

import re
from urllib.parse import urlencode

from app import public_provider_http
from app.catalog_common import fail,need,num
from app.catalog_static_page import exact_page_title


def ine_spain_cpi_dec_2025(text: str) -> str | None:
    if not re.fullmatch(r'(spain cpi index december 2025|مؤشر أسعار إسبانيا ديسمبر 2025)[؟?]?',text.strip(),re.I):
        return None
    ar='إسبانيا' in text
    url='https://servicios.ine.es/wstempus/js/EN/DATOS_SERIE/IPC251852'
    params={'tip':'AM','date':'20251201:20251201'}
    try:
        data=public_provider_http.get(url,params)
        need(isinstance(data,dict) and data.get('COD')=='IPC251852' and data.get('T3_Unidad')=='Index')
        need(isinstance(data.get('Nombre'),str) and data['Nombre'].strip()=='National. Overall index. Index.')
        records=data.get('Data')
        need(isinstance(records,list) and len(records)==1 and isinstance(records[0],dict))
        row=records[0]
        need(row.get('Fecha')=='2025-12-01T00:00:00.000+01:00' and row.get('T3_Periodo')=='M12'
             and row.get('Anyo')==2025 and row.get('T3_TipoDato')=='Final value')
        index=num(row.get('Valor'),0.01,10000)
    except (TypeError,ValueError):
        return fail(ar,'ما قدرت أتأكد من قيمة مؤشر ديسمبر 2025 بإسبانيا.', 'The December 2025 Spain CPI index value could not be verified.')
    label='مؤشر أسعار المستهلك في إسبانيا، ديسمبر 2025' if ar else 'Spain national all-items CPI, December 2025'
    note='قيمة مؤشر تاريخية، مو نسبة تضخم.' if ar else 'Historical index points, not an inflation rate.'
    return f'{label}: {index:.3f}\n{url}?{urlencode(params)}\n{note}'


def inegi_cpi_reference(text: str) -> str | None:
    if not re.fullmatch(r'(mexico cpi reference|مرجع مؤشر أسعار المكسيك)[؟?]?',text.strip(),re.I):
        return None
    ar='المكسيك' in text
    url='https://www.inegi.org.mx/temas/inpc/'
    try:
        need(exact_page_title(url,'Índice Nacional de Precios al Consumidor (INPC). Base 2ª Quincena Julio 2018. Actualización de Canasta y Ponderadores 2024.'))
    except (TypeError,ValueError):
        return fail(ar,'ما قدرت أتأكد من المرجع الرسمي للمؤشر بالمكسيك.', 'The official INEGI consumer price index reference could not be verified.')
    note='صفحة مرجعية، مو قراءة التضخم الحالية.' if ar else 'Reference page, not a current inflation figure.'
    return f'Índice Nacional de Precios al Consumidor (INEGI)\n{url}\n{note}'


def eia_solar_reference(text: str) -> str | None:
    if not re.fullmatch(r'(eia solar explained|مرجع الطاقة الشمسية من إدارة معلومات الطاقة)[؟?]?',text.strip(),re.I):
        return None
    ar='الشمسية' in text
    url='https://www.eia.gov/energyexplained/solar/'
    try:
        need(exact_page_title(url,'Solar explained - U.S. Energy Information Administration (EIA)'))
    except (TypeError,ValueError):
        return fail(ar,'ما قدرت أتأكد من الصفحة المرجعية للطاقة الشمسية.', 'The EIA Solar explained reference could not be verified.')
    return f'Solar explained (U.S. Energy Information Administration)\n{url}'


ROUTES=(
    ('ine-spain-cpi-dec-2025',ine_spain_cpi_dec_2025,'Spain National Statistics Institute'),
    ('inegi-cpi-reference',inegi_cpi_reference,'Mexico INEGI'),
    ('eia-solar-reference',eia_solar_reference,'U.S. Energy Information Administration'),
)
