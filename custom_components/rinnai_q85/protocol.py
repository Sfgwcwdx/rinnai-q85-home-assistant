"""Q85 protocol decoding based on one observed device, not a vendor specification."""

def cycle_state(state):
    value = state.get('operationMode')
    if not isinstance(value, str) or len(value) != 6:
        return None
    try:
        int(value, 16)
        return bool(int(value[:2], 16) & 0x10)
    except ValueError:
        return None
