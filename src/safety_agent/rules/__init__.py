"""规则引擎：SOP 版本选择、通道时长门槛、作业许可。"""

from .sop import (  # noqa: F401
    CROSSING_THRESHOLD_SECONDS,
    NO_RULE_MESSAGE,
    PERMIT_MISSING,
    SOP_VERSIONS,
    assess_channel,
    channel_rule,
    permit_valid,
    require_permit,
    required_evidence,
    rule_summary,
    select_version,
)
