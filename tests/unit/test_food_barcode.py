from app import food_barcode as f, quick_answers


def test_product_lookup(monkeypatch):
    calls=[]

    def get(url,args):
        calls.append((url,args))
        return {'status':1,'product':{'code':'3017620422003','product_name':'Nutella'}}

    monkeypatch.setattr(f.public_provider_http,'get',get)
    assert 'Nutella' in quick_answers._provider_answer('باركود الغذاء: 3017620422003')
    assert 'not valid' in quick_answers._provider_answer('food barcode: 3017620422004')
    assert calls == [('https://world.openfoodfacts.org/api/v2/product/3017620422003.json',{'fields':'code,product_name'})]
