from app.regions import classify_book

def region(name, provider='oddspapi'):
    return classify_book(name, provider)['region']

def test_ontario_requires_explicit_provider_label():
    assert region('BetMGM (CA - ON)', 'oddsapi') == 'ontario'
    assert region('PROLINE (CA - ON)', 'oddsapi') == 'ontario'
    assert region('betmgm') == 'brand'
    assert region('fanduel') == 'brand'
    assert region('888sport.ca') == 'canada'
    assert region('prolineplus') == 'canada'
    assert region('bet365-nj') == 'us'
    assert region('bet365.de') == 'europe'
    assert region('playalberta') == 'other_ca'
    assert region('Mise-o-jeu (CA - QC)', 'oddsapi') == 'other_ca'
    assert region('unknownbook') == 'unknown'
    assert region('Demo Book 1', 'oddsapi') == 'demo'
    assert region('bet365.co.uk') == 'uk'
    assert region('bet365.com.au') == 'au'
