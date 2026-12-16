import pytest

from app.public_read_plan import Route, select


@pytest.mark.parametrize('text', [
    'Could you look up the FastAPI 0.115.0 release on GitHub?',
    'Please check the GitHub release for FastAPI 0.115.0.',
    'فيك تتأكدلي من إصدار FastAPI 0.115.0 ع غيت هاب؟',
    'ممكن تجيبلي إصدار FastAPI 0.115.0 على جيت هاب؟',
])
def test_supported_operations_prefer_connector_regardless_of_browser_availability(text):
    assert select(text,connector=True,browser=True).route is Route.CONNECTOR
    assert select(text,connector=True,browser=False).route is Route.CONNECTOR
    assert select(text,connector=False,browser=True).route is Route.HOLD


@pytest.mark.parametrize('text', [
    'What is the page title at https://playwright.dev/docs/test-assertions?',
    'Can you open playwright.dev/docs/test-assertions and tell me its title?',
    'فيك تفتح playwright.dev/docs/test-assertions وتقلي شو عنوان الصفحة؟',
    'شو عنوان صفحة playwright.dev/docs/test-assertions؟',
])
def test_other_approved_read_uses_browser_only_when_allowed(text):
    assert select(text,connector=True,browser=True).route is Route.BROWSER
    assert select(text,connector=False,browser=True).route is Route.BROWSER
    assert select(text,connector=True,browser=False).route is Route.HOLD


@pytest.mark.parametrize('text', [
    'Open https://unknown.invalid/x and tell me its page title.',
    'Open https://playwright.dev/docs/intro and tell me the page title',
    'Open https://playwright.dev/docs/test-assertions?x=1 and tell me its title',
    'Open https://playwright.dev/docs/test-assertions and tell me its title and log in',
    'Check the release for FastAPI 0.115.1 on GitHub',
    'Open the GitHub release URL and submit a form',
    'شو عنوان صفحة https://playwright.dev/docs/test-assertions؟\nوبعدين اعمل تسجيل دخول',
])
def test_unapproved_or_mixed_request_is_held(text):
    assert select(text,connector=True,browser=True).route is Route.HOLD


def test_normal_chat_is_not_a_browser_or_connector_intent():
    assert select('كيفك اليوم؟',connector=True,browser=True) is None
