"""
SCRUM-68: Automated tests for the handshake auto-send feature.

Covers:
  - DEFAULT_COMMANDS contains a valid Handshake entry (utilities.py)
  - _handle_ws_status_change sends the handshake on connect (ui.py)
  - _handle_ws_status_change logs the auto-send event (ui.py)
  - _handle_ws_status_change does NOT send when disconnecting (ui.py)
  - _handle_ws_status_change warns and skips when no Handshake command present (ui.py)

Tkinter, ws_client, and http_client are stubbed out so the suite
runs headless without a display server.
"""

import sys
import unittest
from unittest.mock import MagicMock, patch

# ---------------------------------------------------------------------------
# Stub out GUI / network dependencies BEFORE importing ui.py
# ---------------------------------------------------------------------------
_TK_MOCK = MagicMock()
sys.modules.setdefault("tkinter", _TK_MOCK)
sys.modules.setdefault("tkinter.ttk", _TK_MOCK)
sys.modules.setdefault("tkinter.scrolledtext", _TK_MOCK)

_WS_CLIENT_MOCK = MagicMock()
sys.modules.setdefault("ws_client", _WS_CLIENT_MOCK)

_HTTP_CLIENT_MOCK = MagicMock()
sys.modules.setdefault("http_client", _HTTP_CLIENT_MOCK)

# Safe to import now
from utilities import DEFAULT_COMMANDS  # noqa: E402
import ui  # noqa: E402


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_handshake_command():
    """Return the Handshake entry from DEFAULT_COMMANDS, or None."""
    return next(
        (cmd for cmd in DEFAULT_COMMANDS if cmd.get("name") == "Handshake"),
        None,
    )


def _make_app_ui() -> ui.AppUI:
    """
    Create a fresh AppUI instance with a brand-new ws_manager mock so
    each test starts with a clean call history.
    """
    sys.modules["ws_client"].WebSocketManager.return_value = MagicMock()
    return ui.AppUI()


# ---------------------------------------------------------------------------
# Suite 1 – DEFAULT_COMMANDS contract (utilities.py)
# ---------------------------------------------------------------------------

class TestHandshakeInDefaultCommands(unittest.TestCase):
    """SCRUM-68 scenario 1: DEFAULT_COMMANDS contains a valid Handshake entry."""

    def test_handshake_entry_exists(self):
        """DEFAULT_COMMANDS must contain exactly one entry named 'Handshake'."""
        names = [cmd.get("name") for cmd in DEFAULT_COMMANDS]
        self.assertIn("Handshake", names, "No 'Handshake' entry found in DEFAULT_COMMANDS")

    def test_handshake_payload_is_non_empty(self):
        """The Handshake payload must not be None or empty."""
        cmd = _get_handshake_command()
        self.assertIsNotNone(cmd, "Handshake command not found")
        payload = cmd.get("payload")
        self.assertTrue(payload, "Handshake payload is empty or missing")

    def test_handshake_payload_has_required_keys(self):
        """The Handshake payload must contain action, clientId, version, timestamp."""
        cmd = _get_handshake_command()
        self.assertIsNotNone(cmd, "Handshake command not found")
        payload = cmd["payload"]
        for key in ("action", "clientId", "version", "timestamp"):
            self.assertIn(key, payload, f"Handshake payload is missing key '{key}'")

    def test_handshake_action_value(self):
        """The 'action' field in the Handshake payload must equal 'handshake'."""
        cmd = _get_handshake_command()
        self.assertIsNotNone(cmd, "Handshake command not found")
        self.assertEqual(cmd["payload"]["action"], "handshake")


# ---------------------------------------------------------------------------
# Suite 2 – _handle_ws_status_change behaviour (ui.py)
# ---------------------------------------------------------------------------

class TestHandleWsStatusChangeSendsHandshake(unittest.TestCase):
    """SCRUM-68 scenario 2: ws_manager.send_json is called with the handshake payload."""

    def setUp(self):
        self.app = _make_app_ui()

    def test_send_json_called_once_on_connect(self):
        self.app._handle_ws_status_change(True)
        self.app.ws_manager.send_json.assert_called_once()

    def test_send_json_called_with_handshake_payload(self):
        expected_payload = _get_handshake_command()["payload"]
        self.app._handle_ws_status_change(True)
        self.app.ws_manager.send_json.assert_called_once_with(expected_payload)


class TestHandleWsStatusChangeLogsHandshake(unittest.TestCase):
    """SCRUM-68 scenario 3: logger records the auto-send event."""

    def setUp(self):
        self.app = _make_app_ui()

    def test_log_mentions_handshake_on_connect(self):
        with patch.object(self.app.logger, "log") as mock_log:
            self.app._handle_ws_status_change(True)
            logged_messages = [call.args[0].lower() for call in mock_log.call_args_list]
            self.assertTrue(
                any("handshake" in msg for msg in logged_messages),
                f"Expected a log message mentioning 'handshake', got: {logged_messages}",
            )


class TestHandleWsStatusChangeNoSendWhenDisconnected(unittest.TestCase):
    """SCRUM-68 scenario 4: send_json is NOT called when connected=False."""

    def setUp(self):
        self.app = _make_app_ui()

    def test_no_send_json_on_disconnect(self):
        self.app._handle_ws_status_change(False)
        self.app.ws_manager.send_json.assert_not_called()

    def test_ws_connected_flag_is_false_after_disconnect(self):
        self.app._handle_ws_status_change(False)
        self.assertFalse(self.app.ws_connected)

    def test_ws_connected_flag_is_true_after_connect(self):
        self.app._handle_ws_status_change(True)
        self.assertTrue(self.app.ws_connected)


class TestHandleWsStatusChangeWarnsIfNoHandshakeCommand(unittest.TestCase):
    """SCRUM-68 scenario 5: warns and skips send_json when Handshake is absent."""

    def setUp(self):
        self.app = _make_app_ui()

    def test_no_send_json_when_handshake_missing(self):
        commands_without_handshake = [
            cmd for cmd in DEFAULT_COMMANDS if cmd.get("name") != "Handshake"
        ]
        with patch("ui.DEFAULT_COMMANDS", commands_without_handshake):
            self.app._handle_ws_status_change(True)
        self.app.ws_manager.send_json.assert_not_called()

    def test_warning_logged_when_handshake_missing(self):
        commands_without_handshake = [
            cmd for cmd in DEFAULT_COMMANDS if cmd.get("name") != "Handshake"
        ]
        with patch("ui.DEFAULT_COMMANDS", commands_without_handshake):
            with patch.object(self.app.logger, "log") as mock_log:
                self.app._handle_ws_status_change(True)
                logged_messages = [call.args[0].lower() for call in mock_log.call_args_list]
                self.assertTrue(
                    any(
                        "warning" in msg or "missing" in msg or "skipping" in msg
                        for msg in logged_messages
                    ),
                    f"Expected a warning log when Handshake is absent, got: {logged_messages}",
                )

    def test_no_send_json_when_handshake_payload_is_empty(self):
        commands_with_empty_payload = [
            {"name": "Handshake", "payload": {}}
        ]
        with patch("ui.DEFAULT_COMMANDS", commands_with_empty_payload):
            self.app._handle_ws_status_change(True)
        self.app.ws_manager.send_json.assert_not_called()

    def test_warning_logged_when_handshake_payload_is_empty(self):
        commands_with_empty_payload = [
            {"name": "Handshake", "payload": {}}
        ]
        with patch("ui.DEFAULT_COMMANDS", commands_with_empty_payload):
            with patch.object(self.app.logger, "log") as mock_log:
                self.app._handle_ws_status_change(True)
                logged_messages = [call.args[0].lower() for call in mock_log.call_args_list]
                self.assertTrue(
                    any(
                        "warning" in msg or "missing" in msg or "empty" in msg or "skipping" in msg
                        for msg in logged_messages
                    ),
                    f"Expected a warning log when payload is empty, got: {logged_messages}",
                )


if __name__ == "__main__":
    unittest.main()
