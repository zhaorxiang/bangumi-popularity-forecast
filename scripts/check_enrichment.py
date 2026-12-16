"""Regression checks for future information leakage, deduplication and missingness."""
import copy
from enrich_data import historical_eligible,rank_reviews
b={'text':'作品节奏不错','comment_id':'a','reply_count':2,'published_at':'2026-01-01T00:00:00+00:00','observed_at':'2026-01-02T00:00:00+00:00','engagement_observed_at':'2026-01-02T00:00:00+00:00','ranking_uses_engagement':True,'text_version_verified':True}
assert historical_eligible(b,'2026-01-03T00:00:00+00:00')
assert not historical_eligible(b,'2026-01-01T12:00:00+00:00')
assert not historical_eligible(dict(b,text_version_verified=False),'2026-01-03T00:00:00+00:00')
assert not historical_eligible(dict(b,engagement_observed_at=None),'2026-01-03T00:00:00+00:00')
assert not historical_eligible(dict(b,updated_at='2026-01-04T00:00:00+00:00'),'2026-01-03T00:00:00+00:00')
rows=[b,dict(b,comment_id='b',text='对剧情不满意',reply_count=9),dict(b,comment_id='c',reply_count=20),dict(b,comment_id='d',text='未知互动',reply_count=None)]
assert [r['comment_id'] for r in rank_reviews(rows)]==['c','b']
assert len(rank_reviews([dict(b,author_id='same'),dict(b,author_id='same',text='另一条评价',comment_id='e')]))==1
print('PASS temporal leakage, missing metrics, duplicate text/authors, negative-review retention')
