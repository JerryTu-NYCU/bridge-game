"""Single-authority TCP server for the optional skill-enabled game."""

import argparse
import logging
import queue
import socket
import sys
import threading

from bridge_game.game.engine import GameEngine, GamePhase
from bridge_game.game.events import GameEvent
from bridge_game.game.serialization import final_result_to_dict, round_result_to_dict
from bridge_game.players.player import Player
from bridge_game.players.team import Team
from bridge_game.network.framing import (
    DEFAULT_MAX_MESSAGE_BYTES,
    FramingError,
    JsonLineFramer,
)
from bridge_game.network.protocol import (
    MessageType,
    ProtocolError,
    action_from_payload,
    make_message,
    parse_message,
)
from bridge_game.network.session import ClientSession


logger = logging.getLogger(__name__)


class GameServer:
    MAX_PLAYERS = 4
    # A remote lobby participant may identify itself only.  Practice/scenario
    # configuration belongs to the trusted process that constructs the
    # server; it is never a network option.
    JOIN_ALLOWED_FIELDS = frozenset({"name"})
    PLAYER_LAYOUT = (
        ("P1", "North", "T0"),
        ("P2", "East", "T1"),
        ("P3", "South", "T0"),
        ("P4", "West", "T1"),
    )

    def __init__(
        self,
        host="127.0.0.1",
        port=8765,
        random_source=None,
        max_message_bytes=DEFAULT_MAX_MESSAGE_BYTES,
        skills_enabled=False,
        debug=False,
        scenario_setup=None,
    ):
        self.host = host
        self.port = port
        self.random_source = random_source
        self.max_message_bytes = max_message_bytes
        self.skills_enabled = bool(skills_enabled)
        self.debug = bool(debug)
        if scenario_setup is not None and not callable(scenario_setup):
            raise TypeError("scenario_setup must be callable")
        self.scenario_setup = scenario_setup
        self.logger = logger
        self.engine = None
        self.game_aborted = False

        self._listener = None
        self._running = threading.Event()
        self._stop_event = threading.Event()
        self._messages = queue.Queue()
        self._sessions_lock = threading.Lock()
        self._sessions = []
        self._accept_thread = None
        self._control_thread = None

    @property
    def is_running(self):
        return self._running.is_set()

    @property
    def sessions(self):
        with self._sessions_lock:
            return tuple(self._sessions)

    @property
    def joined_sessions(self):
        return tuple(session for session in self.sessions if session.player_id is not None)

    @property
    def mode(self):
        if self.host == "127.0.0.1" or self.host == "localhost":
            return "localhost"
        if self.host == "0.0.0.0":
            return "LAN/all interfaces"
        return "custom bind address"

    def start(self):
        if self.is_running:
            return self
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            listener.bind((self.host, self.port))
            listener.listen(self.MAX_PLAYERS)
            listener.settimeout(0.5)
        except OSError:
            listener.close()
            raise
        self._listener = listener
        self.host, self.port = listener.getsockname()[:2]
        self.game_aborted = False
        self._stop_event.clear()
        self._running.set()
        self._accept_thread = threading.Thread(
            target=self._accept_loop,
            name="bridge-game-accept",
            daemon=True,
        )
        self._control_thread = threading.Thread(
            target=self._control_loop,
            name="bridge-game-control",
            daemon=True,
        )
        self._accept_thread.start()
        self._control_thread.start()
        return self

    def serve_forever(self, on_started=None):
        try:
            self.start()
            if on_started is not None:
                on_started(self)
            self._stop_event.wait()
        finally:
            self.stop()

    def wait_until_stopped(self):
        self._stop_event.wait()

    def startup_message(self):
        """Return operator-facing bind and connection information."""
        if not self.is_running:
            raise RuntimeError("Server must be started before displaying startup information")
        lines = [
            "Bridge Game Server started",
            f"Bind address: {self.host}",
            f"Port: {self.port}",
            f"Mode: {self.mode}",
            f"Skill framework: {'enabled' if self.skills_enabled else 'disabled'}",
            f"Players: {len(self.joined_sessions)}/{self.MAX_PLAYERS}",
            "Local client example:",
            f"  python3 -m bridge_game.network.client --host 127.0.0.1 --port {self.port} --name Alice",
        ]
        if self.host == "0.0.0.0":
            addresses = detect_lan_ipv4_addresses()
            if addresses:
                lines.append("Possible LAN addresses (verify with your network setup):")
                lines.extend(
                    f"  python3 -m bridge_game.network.client --host {address} --port {self.port} --name Alice"
                    for address in addresses
                )
            else:
                lines.append("LAN address could not be determined; inspect the host network configuration.")
        elif self.host not in {"127.0.0.1", "localhost"}:
            lines.append(
                f"Client example for this bind address: python3 -m bridge_game.network.client --host {self.host} --port {self.port} --name Alice"
            )
        lines.append("Press Ctrl+C to stop the server.")
        return "\n".join(lines)

    def stop(self):
        if not self.is_running and self._listener is None:
            return
        self._running.clear()
        self._stop_event.set()
        listener = self._listener
        self._listener = None
        if listener is not None:
            try:
                listener.close()
            except OSError:
                pass
        for session in self.sessions:
            session.close()
        self._messages.put(("stop", None, None))
        current = threading.current_thread()
        for thread in (self._accept_thread, self._control_thread):
            if thread is not None and thread is not current:
                thread.join(timeout=1)

    def _accept_loop(self):
        while self.is_running:
            try:
                connection, address = self._listener.accept()
            except socket.timeout:
                continue
            except OSError:
                break

            with self._sessions_lock:
                if len(self._sessions) >= self.MAX_PLAYERS:
                    try:
                        ClientSession(
                            connection,
                            address,
                            max_message_bytes=self.max_message_bytes,
                        ).send(
                            make_message(
                                MessageType.JOIN_REJECTED,
                                {"error_code": "ROOM_FULL", "message": "Room is full"},
                            )
                        )
                    finally:
                        try:
                            connection.close()
                        except OSError:
                            pass
                    continue
                session = ClientSession(
                    connection,
                    address,
                    max_message_bytes=self.max_message_bytes,
                )
                self._sessions.append(session)
            connection.settimeout(0.5)
            thread = threading.Thread(
                target=self._client_loop,
                args=(session,),
                name=f"bridge-game-client-{session.session_id[:8]}",
                daemon=True,
            )
            thread.start()

    def _client_loop(self, session):
        framer = JsonLineFramer(self.max_message_bytes)
        disconnect_detail = {"source": "server_receive", "reason": "peer_closed"}
        try:
            while self.is_running and session.connected:
                try:
                    data = session.connection.recv(4096)
                except socket.timeout:
                    continue
                if not data:
                    break
                try:
                    messages = framer.feed(data)
                except FramingError as error:
                    disconnect_detail = {
                        "source": "server_receive",
                        "reason": "invalid_frame",
                        "error": str(error),
                    }
                    self._safe_send(
                        session,
                        make_message(
                            MessageType.ERROR,
                            {"error_code": "INVALID_FRAME", "message": str(error)},
                        ),
                    )
                    break
                for message in messages:
                    self._messages.put(("message", session, message))
        except OSError as error:
            disconnect_detail = {
                "source": "server_receive",
                "reason": "socket_exception",
                "error": str(error),
            }
        except Exception as error:  # pragma: no cover - defensive thread boundary
            disconnect_detail = {
                "source": "server_receive",
                "reason": "program_exception",
                "error": f"{type(error).__name__}: {error}",
            }
            self.logger.exception("Unhandled client loop exception")
        finally:
            self._messages.put(("disconnect", session, disconnect_detail))

    def _control_loop(self):
        while self.is_running:
            try:
                kind, session, value = self._messages.get(timeout=0.2)
            except queue.Empty:
                continue
            if kind == "stop":
                return
            if kind == "disconnect":
                self._handle_disconnect(session, value)
            elif kind == "message":
                try:
                    self._handle_message(session, value)
                except Exception as error:  # pragma: no cover - defensive thread boundary
                    self.logger.exception(
                        "Unhandled server message exception player=%s session=%s context=%s",
                        session.player_id,
                        session.session_id[:8],
                        self._state_context(),
                    )
                    self._safe_send(
                        session,
                        make_message(
                            MessageType.ERROR,
                            {
                                "error_code": "SERVER_ERROR",
                                "message": "Server could not process the request",
                            },
                        ),
                    )

    def _handle_message(self, session, raw_message):
        try:
            message_type, payload = parse_message(raw_message)
        except ProtocolError as error:
            self._safe_send(
                session,
                make_message(
                    MessageType.ERROR,
                    {"error_code": "INVALID_MESSAGE", "message": str(error)},
                ),
            )
            return

        if message_type == MessageType.JOIN:
            self._handle_join(session, payload)
            return
        if session.player_id is None:
            self._safe_send(
                session,
                make_message(
                    MessageType.ERROR,
                    {"error_code": "JOIN_REQUIRED", "message": "Join first"},
                ),
            )
            return
        if message_type != MessageType.ACTION:
            self._safe_send(
                session,
                make_message(
                    MessageType.ERROR,
                    {"error_code": "UNEXPECTED_MESSAGE", "message": "Only ACTION is accepted"},
                ),
            )
            return
        self._handle_action(session, payload)

    def _handle_join(self, session, payload):
        if session.player_id is not None:
            self._safe_send(
                session,
                make_message(
                    MessageType.JOIN_REJECTED,
                    {"error_code": "ALREADY_JOINED", "message": "Session already joined"},
                ),
            )
            return
        if set(payload) - self.JOIN_ALLOWED_FIELDS:
            self._safe_send(
                session,
                make_message(
                    MessageType.JOIN_REJECTED,
                    {
                        "error_code": "UNSUPPORTED_JOIN_OPTIONS",
                        "message": "Only player name is accepted when joining a room",
                    },
                ),
            )
            return
        name = payload.get("name")
        if not isinstance(name, str) or not name.strip():
            self._safe_send(
                session,
                make_message(
                    MessageType.JOIN_REJECTED,
                    {"error_code": "INVALID_NAME", "message": "Player name is required"},
                ),
            )
            return
        if len(self.joined_sessions) >= self.MAX_PLAYERS or self.engine is not None:
            self._safe_send(
                session,
                make_message(
                    MessageType.JOIN_REJECTED,
                    {"error_code": "ROOM_FULL", "message": "Room is full"},
                ),
            )
            self._remove_session(session)
            session.close()
            return

        used_ids = {item.player_id for item in self.joined_sessions}
        slot = next(item for item in self.PLAYER_LAYOUT if item[0] not in used_ids)
        session.player_id = slot[0]
        session.player_name = name.strip()
        self._safe_send(
            session,
            make_message(
                MessageType.JOIN_ACCEPTED,
                {
                    "player_id": slot[0],
                    "player_name": session.player_name,
                    "seat_id": slot[1],
                    "team_id": slot[2],
                },
            ),
        )
        self._broadcast_lobby()
        if len(self.joined_sessions) == self.MAX_PLAYERS:
            self._start_game()

    def _start_game(self):
        if self.engine is not None or len(self.joined_sessions) != self.MAX_PLAYERS:
            return
        session_by_id = {session.player_id: session for session in self.joined_sessions}
        players = [
            Player(player_id, session_by_id[player_id].player_name, seat_id)
            for player_id, seat_id, _ in self.PLAYER_LAYOUT
        ]
        by_id = {player.player_id: player for player in players}
        teams = [
            Team("North / South", by_id["P1"], by_id["P3"], team_id="T0"),
            Team("East / West", by_id["P2"], by_id["P4"], team_id="T1"),
        ]
        self.engine = GameEngine(
            players,
            teams,
            random_source=self.random_source,
            skills_enabled=self.skills_enabled,
        )
        self.engine.begin_round()
        if self.scenario_setup is not None:
            # This is a trusted local test hook.  It is never reachable as a
            # client action and is intentionally applied before the first
            # PlayerView is sent.
            after_selection = self.scenario_setup(self.engine)
            if after_selection is not None:
                if not callable(after_selection):
                    raise TypeError("scenario_setup must return a callable or None")
                self.engine._trusted_after_skill_selection = after_selection
        self._broadcast(
            MessageType.GAME_STARTED,
            {
                "player_count": self.MAX_PLAYERS,
                "players": self._lobby_players(),
            },
        )
        self._broadcast_views()

    def _handle_action(self, session, payload):
        if self.engine is None:
            self._safe_send(
                session,
                make_message(
                    MessageType.ACTION_RESULT,
                    {
                        "request_id": None,
                        "accepted": False,
                        "error_code": "GAME_NOT_STARTED",
                        "error_message": "Waiting for four players",
                        "state_revision": 0,
                        "public_events": [],
                        "private_events": [],
                    },
                ),
            )
            return
        try:
            request = action_from_payload(payload)
        except ProtocolError as error:
            self._safe_send(
                session,
                make_message(
                    MessageType.ERROR,
                    {"error_code": "INVALID_ACTION", "message": str(error)},
                ),
            )
            return

        duplicate = request.request_id in session.processed_request_ids
        result = self.engine.handle_action(session.player_id, request)
        session.processed_request_ids.add(request.request_id)
        result_payload = result.to_dict()
        # Public/private events are sent through the event channel once.  The
        # ActionResult remains the acknowledgement for its submitting client.
        result_payload["public_events"] = []
        result_payload["private_events"] = []
        self._safe_send(session, make_message(MessageType.ACTION_RESULT, result_payload))
        if duplicate or not result.accepted:
            # A rejected request may have used an old revision/window.  Send
            # the current authorized view back to only this player so clients
            # can resynchronize without weakening action validation.
            self._send_view(session)
            return

        self._broadcast_events(result.public_events)
        self._send_private_events(result.private_events)
        self._broadcast_views()
        self._advance_game_flow()

    def _advance_game_flow(self):
        if self.engine is None or self.engine.phase != GamePhase.ROUND_SETTLEMENT:
            return
        # Private event history is intentionally a bounded ring.  Track
        # object identity instead of list indexes, because a new event may
        # evict an older entry and move back into an index below private_start.
        public_seen = {id(event) for event in self.engine._public_events}
        private_seen = {
            player_id: {id(event) for event in events}
            for player_id, events in self.engine._private_events.items()
        }
        result = self.engine.finish_round()
        self._broadcast_events(
            event for event in self.engine._public_events
            if id(event) not in public_seen
            if event.event_type != "ROUND_COMPLETED"
        )
        self._send_private_events(
            event
            for player_id, events in self.engine._private_events.items()
            for event in events
            if id(event) not in private_seen.get(player_id, set())
        )
        self._broadcast(
            MessageType.EVENT,
            GameEvent(
                "ROUND_COMPLETED",
                {"result": round_result_to_dict(result)},
            ).to_dict(),
        )
        self._broadcast_views()
        if self.engine.is_finished:
            public_seen = {id(event) for event in self.engine._public_events}
            private_seen = {
                player_id: {id(event) for event in events}
                for player_id, events in self.engine._private_events.items()
            }
            self.engine.complete_post_round()
            self._broadcast_events(
                event for event in self.engine._public_events
                if id(event) not in public_seen
                if event.event_type != "GAME_COMPLETED"
            )
            self._send_private_events(
                event
                for player_id, events in self.engine._private_events.items()
                for event in events
                if id(event) not in private_seen.get(player_id, set())
            )
            self._broadcast(
                MessageType.EVENT,
                GameEvent(
                    "GAME_COMPLETED",
                    {"final_result": final_result_to_dict(self.engine.game_state.final_result)},
                ).to_dict(),
            )
            self._broadcast_views()
            return

        self.engine.begin_round()
        self._broadcast(
            MessageType.EVENT,
            GameEvent(
                "ROUND_STARTED",
                {"round_number": self.engine.game_state.current_round_number},
            ).to_dict(),
        )
        self._broadcast_views()

    def _broadcast_lobby(self):
        self._broadcast(
            MessageType.LOBBY_UPDATE,
            {
                "joined_count": len(self.joined_sessions),
                "capacity": self.MAX_PLAYERS,
                "started": self.engine is not None,
                "players": self._lobby_players(),
            },
        )

    def _lobby_players(self):
        metadata = {item[0]: item for item in self.PLAYER_LAYOUT}
        return [
            {
                "player_id": session.player_id,
                "player_name": session.player_name,
                "seat_id": metadata[session.player_id][1],
                "team_id": metadata[session.player_id][2],
            }
            for session in self.joined_sessions
        ]

    def _broadcast_views(self):
        if self.engine is None:
            return
        for session in self.joined_sessions:
            try:
                view = self.engine.build_player_view(session.player_id)
                self._safe_send(
                    session,
                    make_message(MessageType.PLAYER_VIEW, view.to_dict()),
                )
            except (OSError, ValueError) as error:
                self._messages.put(
                    (
                        "disconnect",
                        session,
                        {
                            "source": "server_view_send",
                            "reason": "send_exception",
                            "error": str(error),
                        },
                    )
                )

    def _send_view(self, session):
        if self.engine is None or session.player_id is None:
            return
        try:
            view = self.engine.build_player_view(session.player_id)
            self._safe_send(session, make_message(MessageType.PLAYER_VIEW, view.to_dict()))
        except (OSError, ValueError) as error:
            self._messages.put(
                (
                    "disconnect",
                    session,
                    {
                        "source": "server_view_send",
                        "reason": "send_exception",
                        "error": str(error),
                    },
                )
            )

    def _broadcast_events(self, events):
        for event in events:
            self._broadcast(MessageType.EVENT, event.to_dict())

    def _send_private_events(self, events):
        sessions = {session.player_id: session for session in self.joined_sessions}
        for event in events:
            recipient = sessions.get(event.recipient_player_id)
            if recipient is not None:
                self._safe_send(recipient, make_message(MessageType.EVENT, event.to_dict()))

    def _broadcast(self, message_type, payload):
        message = make_message(message_type, payload)
        for session in self.joined_sessions:
            self._safe_send(session, message)

    def _safe_send(self, session, message):
        try:
            session.send(message)
        except (OSError, FramingError) as error:
            self.logger.warning(
                "Send failed player=%s session=%s reason=%s context=%s",
                session.player_id,
                session.session_id[:8],
                error,
                self._state_context(),
            )
            self._messages.put(
                (
                    "disconnect",
                    session,
                    {
                        "source": "server_send",
                        "reason": "socket_exception",
                        "error": str(error),
                    },
                )
            )

    def _handle_disconnect(self, session, detail=None):
        if session not in self.sessions:
            return
        if self.debug or self.engine is None or not self.engine.is_game_end:
            self.logger.warning(
                "Player disconnected player=%s session=%s detail=%s context=%s",
                session.player_id,
                session.session_id[:8],
                detail or {"source": "unknown", "reason": "unknown"},
                self._state_context(),
            )
        was_joined = session.player_id is not None
        self._remove_session(session)
        session.close()
        if not was_joined:
            return
        if self.engine is not None and not self.engine.is_game_end and not self.game_aborted:
            self.game_aborted = True
            self._broadcast(
                MessageType.GAME_ABORTED,
                {
                    "error_code": "PLAYER_DISCONNECTED",
                    "player_id": session.player_id,
                    "message": "A player disconnected; the game was aborted",
                },
            )
        elif self.engine is None:
            self._broadcast_lobby()

    def _remove_session(self, session):
        with self._sessions_lock:
            if session in self._sessions:
                self._sessions.remove(session)

    def _state_context(self):
        engine = self.engine
        if engine is None:
            return {
                "round": None,
                "trick": None,
                "phase": None,
                "action_window": None,
                "state_revision": None,
            }
        state = engine.game_state
        current_round = getattr(engine, "current_round", None)
        return {
            "round": state.current_round_number,
            "trick": (
                len(current_round.completed_tricks) + 1
                if current_round is not None
                else None
            ),
            "phase": engine.phase.value,
            "action_window": engine.action_window,
            "state_revision": engine.state_revision,
        }


def build_argument_parser():
    parser = argparse.ArgumentParser(description="Bridge Game localhost server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument(
        "--skills",
        action="store_true",
        help="Enable the Phase 6A/6B skill-card framework and secret selection",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Log connection and protocol diagnostics to stderr",
    )
    return parser


def detect_lan_ipv4_addresses():
    """Best-effort local IPv4 discovery for operator guidance only.

    The result is advisory.  It does not enable discovery, open a firewall,
    or guarantee that another computer can reach every returned address.
    """
    addresses = set()
    try:
        hostname = socket.gethostname()
        _, _, host_addresses = socket.gethostbyname_ex(hostname)
        addresses.update(host_addresses)
    except OSError:
        pass
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            probe.connect(("8.8.8.8", 80))
            addresses.add(probe.getsockname()[0])
        finally:
            probe.close()
    except OSError:
        pass
    return tuple(sorted(address for address in addresses if address and not address.startswith("127.")))


def main(argv=None):
    args = build_argument_parser().parse_args(argv)
    if args.debug:
        logging.basicConfig(level=logging.DEBUG)
    server = GameServer(
        host=args.host,
        port=args.port,
        skills_enabled=args.skills,
        debug=args.debug,
    )
    try:
        server.start()
        print(server.startup_message(), flush=True)
        server.wait_until_stopped()
    except OSError as error:
        print(
            f"Unable to bind Bridge Game server to {args.host}:{args.port}: {error}",
            file=sys.stderr,
        )
        return 1
    except KeyboardInterrupt:
        print("\nStopping Bridge Game server.", flush=True)
    finally:
        server.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
