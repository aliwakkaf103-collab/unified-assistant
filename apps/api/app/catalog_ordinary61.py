"""Exact public mathematics and plotting documentation references."""
from __future__ import annotations

from app.catalog_static_page import fixed_document_reference


def waterloo_math_courseware_reference(text: str) -> str | None:
    return fixed_document_reference(text,r'(waterloo open math courseware|مرجع الرياضيات المفتوح من واترلو)',
                                    'https://courseware.cemc.uwaterloo.ca/42',
                                    "CEMC's Open Courseware - Grades 9/10/11 Linear Relations, Analytic Geometry, Data Management, and Statistics",
                                    'Grades 9/10/11 open mathematics courseware (Waterloo CEMC)')


def matplotlib_histogram_reference(text: str) -> str | None:
    return fixed_document_reference(text,r'(matplotlib histogram reference|مرجع المدرج التكراري من ماتبلوتليب)',
                                    'https://matplotlib.org/3.11.2/gallery/statistics/hist.html',
                                    'Histograms '+chr(0x2014)+' Matplotlib 3.11.2 documentation',
                                    'Histograms (Matplotlib 3.11.2 documentation)')


ROUTES=(
    ('waterloo-open-math-reference',waterloo_math_courseware_reference,'Waterloo CEMC courseware'),
    ('matplotlib-histogram-reference',matplotlib_histogram_reference,'Matplotlib documentation'),
)
