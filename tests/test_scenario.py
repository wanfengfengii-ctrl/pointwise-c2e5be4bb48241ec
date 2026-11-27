import json
import unittest
from pathlib import Path

from tests.loopback import HTTPCase, counts


class TestScenario(HTTPCase):
    def test_evening_from_recording_to_archive(self):
        sample_path = Path(__file__).resolve().parents[1] / 'examples' / 'evening.json'
        evening = json.loads(sample_path.read_text(encoding='utf-8'))
        show = evening['show']['show_id']
        self.assertEqual(self.library('/open', evening['show']), evening['show'])
        for recording in evening['recordings']:
            self.assertEqual(self.library('/record', recording)['samples'], recording['samples'])

        previews = []
        tickets = []
        for segment in evening['segments']:
            selection = {key: segment[key] for key in ('recording_id', 'window')}
            previews.append(self.library('/preview', selection))
            tickets.append(self.library('/issue', {
                **segment, 'show_id': show, 'request_id': 'issue-' + segment['position'],
            }))
        expected = [
            {'recording_id': 'A', 'window': [1, 4], 'samples': [4, 0, 4],
             'permission_ids': ['speech', 'wide']},
            {'recording_id': 'B', 'window': [0, 2], 'samples': [-2, 5], 'permission_ids': ['b']},
        ]
        self.assertEqual(previews, expected)
        self.assertEqual([ticket['samples'] for ticket in tickets], [[4, 0, 4], [-2, 5]])
        for ticket in tickets:
            self.assertEqual(self.install(ticket)['ticket_id'], ticket['ticket_id'])

        self.desks.stop('library')
        first_args = self.play_args(tickets[0])
        status, first = self.desks.discard_reply('tour', '/play', first_args)
        self.assertEqual(status, 200, first)
        self.desks.restart('tour')
        self.assertEqual(self.tour('/play', show_id=show, request_id=first_args['request_id']), first)
        self.assertEqual(self.tour('/play', first_args), first)
        second = self.play(tickets[1])
        self.assertEqual([first['samples'], second['samples']], [[4, 0, 4], [-2, 5]])
        self.assertEqual(counts(self.desks.tour_path, 'play_log', 'local_receipts'),
                         {'play_log': 2, 'local_receipts': 2})

        self.desks.start('library')
        self.assertEqual(self.receive(second, show=show)['missing_positions'], ['P3'])
        self.assertEqual(self.receive(first, show=show)['missing_positions'], [])
        close_request = {'show_id': show, 'close_id': 'evening-close'}
        archive = self.library('/close', close_request)
        self.assertEqual([entry['receipt'] for entry in archive['entries']], [first, second])
        self.assertEqual([entry['ticket_id'] for entry in archive['entries']],
                         [ticket['ticket_id'] for ticket in tickets])
        self.desks.restart('library')
        self.assertEqual(self.library('/archive', close_id='evening-close'), archive)
        self.assertEqual(self.library('/archive', show_id=show), archive)

        downstream_expected = [
            {'position': 'P3', 'recording_id': 'A', 'window': [1, 4],
             'permission_id': 'speech', 'samples': [4, 0, 4]},
            {'position': 'P1', 'recording_id': 'B', 'window': [0, 2],
             'permission_id': 'b', 'samples': [-2, 5]},
        ]
        source_fields = ('position', 'recording_id', 'window', 'permission_id')
        downstream_actual = [
            {**{key: entry[key] for key in source_fields}, 'samples': entry['receipt']['samples']}
            for entry in archive['entries']
        ]
        self.assertEqual(downstream_actual, downstream_expected)
        print('POINTWISE_SCENARIO ' + json.dumps({
            'case_id': 'v1',
            'input': evening,
            'expected': expected,
            'actual': previews,
            'downstream_expected': downstream_expected,
            'downstream_actual': downstream_actual,
            'code_paths': ['recordings/samples.py', 'recordings/permissions.py', 'excerpts/preview.py',
                           'excerpts/issue.py', 'tour/play.py', 'reconcile/validate.py',
                           'programme/closing.py'],
            'oracle': '手算零起下标 1、2、3 及 0、1 的样本，逐份比较授权端点。核回顺序 P1、P3，场册仍逐项核对 P3、P1 的实际样本、来源及原首执。',
        }, ensure_ascii=True, sort_keys=True), flush=True)


if __name__ == '__main__':
    unittest.main()
