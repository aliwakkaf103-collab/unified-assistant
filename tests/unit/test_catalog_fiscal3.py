from datetime import datetime, timezone
from unittest.mock import patch

from app import catalog_fiscal3 as fiscal
from app.verified_source_reply import ProviderStatus


def test_three_exact_sources_and_units():
    today = datetime.now(timezone.utc)
    cases = [
        (fiscal.bank_of_canada, 'bank of canada usd cad', fiscal.CANADA, {'recent': '1'},
         {'observations': [{'d': today.date().isoformat(), 'FXUSDCAD': {'v': '1.4412'}}]}, '1 USD = 1.4412 CAD'),
        (fiscal.brazil_selic, 'فائدة سيليك اليومية؟', fiscal.BRAZIL, {'formato': 'json'},
         [{'data': today.strftime('%d/%m/%Y'), 'valor': '0.050788'}], '0.050788% لليوم'),
        (fiscal.treasury_debt, 'us treasury total debt', fiscal.TREASURY, {'page[size]': '1', 'sort': '-record_date'},
         {'data': [{'record_date': today.date().isoformat(), 'tot_pub_debt_out_amt': '35000000000001.00',
                    'debt_held_public_amt': '27000000000001.00', 'intragov_hold_amt': '8000000000000.00'}]}, '$35,000,000,000,001.00'),
    ]
    for route, phrase, url, params, reply, expected in cases:
        with patch.object(fiscal.public_provider_http, 'get', return_value=reply) as get:
            assert route('What is ' + phrase) is None
            get.assert_not_called()
            answer = route(phrase)
            assert expected in answer and url in answer
            get.assert_called_once_with(url, params)


def test_refuses_stale_dates_and_wrong_or_unreconciled_values():
    today = datetime.now(timezone.utc).date().isoformat()
    for payload in (
        {'observations': [{'d': '2000-01-01', 'FXUSDCAD': {'v': '1.40'}}]},
        {'observations': [{'d': today, 'FXJPYCAD': {'v': '1.40'}}]},
        {'observations': [{'d': today, 'FXUSDCAD': {'v': 'nan'}}]},
    ):
        with patch.object(fiscal.public_provider_http, 'get', return_value=payload):
            assert isinstance(fiscal.bank_of_canada('bank of canada usd cad'), ProviderStatus)
    with patch.object(fiscal.public_provider_http, 'get', return_value={'data': [{'record_date': today,
                      'tot_pub_debt_out_amt':'3000000000000','debt_held_public_amt':'100','intragov_hold_amt':'42'}]}):
        assert isinstance(fiscal.treasury_debt('us treasury total debt'), ProviderStatus)


def test_path_guards_refuse_noncanonical_targets_without_request():
    with patch.object(fiscal.public_provider_http.httpx, 'stream') as stream:
        for u in (fiscal.CANADA + '/other', fiscal.BRAZIL + '/all', fiscal.TREASURY + '?anything=1'):
            try:
                fiscal.public_provider_http.get(u, {})
            except ValueError as e:
                assert 'path not permitted' in str(e)
            else:
                raise AssertionError('Unexpectedly accepted URL')
        stream.assert_not_called()
