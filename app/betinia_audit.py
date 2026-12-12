"""On-demand Danish Betinia price sample. Never enters research pools."""
from datetime import datetime, timedelta, timezone
from threading import Lock
from time import monotonic
from arbcanada.oddspapi import PapiClient, PapiError, parse_board, ts

SLUG = 'betinia.dk'

class BetiniaAudit:
    def __init__(self, key, reserve=20, max_age=600, client_factory=PapiClient):
        self.key = key
        self.reserve = reserve
        self.max_age = max_age
        self.client_factory = client_factory
        self.lock = Lock()
        self.next_run = 0
        self.last = None

    def status(self):
        return {'configured': bool(self.key), 'running': self.lock.locked(), 'report': self.last}

    def run(self):
        now = datetime.now(timezone.utc)
        report = {'checked_at': now.isoformat(), 'region': 'Denmark (DK), audit only',
                  'rows': [], 'errors': [], 'remaining_estimate': None, 'quota_calls_attempted': 0,
                  'max_age_seconds': self.max_age}
        client = self.client_factory(self.key)
        try:
            client.account()
            report['remaining_estimate'] = client.remaining
            if client.remaining < self.reserve + 3:
                raise PapiError('Insufficient remaining allowance for this audit and reserve')
            # Fixed provider and league; no arbitrary URL, book or market input.
            report['quota_calls_attempted'] += 1
            fixtures = client.get('fixtures', tournamentId=234, statusId=0, hasOdds='true',
                                  bookmakers=SLUG, language='en', **{'from': now.strftime('%Y-%m-%d'),
                                  'to': (now + timedelta(days=7)).strftime('%Y-%m-%d')})
            if not isinstance(fixtures, list):
                raise PapiError('Unexpected fixtures response shape')
            unique = {}
            for f in fixtures:
                if not isinstance(f, dict) or f.get('statusId') != 0 or f.get('tournamentId') != 234:
                    continue
                fid, start = f.get('fixtureId'), ts(f.get('startTime'))
                if isinstance(fid, str) and start and start > now:
                    unique[fid] = f
            chosen = sorted(unique.values(), key=lambda f: ts(f['startTime']))[:2]
            report['fixtures_sampled'] = len(chosen)
            for f in chosen:
                report['quota_calls_attempted'] += 1
                board = client.get('odds', fixtureId=f['fixtureId'], bookmakers=SLUG, language='en', verbosity=3)
                if not isinstance(board, dict) or board.get('fixtureId') != f['fixtureId']:
                    continue
                # The odds endpoint need not include translated names.
                board = {**f, **board}
                for q in parse_board(board, {SLUG}):
                    age = (datetime.now(timezone.utc)-q.updated).total_seconds()
                    report['rows'].append({'fixture': q.event_name, 'outcome': q.outcome, 'decimal': q.odds,
                                           'start': q.commence.isoformat(), 'updated': q.updated.isoformat(),
                                           'age_status': 'future timestamp' if age < 0 else 'stale' if age > self.max_age else 'within age window'})
        except PapiError as e:
            report['errors'].append(str(e))
        except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
            report['errors'].append('Unexpected provider response; audit stopped')
        if report['remaining_estimate'] is not None:
            report['remaining_estimate'] = max(0, report['remaining_estimate']-report['quota_calls_attempted'])
        return report
