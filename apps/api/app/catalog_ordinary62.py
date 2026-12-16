"""Fixed data aggregation documentation references. No user data or example execution."""
from __future__ import annotations

from app.catalog_static_page import fixed_document_reference


def pandas_series_mean_reference(text: str) -> str | None:
    return fixed_document_reference(text,r'(pandas series mean reference|مرجع المتوسط في بانداز)',
                                    'https://pandas.pydata.org/docs/reference/api/pandas.Series.mean.html',
                                    'pandas.Series.mean '+chr(0x2014)+' pandas 3.1.2 documentation',
                                    'pandas.Series.mean (pandas 3.1.2 documentation)')


def vega_lite_aggregation_reference(text: str) -> str | None:
    url='https://vega.github.io/vega-lite/docs/aggregate.html'
    return fixed_document_reference(text,r'(vega lite aggregation reference|مرجع التجميع في فيغا لايت)',
                                    url,'Aggregation | Vega-Lite','Aggregation (Vega-Lite)',expected_og_url=url)


ROUTES=(
    ('pandas-series-mean-reference',pandas_series_mean_reference,'pandas documentation'),
    ('vega-lite-aggregation-reference',vega_lite_aggregation_reference,'Vega-Lite documentation'),
)
