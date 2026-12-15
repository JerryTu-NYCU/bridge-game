"""Ownership and lifecycle boundary for GUI-launched network games."""

from dataclasses import dataclass
import queue
import random
import threading

from bridge_game.gui.network import GuiNetworkSession
from bridge_game.network.diagnostics import detect_network_endpoints, validate_host_port
from bridge_game.network.server import GameServer
from bridge_game.testing.scenarios import (
    configure_custom_scenario,
    configure_scenario,
    run_external_assigned_bots,
    run_external_scenario_bots,
)
from bridge_game.testing.simulation import run_external_bots


@dataclass(frozen=True)
class SessionInfo:
    mode: str
    host: str
    port: int
    skills_enabled: bool
    owns_server: bool
    owns_bots: bool
    practice_mode: str = ""
    scenario_id: str | None = None


class GuiGameSession:
    """Own exactly the resources started by this GUI instance.

    The authoritative engine remains inside :class:`GameServer`; this object
    only groups the existing server, NetworkClient adapter and optional bots so
    a scene transition can clean them up without affecting an external room.
    """

    def __init__(self):
        self.server = None
        self.client = None
        self.bot_thread = None
        self.info = None
        self._closed = False
        self._join_thread = None
        self._join_results = queue.Queue()
        self._join_cancel = threading.Event()
        self.connecting = False
        self._practice_config = None
        self._network_endpoints = ()

    @property
    def network(self):
        return self.client

    @property
    def lobby(self):
        return self.client.lobby_state if self.client else {}

    @property
    def lan_addresses(self):
        return tuple(endpoint.address for endpoint in self.network_endpoints)

    @property
    def network_endpoints(self):
        """Advisory host addresses captured when the room is created."""
        return self._network_endpoints if self.server is not None else ()

    def host_room(self, name, port=8765, skills_enabled=False):
        _host, port = validate_host_port("127.0.0.1", port, allow_ephemeral=True)
        self.close()
        server = GameServer(host="0.0.0.0", port=port, skills_enabled=skills_enabled).start()
        self.server = server
        self._network_endpoints = detect_network_endpoints()
        # A local host client uses loopback; the listener remains LAN-capable.
        self.client = GuiNetworkSession(host="127.0.0.1", port=server.port, name=name).connect()
        self.info = SessionInfo("host", "0.0.0.0", server.port, bool(skills_enabled), True, False)
        self._closed = False
        return self

    def join_room(self, host, port, name):
        host, port = validate_host_port(host, port)
        self.close()
        self.client = GuiNetworkSession(host=host, port=port, name=name).connect(timeout=5)
        self.info = SessionInfo("join", host, port, False, False, False)
        self._closed = False
        return self

    def begin_join(self, host, port, name):
        """Start a bounded connection attempt away from the Pygame thread."""
        host, port = validate_host_port(host, port)
        self.close()
        self.connecting = True
        self._join_cancel = threading.Event()
        self._join_results = queue.Queue()

        def worker():
            try:
                client = GuiNetworkSession(host=host, port=port, name=name).connect(timeout=5)
                if self._join_cancel.is_set():
                    client.close()
                else:
                    self._join_results.put((client, None, host, port, name))
            except (ConnectionError, OSError, ValueError) as error:
                if not self._join_cancel.is_set():
                    self._join_results.put((None, error, host, port, name))

        self._join_thread = threading.Thread(target=worker, name="bridge-game-gui-join", daemon=True)
        self._join_thread.start()

    def poll_join(self):
        if not self.connecting:
            return None
        try:
            client, error, host, port, _name = self._join_results.get_nowait()
        except queue.Empty:
            return None
        self.connecting = False
        self._join_thread = None
        if error is not None:
            return error
        self.client = client
        self.info = SessionInfo("join", host, port, False, False, False)
        self._closed = False
        return True

    def cancel_join(self):
        self.connecting = False
        self.close()

    def start_practice(
        self,
        name,
        skills_enabled=False,
        seed=None,
        bot_delay=0.15,
        scenario=None,
        custom_assignments=None,
        practice_mode=None,
    ):
        self.close()
        setup = None
        if scenario:
            setup = lambda engine: configure_scenario(engine, scenario)
        elif custom_assignments is not None:
            setup = lambda engine: configure_custom_scenario(engine, custom_assignments)
        # A normal GUI practice session is not a test scenario, so an omitted
        # seed receives one random game seed.  When a caller supplies a seed,
        # the same value still makes the complete game reproducible.  Both the
        # authoritative Server and its Bot clients use that one resolved seed;
        # rounds never re-initialize it.
        resolved_seed = (
            int(seed)
            if seed is not None
            else random.SystemRandom().randrange(0, 2**63)
        )
        server = GameServer(
            host="127.0.0.1", port=0, random_source=random.Random(resolved_seed),
            skills_enabled=skills_enabled, scenario_setup=setup,
        ).start()
        self.server = server
        self.client = GuiNetworkSession(host="127.0.0.1", port=server.port, name=name).connect()
        speed_delay = max(0.0, float(bot_delay))
        if scenario:
            bot_target = run_external_scenario_bots
            bot_kwargs = {
                "scenario_name": scenario,
                "host": "127.0.0.1",
                "port": server.port,
                "seed": resolved_seed,
                "timeout": None,
                "action_delay": speed_delay,
            }
        elif custom_assignments is not None:
            bot_target = run_external_assigned_bots
            bot_kwargs = {
                "assignments": custom_assignments,
                "host": "127.0.0.1",
                "port": server.port,
                "seed": resolved_seed,
                "timeout": None,
                "action_delay": speed_delay,
            }
        else:
            bot_target = run_external_bots
            bot_kwargs = {
                "host": "127.0.0.1", "port": server.port, "bot_count": 3,
                "seed": resolved_seed, "action_delay": speed_delay, "timeout": None,
            }
        self.bot_thread = threading.Thread(
            target=bot_target,
            kwargs=bot_kwargs,
            name="bridge-game-practice-bots", daemon=True,
        )
        self.bot_thread.start()
        self._practice_config = {
            "name": name,
            "skills_enabled": bool(skills_enabled),
            "seed": seed,
            "bot_delay": speed_delay,
            "scenario": scenario,
            "custom_assignments": custom_assignments,
            "practice_mode": practice_mode or ("scenario" if scenario else "custom" if custom_assignments is not None else "skills" if skills_enabled else "normal"),
        }
        self.info = SessionInfo(
            "practice", "127.0.0.1", server.port, bool(skills_enabled), True, True,
            self._practice_config["practice_mode"], scenario,
        )
        self._closed = False
        return self

    def restart_practice(self):
        """Restart the last trusted practice configuration with fresh resources."""
        if not self._practice_config:
            raise RuntimeError("No practice configuration is available")
        return self.start_practice(**self._practice_config)

    def close(self):
        if self._closed and self.server is None and self.client is None and self._join_thread is None:
            return
        client, server, bots, join_thread = (
            self.client, self.server, self.bot_thread, self._join_thread
        )
        self._join_cancel.set()
        self.client = None
        self.server = None
        self.bot_thread = None
        self._join_thread = None
        self.info = None
        self._network_endpoints = ()
        self._closed = True
        self.connecting = False
        if client is not None:
            client.close()
        if server is not None:
            server.stop()
        if bots is not None and bots is not threading.current_thread():
            bots.join(timeout=2)
        if join_thread is not None and join_thread is not threading.current_thread():
            join_thread.join(timeout=1)
