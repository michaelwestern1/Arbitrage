"""Conservative supported market keys shared by discovery and validation."""
import re

# Exact market keys documented for the provider. For additional keys, add a
# captured schema fixture and explicit mapping rather than fuzzy market matching.
STATS = {'player_points','player_rebounds','player_assists','player_threes','player_steals','player_blocks',
         'player_passing_yards','player_rushing_yards','player_receiving_yards','player_receptions',
         'player_passing_completions','player_pass_completions','player_shots_on_goal','player_goals',
         'player_saves','player_strikeouts','player_hits','player_total_bases'}
PERIOD = r'(?:q[1-4]|p[1-3]|first_half|second_half|first_period|second_period|third_period)'

def kind(key):
    if key in STATS: return 'subject'
    if re.fullmatch(PERIOD+r'_handicap',key) or key in ('alternate_handicap','alternate_spreads'): return 'spread'
    if re.fullmatch(PERIOD+r'_over_under',key) or key in ('alternate_over_under','alternate_totals'): return 'total'
    if re.fullmatch(PERIOD+r'_h2h',key): return 'winner'
    # Team totals keyed by home/away are unsafe without explicit team subject.
    if key in ('team_total_home','team_total_away'): return 'team'
    return None


def raw_keys(selection):
    """Decode a narrow raw market selection, excluding unsupported shapes."""
    if not isinstance(selection,str) or not selection.startswith('raw:'):
        return None
    keys=selection[4:].split(',')
    if not 1<=len(keys)<=20 or len(set(keys))!=len(keys) or any(not kind(k) for k in keys):
        raise ValueError('Unsupported or duplicate advanced market key (maximum 20)')
    return keys


def catalog_keys(payload):
    raw=payload.get('markets',{}).get('raw',[]) if isinstance(payload,dict) and isinstance(payload.get('markets'),dict) else []
    if not isinstance(raw,list): raise ValueError('Invalid provider market catalogue')
    keys=set()
    for x in raw:
        k=x if isinstance(x,str) else x.get('key') if isinstance(x,dict) else None
        if isinstance(k,str) and kind(k): keys.add(k)
    return sorted(keys)

# Explicit league/statistic compatibility; no cross-stat equivalence.
PLAYER_STATS_BY_LEAGUE = {
    'basketball_nba': {'player_points','player_rebounds','player_assists','player_threes','player_steals','player_blocks'},
    'icehockey_nhl': {'player_points','player_assists','player_shots_on_goal','player_goals','player_saves'},
    'americanfootball_nfl': {'player_passing_yards','player_rushing_yards','player_receiving_yards','player_receptions','player_passing_completions','player_pass_completions'},
    'baseball_mlb': {'player_strikeouts','player_hits','player_total_bases'},
}

def compatible_player_stat(league,key):
    return key in PLAYER_STATS_BY_LEAGUE.get(league,set())
