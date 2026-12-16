"""Read-only references for right-to-left HTML and a speech recognition catalog record."""
from __future__ import annotations

import re

from app import public_provider_http
from app.catalog_common import fail,need
from app.catalog_static_page import fixed_document_reference


def mdn_html_dir_reference(text: str) -> str | None:
    return fixed_document_reference(text,r'(mdn html dir reference|مرجع اتجاه النص في html من mdn|مرجع اتجاه النص في إتش تي إم إل من إم دي إن)',
                                    'https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Global_attributes/dir',
                                    'dir HTML global attribute - HTML | MDN','HTML dir attribute (MDN)')


def whisper_tiny_public_catalog(text: str) -> str | None:
    if not re.fullmatch(r'(whisper tiny public model catalog|فهرس نموذج ويسبر تايني العام)[؟?]?',text.strip(),re.I):
        return None
    ar=bool(re.search(r'[\u0600-\u06ff]',text))
    url='https://huggingface.co/api/models/openai/whisper-tiny'
    try:
        data=public_provider_http.get(url,{})
        need(isinstance(data,dict) and data.get('id')=='openai/whisper-tiny' and data.get('modelId')=='openai/whisper-tiny'
             and data.get('private') is False and data.get('gated') is False and data.get('pipeline_tag')=='automatic-speech-recognition')
    except (TypeError,ValueError):
        return fail(ar,'ما قدرت أتأكد من سجل النموذج العام.', 'The exact public model catalog entry could not be verified.')
    scope='سجل للتعرّف الآلي على الكلام. بدون تحميل النموذج أو إرسال صوت أو تشغيله.' if ar else 'Speech recognition catalog only. No weights downloaded, audio submitted, or model execution.'
    return f'openai/whisper-tiny (Hugging Face model catalog)\n{url}\n{scope}'


ROUTES=(
    ('mdn-html-dir-reference',mdn_html_dir_reference,'MDN Web Docs'),
    ('whisper-tiny-public-catalog',whisper_tiny_public_catalog,'Hugging Face Model Hub'),
)
