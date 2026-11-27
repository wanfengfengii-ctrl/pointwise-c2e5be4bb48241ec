import hashlib
import json

from tests.loopback import HTTPCase, counts, permission


def changed_receipt(receipt, **changes):
    body = {key: value for key, value in receipt.items() if key != 'receipt_id'}
    body.update(changes)
    encoded = json.dumps(body, sort_keys=True, separators=(',', ':')).encode('ascii')
    return {**body, 'receipt_id': 'receipt-' + hashlib.sha256(encoded).hexdigest()}


class TestClosing(HTTPCase):
    def _close(self, close_id='close-S', show='S', status=200):
        return self.library('/close', {'show_id': show, 'close_id': close_id}, status=status)

    def _checked_count(self):
        return counts(self.desks.library_path, 'checked_receipts')['checked_receipts']

    def test_reverse_receipt_order(self):
        self.open_show('P3', 'P1')
        self.register()
        p3 = self.complete_position('P3')
        p1 = self.complete_position('P1', window=(3, 5))
        self.assertEqual(self.receive(p1)['missing_positions'], ['P3'])
        self.assertEqual(self.receive(p3)['missing_positions'], [])
        archived = self._close()
        expected = {
            'show_id': 'S', 'close_id': 'close-S', 'entries': [
                {'position': 'P3', 'ticket_id': p3['ticket_id'], 'recording_id': 'A',
                 'window': [1, 4], 'permission_id': 'a', 'receipt': p3},
                {'position': 'P1', 'ticket_id': p1['ticket_id'], 'recording_id': 'A',
                 'window': [3, 5], 'permission_id': 'a', 'receipt': p1},
            ],
        }
        self.assertEqual(archived, expected)
        self.assertEqual([p3['samples'], p1['samples']], [[4, 0, 4], [4, 8]])
        self.desks.restart('library')
        self.assertEqual(self.library('/archive', show_id='S'), expected)
        self.assertEqual(self.library('/archive', close_id='close-S'), expected)
        self.assertEqual(self._close(), expected)
        self.open_show('P3', show='other')
        self.assertEqual(self._close(show='other', status=409), {'error': 'close_request_conflict'})
        self.assertEqual(self._close(close_id='another', status=409), {'error': 'show_already_sealed'})
        self.assertEqual(counts(self.desks.library_path, 'show_archives'), {'show_archives': 1})

    def test_missing_and_wrong_receipt(self):
        self.open_show('P3', 'P1')
        self.open_show('P1', show='other')
        self.register()
        p3 = self.complete_position('P3')
        p1 = self.complete_position('P1')
        wrong = self.complete_position('P1', show='other')
        self.assertEqual(self.receive(p3)['missing_positions'], ['P1'])
        self.assertEqual(self.receive(wrong, status=409), {'error': 'receipt_show_mismatch'})
        self.assertEqual(self.receive(p3)['missing_positions'], ['P1'])
        self.assertEqual(self._close(status=409), {'error': 'show_incomplete', 'missing_positions': ['P1']})
        self.assertEqual(self._checked_count(), 1)
        self.assertEqual(self.receive(p1)['missing_positions'], [])
        self.assertEqual([entry['receipt'] for entry in self._close()['entries']], [p3, p1])

    def test_source_mismatch(self):
        self.open_show('P')
        self.register(grants=[permission('a', 0, 5), permission('alternate', 0, 5)])
        self.register('B', [9, 9, 9, 9, 9, 4, 0, 4], [permission('b', 5, 8)])
        actual = self.complete_position('P')
        options = [
            {'recording_id': 'B'},
            {'window': [0, 3]},
            {'permission_id': 'alternate'},
            {'recording_id': 'B', 'window': [5, 8], 'permission_id': 'b'},
        ]
        for replacement in options:
            with self.subTest(replacement=replacement):
                candidate = changed_receipt(actual, **replacement)
                self.assertEqual(candidate['samples'], [4, 0, 4])
                self.assertEqual(self.receive(candidate, status=409), {'error': 'receipt_source_mismatch'})
        samples_changed = changed_receipt(actual, samples=[4, 1, 4])
        self.assertEqual(self.receive(samples_changed, status=409), {'error': 'receipt_samples_mismatch'})
        self.receive(changed_receipt(actual, ticket_id='unknown'), status=404)
        self.assertEqual(self._checked_count(), 0)
        self.assertEqual(self._close(status=409)['missing_positions'], ['P'])
        self.assertEqual(self.receive(actual), {'receipt': actual, 'missing_positions': []})
        entry, = self._close()['entries']
        self.assertEqual((entry['recording_id'], entry['window'], entry['permission_id'],
                          entry['receipt']), ('A', [1, 4], 'a', actual))

    def test_receipt_replay(self):
        self.open_show('P3', 'P1')
        self.register()
        p3 = self.complete_position('P3')
        p1 = self.complete_position('P1')
        first = {'receipt': p3, 'missing_positions': ['P1']}
        self.assertEqual(self.receive(p3), first)
        self.assertEqual(self.receive(p3), first)
        self.assertEqual(self._checked_count(), 1)
        self.receive({**p3, 'request_id': 'changed'}, status=409)
        alternative = changed_receipt(p3, request_id='alternative')
        self.assertEqual(self.receive(alternative, status=409), {'error': 'ticket_already_checked'})
        same_request_other_ticket = changed_receipt(p1, request_id=p3['request_id'])
        self.assertEqual(self.receive(same_request_other_ticket, status=409),
                         {'error': 'checked_request_conflict'})
        self.assertEqual(self._checked_count(), 1)
        self.assertEqual(self.receive(p1)['missing_positions'], [])
        self.assertEqual(self.receive(p3), {'receipt': p3, 'missing_positions': []})
        self._close()
        self.assertEqual(self.receive(p3), {'receipt': p3, 'missing_positions': []})
        self.assertEqual(self._checked_count(), 2)

    def test_unsigned_position(self):
        self.open_show('P3', 'P1')
        self.register()
        first = self.complete_position('P3')
        self.assertEqual(counts(self.desks.library_path, 'issued_tickets'), {'issued_tickets': 1})
        self.assertEqual(self.receive(first)['missing_positions'], ['P1'])
        self.assertEqual(self._close(status=409), {'error': 'show_incomplete', 'missing_positions': ['P1']})
        self.library('/archive', status=404, close_id='close-S')
        second = self.complete_position('P1', window=(0, 1))
        self.assertEqual(self.receive(second)['missing_positions'], [])
        archive = self._close()
        self.assertEqual([entry['position'] for entry in archive['entries']], ['P3', 'P1'])
        self.assertEqual([entry['receipt'] for entry in archive['entries']], [first, second])
        self.assertEqual(archive['entries'][1]['receipt']['samples'], [9])
