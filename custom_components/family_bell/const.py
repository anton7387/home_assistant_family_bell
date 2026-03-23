"""Constants for Family Bell."""

from typing import Final

DOMAIN: Final = "family_bell"
STORAGE_KEY: Final = "family_bell"
STORAGE_VERSION: Final = 1

CONF_DEFAULT_MEDIA_PLAYER: Final = "default_media_player"
CONF_TTS_ENTITY: Final = "tts_entity"
CONF_TTS_SERVICE: Final = "tts_service"
CONF_CHIME_MEDIA: Final = "default_chime_media"
CONF_TIMEZONE: Final = "timezone"
CONF_QUIET_START: Final = "quiet_hours_start"
CONF_QUIET_END: Final = "quiet_hours_end"

ATTR_BELL_ID: Final = "bell_id"
ATTR_GROUP: Final = "group"
ATTR_MINUTES: Final = "minutes"
ATTR_UNTIL: Final = "until"
ATTR_MESSAGE: Final = "message"
ATTR_TARGET: Final = "target"
ATTR_VOLUME: Final = "volume"

SCHEDULE_ONCE: Final = "once"
SCHEDULE_RECURRING: Final = "recurring"
SCHEDULE_WEEKDAYS: Final = "weekdays"
SCHEDULE_WEEKENDS: Final = "weekends"
SCHEDULE_CUSTOM: Final = "custom"

QUIET_BEHAVIOR_SKIP: Final = "skip"
QUIET_BEHAVIOR_REDUCE: Final = "reduce_volume"
QUIET_BEHAVIOR_ALLOW_HIGH: Final = "allow_high_priority"

RULE_HOME_OCCUPIED: Final = "home_occupied"
RULE_WEEKDAYS: Final = "weekdays_only"
RULE_SCHOOL_DAY: Final = "school_day"
RULE_NOT_VACATION: Final = "not_vacation"
RULE_NOT_QUIET: Final = "not_quiet_hours"
RULE_NOT_MANUAL_SKIP: Final = "not_manual_skip"
RULE_NOT_AWAY: Final = "house_not_away"
RULE_MEDIA_IDLE_OR_PRIORITY: Final = "media_idle_or_high_priority"

MODE_NORMAL: Final = "normal"
MODE_VACATION: Final = "vacation"
MODE_SCHOOL_DAY: Final = "school_day"
MODE_QUIET_OVERRIDE: Final = "quiet_override"

ENTITY_MASTER: Final = "master"
ENTITY_PAUSE_ALL: Final = "pause_all"
ENTITY_VACATION: Final = "vacation_mode"
ENTITY_QUIET: Final = "quiet_hours"
ENTITY_SCHOOL_DAY: Final = "school_day_mode"
ENTITY_SKIP_NEXT: Final = "skip_next"
ENTITY_TEST: Final = "test_announcement"
ENTITY_NEXT_RING: Final = "next_ring"
ENTITY_LAST_EVENT: Final = "last_event"
ENTITY_PAUSED: Final = "bells_paused"
ENTITY_MODE: Final = "household_mode"

GROUP_SWITCH_PREFIX: Final = "group_"

DEFAULT_REPEAT_COUNT: Final = 1
DEFAULT_REPEAT_SPACING: Final = 60
