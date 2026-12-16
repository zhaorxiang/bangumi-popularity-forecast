"""Regression checks for work grouping, label timing, and target-free selection."""
import copy
from datetime import datetime, timedelta, timezone
import unittest
from prepare_eighth_holdout import select_groups


class TemporalHoldoutTests(unittest.TestCase):
    def make_rows(self):
        rows = []
        start = datetime(2020, 1, 1, tzinfo=timezone.utc)
        for i in range(80):
            premiere = start + timedelta(weeks=i)
            for origin in [3, 4]:
                rows.append({'subject_id': i, 'premiere': premiere.date().isoformat(),
                    'origin': origin, 'forecast_cutoff': (premiere + timedelta(weeks=origin)).isoformat(),
                    'label_available': (premiere + timedelta(weeks=12)).isoformat(), 'target_score': 7.0})
        return rows

    def test_purge_and_grouping(self):
        rows = self.make_rows()
        assign, reasons, p = select_groups(rows)
        self.assertEqual(p['heldout_works'], 10)
        self.assertEqual({k for k, s in assign.items() if s == 'test'}, set(range(70, 80)))
        self.assertTrue(reasons)
        for earlier, later in [('train', 'validation'), ('validation', 'test')]:
            labels = [datetime.fromisoformat(r['label_available']) for r in rows if assign.get(r['subject_id']) == earlier]
            origins = [datetime.fromisoformat(r['forecast_cutoff']) for r in rows if assign.get(r['subject_id']) == later]
            self.assertLess(max(labels), min(origins))

    def test_target_and_row_order_do_not_select_cohort(self):
        rows = self.make_rows()
        expected = select_groups(rows)[:2]
        altered = copy.deepcopy(rows)[::-1]
        for r in altered:
            r['target_score'] = 1.0 if r['subject_id'] % 2 else 10.0
        self.assertEqual(select_groups(altered)[:2], expected)

    def test_unmatured_labels_cannot_enter_training(self):
        rows = self.make_rows()
        for r in rows:
            r['label_available'] = '2100-01-01T00:00:00+00:00'
        with self.assertRaises(ValueError):
            select_groups(rows)


if __name__ == '__main__':
    unittest.main()
