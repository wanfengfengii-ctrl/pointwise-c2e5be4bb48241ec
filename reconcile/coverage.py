from dataclasses import dataclass

from programme.order import Show
from reconcile.retrieve import CheckedReceipt, get_checked_by_show


@dataclass(frozen=True, slots=True)
class ShowCoverage:
    missing_positions: tuple[str, ...]
    checked_in_order: tuple[CheckedReceipt, ...]


def calculate_coverage(db, show: Show):
    checked = get_checked_by_show(db, show.show_id)
    missing_positions = []
    checked_in_order = []
    for position in show.positions:
        receipt = checked.get(position)
        if receipt is None:
            missing_positions.append(position)
        else:
            checked_in_order.append(receipt)
    return ShowCoverage(tuple(missing_positions), tuple(checked_in_order))
