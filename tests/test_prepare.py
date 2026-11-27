from programme.store import initialize_library
from tests.loopback import HTTPCase, counts, permission


class TestPrepare(HTTPCase):
    def test_half_open_preview(self):
        self.open_show('P')
        self.register(grants=[permission('z', 0, 5), permission('a', 1, 4),
                              permission('touching', 4, 5)])
        preview = self.library('/preview', {'recording_id': 'A', 'window': [1, 4]})
        self.assertEqual(preview, {'recording_id': 'A', 'window': [1, 4], 'samples': [4, 0, 4],
                                   'permission_ids': ['a', 'z']})
        ticket = self.issue()
        self.assertEqual((ticket['recording_id'], ticket['window'], ticket['samples'],
                          ticket['permission_id']), ('A', [1, 4], [4, 0, 4], 'a'))

    def test_permission_gap(self):
        self.open_show('P')
        self.register(grants=[permission('short', 1, 3), permission('a', 1, 4)])
        args = self.issue_args(grant='short')
        rejected = self.library('/issue', args, status=409)
        self.assertEqual(rejected['error'], 'permission_does_not_cover_window')
        self.library('/issue', status=404, request_id=args['request_id'])
        ticket = self.library('/issue', {**args, 'permission_id': 'a'})
        self.assertEqual((ticket['position'], ticket['permission_id'], ticket['samples']),
                         ('P', 'a', [4, 0, 4]))
        self.assertEqual(counts(self.desks.library_path, 'issued_tickets'), {'issued_tickets': 1})

    def test_single_grant(self):
        self.open_show('P')
        self.register(grants=[permission('left', 1, 3), permission('right', 3, 4)])
        preview = self.library('/preview', {'recording_id': 'A', 'window': [1, 4]})
        self.assertEqual((preview['samples'], preview['permission_ids']), ([4, 0, 4], []))
        for grant in ('left', 'right'):
            with self.subTest(grant=grant):
                self.assertEqual(self.library('/issue', self.issue_args(grant=grant), status=409),
                                 {'error': 'permission_does_not_cover_window'})
        self.assertEqual(counts(self.desks.library_path, 'issued_tickets'), {'issued_tickets': 0})
        self.register('A-cleared', grants=[permission('full', 1, 4)])
        ticket = self.issue(recording='A-cleared', grant='full')
        self.assertEqual((ticket['position'], ticket['recording_id'], ticket['permission_id'],
                          ticket['samples']), ('P', 'A-cleared', 'full', [4, 0, 4]))

    def test_preview_bounds(self):
        self.library('/preview', {'recording_id': 'missing', 'window': [0, 1]}, status=404)
        self.register(grants=[permission('a', 1, 4)])
        for window in ([1, 1], [4, 3], [-1, 4], [1, 6], [True, 4], [1, 4.0], [1], None):
            with self.subTest(window=window):
                self.library('/preview', {'recording_id': 'A', 'window': window}, status=422)
        preview = self.library('/preview', {'recording_id': 'A', 'window': [0, 1]})
        self.assertEqual((preview['samples'], preview['permission_ids']), ([9], []))
        preview = self.library('/preview', {'recording_id': 'A', 'window': [1, 4]})
        self.assertEqual((preview['samples'], preview['permission_ids']), ([4, 0, 4], ['a']))

    def test_programme_order(self):
        expected = {'show_id': 'S', 'positions': ['P3', 'P1']}
        self.assertEqual(self.open_show('P3', 'P1'), expected)
        self.assertEqual(self.open_show('P3', 'P1'), expected)
        self.library('/open', {'show_id': 'S', 'positions': ['P1', 'P3']}, status=409)
        self.library('/open', {'show_id': 'other', 'positions': ['P1', 'P1']}, status=422)
        self.assertEqual(self.open_show('P3', 'P1'), expected)
        self.assertEqual(counts(self.desks.library_path, 'shows'), {'shows': 1})

    def test_issue_replay(self):
        self.open_show('P')
        self.register()
        args = self.issue_args()
        first = self.library('/issue', args)
        self.desks.restart('library')
        self.assertEqual(self.library('/issue', status=200, request_id=args['request_id']), first)
        self.assertEqual(self.library('/issue', dict(reversed(list(args.items())))), first)
        self.library('/issue', {**args, 'window': [0, 3]}, status=409)
        self.library('/issue', {**args, 'request_id': 'another'}, status=409)
        self.assertEqual(self.library('/issue', args), first)
        self.assertEqual(counts(self.desks.library_path, 'issued_tickets'), {'issued_tickets': 1})

    def test_revision_replay(self):
        grants = [permission('z', 1, 4), permission('a', 0, 5)]
        args = {'recording_id': 'A', 'samples': [9, 4, 0, 4, 8], 'permissions': grants}
        first = self.library('/record', args)
        self.assertEqual(first, {**args, 'permissions': list(reversed(grants))})
        self.assertEqual(self.library('/record', {**args, 'permissions': list(reversed(grants))}),
                         first)
        self.library('/record', {**args, 'samples': [9, 4, 1, 4, 8]}, status=409)
        self.library('/record', {**args, 'permissions': [permission('z', 1, 3), grants[1]]},
                     status=409)
        self.assertEqual(self.library('/record', args), first)
        self.assertEqual(counts(self.desks.library_path, 'recordings', 'permissions'),
                         {'recordings': 1, 'permissions': 2})

    def test_invalid_recording_is_not_registered(self):
        args = {'recording_id': 'A', 'permissions': [permission('a', 0, 1)]}
        for samples in ([], [True], [None], [1.0]):
            with self.subTest(samples=samples):
                self.library('/record', {**args, 'samples': samples}, status=422)
        self.library('/record', {**args, 'samples': [-7], 'permissions': [permission('a', 0, 2)]},
                     status=422)
        self.assertEqual(counts(self.desks.library_path, 'recordings', 'permissions'),
                         {'recordings': 0, 'permissions': 0})
        self.assertEqual(self.library('/record', {**args, 'samples': [-7]})['samples'], [-7])

    def test_repeat_bootstrap(self):
        self.open_show('P4', 'P2', show='custom-show')
        grants = [permission('volunteer', 1, 4), permission('tail', 3, 4)]
        original = self.register('volunteer-v1', [11, -2, 0, -2], grants)
        args = self.issue_args('P4', show='custom-show', recording='volunteer-v1', grant='volunteer')
        ticket = self.library('/issue', args)
        tables = ('shows', 'recordings', 'permissions', 'issued_tickets')
        expected = {'shows': 1, 'recordings': 1, 'permissions': 2, 'issued_tickets': 1}
        self.assertEqual(counts(self.desks.library_path, *tables), expected)
        self.desks.stop('library')
        initialize_library(self.desks.library_path)
        initialize_library(self.desks.library_path)
        self.desks.start('library')
        self.assertEqual(self.open_show('P4', 'P2', show='custom-show')['positions'], ['P4', 'P2'])
        self.assertEqual(self.register('volunteer-v1', [11, -2, 0, -2], grants), original)
        preview = self.library('/preview', {'recording_id': 'volunteer-v1', 'window': [1, 4]})
        self.assertEqual((preview['samples'], preview['permission_ids']), ([-2, 0, -2], ['volunteer']))
        self.assertEqual(self.library('/issue', request_id=args['request_id']), ticket)
        self.assertEqual(self.library('/issue', args), ticket)
        self.assertEqual(counts(self.desks.library_path, *tables), expected)
