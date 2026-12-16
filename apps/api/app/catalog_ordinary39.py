"""Exact public educational page references; never request image files or execute HTML."""
from __future__ import annotations

import re

from app.catalog_common import fail,need
from app.catalog_static_page import exact_page_title


def eso_orion_archive(text: str) -> str | None:
    if not re.fullmatch(r'(eso orion archive|سجل سديم الجبار بمرصد أوروبا)[؟?]?',text.strip(),re.I):
        return None
    ar='سديم' in text
    url='https://www.eso.org/public/images/eso1625a/'
    try:
        need(exact_page_title(url,'A deep infrared view of the Orion Nebula from HAWK-I | ESO'))
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من السجل المحدد لسديم الجبار.', 'The exact ESO Orion reference could not be verified.')
    return f'A deep infrared view of the Orion Nebula from HAWK-I (ESO eso1625a)\n{url}'


def noirlab_orion_visible(text: str) -> str | None:
    if not re.fullmatch(r'(noirlab orion visible|سجل سديم الجبار المرئي من نويرلاب)[؟?]?',text.strip(),re.I):
        return None
    ar='سديم' in text
    url='https://noirlab.edu/public/images/noirlab2630d/'
    try:
        need(exact_page_title(url,'Exploring the Hidden Universe: Orion Nebula (visible) | NOIRLab'))
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من السجل المرئي المحدد بسديم الجبار.', 'The exact NOIRLab visible-light Orion reference could not be verified.')
    return f'Exploring the Hidden Universe: Orion Nebula (visible) (NOIRLab noirlab2630d)\n{url}'


def mit_linear_algebra_archive(text: str) -> str | None:
    if not re.fullmatch(r'(mit linear algebra course archive|أرشيف الجبر الخطي بمعهد إم آي تي)[؟?]?',text.strip(),re.I):
        return None
    ar='الجبر' in text
    url='https://ocw.mit.edu/courses/18-06-linear-algebra-spring-2010/'
    try:
        need(exact_page_title(url,'Linear Algebra | Mathematics | MIT OpenCourseWare'))
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من صفحة الأرشيف لمقرر الجبر الخطي.', 'The MIT OpenCourseWare Linear Algebra archive could not be verified.')
    note='أرشيف المقرر، مو عرض تسجيل أو شهادة.' if ar else 'Archived course material, not enrollment or a certificate.'
    return f'Linear Algebra (MIT OpenCourseWare 18.06, Spring 2010)\n{url}\n{note}'


ROUTES=(
    ('eso-orion-archive',eso_orion_archive,'European Southern Observatory image archive'),
    ('noirlab-orion-visible',noirlab_orion_visible,'NSF NOIRLab educational image catalog'),
    ('mit-linear-algebra-archive',mit_linear_algebra_archive,'MIT OpenCourseWare'),
)
