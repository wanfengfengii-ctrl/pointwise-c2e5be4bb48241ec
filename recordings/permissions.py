from dataclasses import dataclass

from recordings.samples import SampleWindow, validate_sample_window
from service import identifier, invalid, require_fields


@dataclass(frozen=True, slots=True)
class Permission:
    permission_id: str
    window: SampleWindow

    def to_payload(self):
        return {'permission_id': self.permission_id, 'window': self.window.to_payload()}


def normalize_permissions(value, sample_count):
    if not isinstance(value, list) or not value:
        raise invalid('invalid_permissions')
    by_id = {}
    for item in value:
        require_fields(item, 'permission_id', 'window')
        permission_id = identifier(item['permission_id'], 'permission_id')
        if permission_id in by_id:
            raise invalid('duplicate_permission', permission_id=permission_id)
        window = validate_sample_window(item['window'], sample_count)
        by_id[permission_id] = Permission(permission_id, window)
    return tuple(by_id[key] for key in sorted(by_id))


def covers_window(permission, window):
    return permission.window.start <= window.start and window.end <= permission.window.end


def covering_permissions(permissions, window):
    return sorted(permission.permission_id for permission in permissions
                  if covers_window(permission, window))
