import json

from packet import Packet
from router import Router


class DVrouter(Router):
    INFINITY = 16

    def __init__(self, addr, heartbeat_time):
        Router.__init__(self, addr)
        self.heartbeat_time = heartbeat_time
        self.last_time = 0
        self.neighbors = {}
        self.received = {}
        self.routes = {}

    def _rebuild_routes(self):
        routes = {}
        for port, (neighbor, link_cost) in self.neighbors.items():
            distances = self.received.get(port, {}).copy()
            distances[neighbor] = 0
            for dest, remaining_cost in distances.items():
                cost = link_cost + remaining_cost
                if dest == self.addr or cost >= self.INFINITY:
                    continue
                candidate = (cost, port)
                if dest not in routes or candidate < routes[dest]:
                    routes[dest] = candidate

        changed = routes != self.routes
        self.routes = routes
        return changed

    def _advertise(self):
        for port, (neighbor, _) in self.neighbors.items():
            vector = {self.addr: 0}
            for dest, (cost, outgoing_port) in self.routes.items():
                vector[dest] = self.INFINITY if outgoing_port == port else cost
            message = Packet(Packet.ROUTING, self.addr, neighbor, json.dumps(vector))
            self.send(port, message)

    def handle_new_link(self, port, endpoint, cost):
        self.neighbors[port] = (endpoint, cost)
        self.received.pop(port, None)
        self._rebuild_routes()
        self._advertise()

    def handle_remove_link(self, port):
        self.neighbors.pop(port, None)
        self.received.pop(port, None)
        if self._rebuild_routes():
            self._advertise()

    def handle_packet(self, port, packet):
        if packet.is_traceroute:
            route = self.routes.get(packet.dst_addr)
            if route is not None:
                _, outgoing_port = route
                self.send(outgoing_port, packet)
            return

        if port not in self.neighbors or packet.src_addr != self.neighbors[port][0]:
            return
        vector = json.loads(packet.content)
        if vector != self.received.get(port):
            self.received[port] = vector
            if self._rebuild_routes():
                self._advertise()

    def handle_time(self, time_ms):
        if time_ms - self.last_time >= self.heartbeat_time:
            self.last_time = time_ms
            self._advertise()

    def __repr__(self):
        return f"DVrouter({self.addr}, routes={self.routes})"
