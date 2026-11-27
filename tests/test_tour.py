import sqlite3
from contextlib import closing

from tests.loopback import HTTPCase, Loopback, counts, permission


class TestTour(HTTPCase):
    def _prepared(self, *positions):
        self.open_show(*positions)
        self.register()
        return [self.issue(position) for position in positions]

    def _play_counts(self):
        return counts(self.desks.tour_path, 'play_log', 'local_receipts')

    def test_disconnected_play(self):
        ticket, = self._prepared('P')
        self.install(ticket)
        self.desks.stop('library')
        receipt = self.play(ticket)
        self.assertEqual((receipt['ticket_id'], receipt['show_id'], receipt['position']),
                         (ticket['ticket_id'], 'S', 'P'))
        self.assertEqual((receipt['recording_id'], receipt['window'], receipt['permission_id'],
                          receipt['samples']), ('A', [1, 4], 'a', [4, 0, 4]))
        with closing(sqlite3.connect(self.desks.tour_path)) as db:
            log = db.execute('''
                SELECT ticket_id, recording_id, start, end, permission_id, sample_count FROM play_log
            ''').fetchall()
        self.assertEqual(log, [(ticket['ticket_id'], 'A', 1, 4, 'a', 3)])
        self.assertEqual(self._play_counts(), {'play_log': 1, 'local_receipts': 1})

    def test_wrong_show(self):
        ticket, = self._prepared('P')
        self.open_show('P', show='other')
        wrong = self.tour('/install', {'show_id': 'other', 'ticket': ticket}, status=409)
        self.assertEqual(wrong, {'error': 'ticket_show_mismatch'})
        self.tour('/play', {**self.play_args(ticket), 'show_id': 'other'}, status=404)
        self.assertEqual(counts(self.desks.tour_path, 'local_shows', 'installations', 'play_log'),
                         {'local_shows': 0, 'installations': 0, 'play_log': 0})
        self.install(ticket)
        self.assertEqual(self.play(ticket)['show_id'], 'S')

    def test_install_conflict(self):
        ticket, = self._prepared('P')
        installed = self.install(ticket)
        self.assertEqual(self.install(ticket), installed)
        changed = {**ticket, 'samples': [4, 9, 4]}
        self.assertEqual(self.tour('/install', {'show_id': 'S', 'ticket': changed}, status=409),
                         {'error': 'ticket_content_mismatch'})
        other_directory = self.directory / 'independent'
        other_directory.mkdir()
        with Loopback(other_directory) as other:
            status, _ = other.request('library', '/open', {'show_id': 'S', 'positions': ['P']})
            self.assertEqual(status, 200)
            status, _ = other.request('library', '/record', {'recording_id': 'B',
                                      'samples': [1, 3, 2], 'permissions': [permission('b', 0, 3)]})
            self.assertEqual(status, 200)
            status, contender = other.request('library', '/issue', self.issue_args(
                recording='B', grant='b', window=(0, 3)))
            self.assertEqual(status, 200)
        self.assertNotEqual(contender['ticket_id'], ticket['ticket_id'])
        rejected = self.tour('/install', {'show_id': 'S', 'ticket': contender}, status=409)
        self.assertEqual(rejected, {'error': 'position_already_installed'})
        self.tour('/play', self.play_args(contender), status=404)
        played = self.play(ticket)
        self.assertEqual(played['samples'], [4, 0, 4])
        self.assertEqual(self.install(ticket), installed)
        self.assertEqual(self.play(ticket), played)
        self.assertEqual(counts(self.desks.tour_path, 'installations', 'play_log', 'local_receipts'),
                         {'installations': 1, 'play_log': 1, 'local_receipts': 1})

    def test_reopen_after_lost_reply(self):
        ticket, = self._prepared('P')
        self.install(ticket)
        args = self.play_args(ticket, 'lost')
        status, original = self.desks.discard_reply('tour', '/play', args)
        self.assertEqual(status, 200, original)
        self.assertEqual(original['samples'], [4, 0, 4])
        self.assertEqual(self._play_counts(), {'play_log': 1, 'local_receipts': 1})
        self.desks.stop('library')
        self.desks.restart('tour')
        self.assertEqual(self.tour('/play', show_id='S', request_id='lost'), original)
        self.assertEqual(self.tour('/play', args), original)
        self.assertEqual(self._play_counts(), {'play_log': 1, 'local_receipts': 1})

    def test_request_conflict(self):
        first, second = self._prepared('P3', 'P1')
        self.install(first)
        self.install(second)
        receipt = self.play(first, 'X')
        self.assertEqual(self.tour('/play', self.play_args(second, 'X'), status=409),
                         {'error': 'play_request_conflict'})
        self.assertEqual(self.tour('/play', self.play_args(first, 'Y'), status=409),
                         {'error': 'ticket_already_played'})
        self.assertEqual(self._play_counts(), {'play_log': 1, 'local_receipts': 1})
        next_receipt = self.play(second, 'Y')
        self.assertEqual(next_receipt['ticket_id'], second['ticket_id'])
        self.assertEqual(self.tour('/play', show_id='S', request_id='X'), receipt)
        self.assertEqual(self._play_counts(), {'play_log': 2, 'local_receipts': 2})

    def test_atomic_first_play(self):
        ticket, = self._prepared('P')
        self.install(ticket)
        args = self.play_args(ticket, 'retry')
        # This trigger lives only in this test's temporary database so HTTP can see it.
        with closing(sqlite3.connect(self.desks.tour_path)) as db, db:
            db.execute('''
                CREATE TRIGGER test_fail_receipt BEFORE INSERT ON local_receipts
                BEGIN SELECT RAISE(ABORT, 'test receipt write failure'); END
            ''')
        try:
            self.assertEqual(self.tour('/play', args, status=500), {'error': 'storage_failure'})
            self.assertEqual(self._play_counts(), {'play_log': 0, 'local_receipts': 0})
            self.tour('/play', status=404, show_id='S', request_id='retry')
        finally:
            with closing(sqlite3.connect(self.desks.tour_path)) as db, db:
                db.execute('DROP TRIGGER test_fail_receipt')
        receipt = self.tour('/play', args)
        self.assertEqual((receipt['request_id'], receipt['samples']), ('retry', [4, 0, 4]))
        self.assertEqual(self.tour('/play', show_id='S', request_id='retry'), receipt)
        self.assertEqual(self._play_counts(), {'play_log': 1, 'local_receipts': 1})
