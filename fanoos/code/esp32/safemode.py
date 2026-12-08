# If the board drops into safe mode because the power dipped, this restarts it
# automatically instead of leaving it stopped until someone presses reset.

import microcontroller
import supervisor

if supervisor.runtime.safe_mode_reason == supervisor.SafeModeReason.BROWNOUT:
    microcontroller.reset()