"""Exercise the source-change HTTP workflow once V2 is implemented."""
import json
import unittest

from excerpts.ticket import decode_ticket
from tests.loopback import HTTPCase, permission
from tour.receipt_payload import build_local_receipt


class SourceChangeScenario(HTTPCase):
    def record_pair(self, replacement_grants=None):
        self.register("A", [4, 0, 4, 7, 8], [permission("a", 0, 5)])
        self.register("B", [9, 9, 9, 9, 9, 4, 0, 4],
                      replacement_grants or [permission("b", 5, 8)])

    def withdrawal(self, replacement):
        return {"request_id": "W", "show_id": "S", "recording_id": "A", "window": [0, 3],
                "replacement": replacement}

    def replacement(self, grant="b"):
        return {"recording_id": "B", "window": [5, 8], "permission_id": grant}

    def source(self, record):
        return [record["recording_id"], record["window"], record["permission_id"]]

    def test_late_install_and_archived_sources(self):
        self.open_show("E", "L", "J", "M")
        self.record_pair()
        early = self.issue("E", window=(0, 3))
        late = self.issue("L", window=(1, 3))
        installed = self.issue("J", window=(0, 3))
        self.install(early)
        self.install(installed)
        play_early = self.play_args(early)
        status, first = self.desks.discard_reply("tour", "/play", play_early)
        self.assertEqual(status, 200, first)
        self.assertEqual(self.source(first), ["A", [0, 3], "a"])

        args = self.withdrawal(self.replacement())
        pending = self.library("/withdraw", args)
        self.assertEqual(pending["status"], "pending")
        self.library("/withdraw", {**args, "replacement": None}, status=409)
        self.library("/issue", self.issue_args("M", window=(2, 4)), status=409)
        adjacent = self.issue("M", window=(3, 5))
        apply = {"dispatch": pending["dispatch"]}
        status, applied = self.desks.discard_reply("tour", "/apply-withdrawal", apply)
        self.assertEqual(status, 200, applied)
        self.desks.restart("library")
        self.assertEqual(self.library("/withdraw", args), pending)
        self.desks.stop("library")
        self.desks.restart("tour")

        self.assertEqual(self.tour("/play", play_early), first)
        self.assertEqual(self.tour("/play", show_id="S", request_id=play_early["request_id"]), first)
        self.install(late)
        self.install(adjacent)
        observed = [first, self.play(late), self.play(installed), self.play(adjacent)]
        self.assertEqual([self.source(item) for item in observed],
                         [["A", [0, 3], "a"], ["B", [6, 8], "b"],
                          ["B", [5, 8], "b"], ["A", [3, 5], "a"]])
        self.assertEqual([item["samples"] for item in observed],
                         [[4, 0, 4], [0, 4], [4, 0, 4], [7, 8]])
        self.assertEqual(self.play(late), observed[1])
        self.tour("/play", self.play_args(late, "again"), status=409)
        self.assertEqual(self.tour("/apply-withdrawal", apply), applied)

        self.desks.start("library")
        confirm = {"show_id": "S", "withdrawal_id": pending["withdrawal_id"], "ack": applied["ack"]}
        status, result = self.desks.discard_reply("library", "/confirm-withdrawal", confirm)
        self.assertEqual(status, 200, result)
        self.desks.restart("library")
        self.assertEqual(self.library("/confirm-withdrawal", confirm), result)
        done = self.library("/withdraw", args)
        self.assertEqual(done["status"], "confirmed")
        self.assertEqual(done["withdrawal_id"], pending["withdrawal_id"])
        self.assertEqual(done["dispatch"], pending["dispatch"])
        self.assertEqual(self.library("/issue", request_id="issue-S-L"), late)
        self.assertEqual(self.library("/issue", self.issue_args("L", window=(1, 3))), late)

        old_shape = build_local_receipt(decode_ticket(late), "play-L").to_payload()
        self.receive(old_shape, status=409)
        for item in reversed(observed):
            self.assertEqual(self.receive(item)["receipt"], item)
        archive = self.library("/close", {"show_id": "S", "close_id": "close-S"})
        self.assertEqual([entry["receipt"] for entry in archive["entries"]], observed)
        self.assertEqual([self.source(entry) for entry in archive["entries"]],
                         [self.source(item) for item in observed])
        self.desks.restart("library")
        self.assertEqual(self.library("/archive", close_id="close-S"), archive)
        print(json.dumps({"withdrawal_status": done["status"], "archive": archive}, ensure_ascii=False))

    def test_partial_intersection_cannot_replace_whole_ticket(self):
        self.open_show("X")
        self.record_pair()
        ticket = self.issue("X", window=(2, 4))
        pending = self.library("/withdraw", self.withdrawal(self.replacement()))
        self.tour("/apply-withdrawal", {"dispatch": pending["dispatch"]})
        self.desks.stop("library")
        self.install(ticket)
        args = self.play_args(ticket)
        self.tour("/play", args, status=409)
        self.tour("/play", status=404, show_id="S", request_id=args["request_id"])

    def test_split_grants_are_not_a_replacement(self):
        self.open_show("L", "M")
        self.record_pair([permission("left", 5, 7), permission("right", 7, 8)])
        late = self.issue("L", window=(0, 3))
        adjacent = self.issue("M", window=(3, 5))
        self.library("/withdraw", self.withdrawal(self.replacement("left")), status=409)
        pending = self.library("/withdraw", self.withdrawal(None))
        self.tour("/apply-withdrawal", {"dispatch": pending["dispatch"]})
        self.desks.stop("library")
        self.install(late)
        self.install(adjacent)
        args = self.play_args(late)
        self.tour("/play", args, status=409)
        self.tour("/play", status=404, show_id="S", request_id=args["request_id"])
        self.assertEqual(self.source(self.play(adjacent)), ["A", [3, 5], "a"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
