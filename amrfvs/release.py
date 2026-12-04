"""Default validated release selection for new registrations.
Update only after the release passes its software and mathematical acceptance gates.
Registration pins a revision, rather than tracking an untested branch head.
"""
from copy import deepcopy

_VALIDATED_RELEASE = {
    "schema": 1,
    "version": "0.6.0",
    "status": "validated",
    "repository": "MT200024/AMRFVS",
    "source_revision": "f6024c5385657cd8e59864455d5e4449bf59a0f3",
    "acceptance_run": 47237871210,
    "software_tests_run": 47237871078,
    "selection": "latest_validated_at_registration",
    "upgrade_policy": "pin_for_reproducibility; validate_and_upgrade_at_checkpoint",
    "additional_spend_usd": 0,
    "external_providers": "fail_closed",
    "allowed_axioms": [
        "propext",
        "Classical.choice",
        "Quot.sound"
    ]
}
def default_release():
    return deepcopy(_VALIDATED_RELEASE)
