"""Derived lead progress labels (client feedback round 6, S10b).

Computed by ``services/lead_progress.py`` from facts the server already holds;
nothing here is stored. Values:

- ``new``: waiting for a Telecaller (new or released, no loan application).
- ``assigned``: with a Telecaller who has not logged a call yet.
- ``reassigned``: moved to a Telecaller after a hand-over, no call since.
- ``resubmitted``: the introducing Agent resubmitted it, no call since.
- ``open``: being worked, or its loan application is new, assigned or contacted.
- ``under_process``: its loan application is between documents collected and
  disbursed, or on hold.
- ``converted``: its loan application is closed (or, without an application,
  the lead is converted).
- ``not_converted``: its loan application was rejected, or its latest
  decisive call was Not interested, Wrong number or Number does not exist.
"""

from __future__ import annotations

from typing import Literal

LeadProgressLiteral = Literal[
    "new",
    "assigned",
    "reassigned",
    "resubmitted",
    "open",
    "under_process",
    "converted",
    "not_converted",
]
