"""Định tuyến Distance Vector cho bộ mô phỏng Harvard CS145."""

import json

from packet import Packet
from router import Router


class DVrouter(Router):
    # Theo quy ước của bài, chi phí từ 16 trở lên là không tới được.
    INFINITY = 16

    def __init__(self, addr, heartbeat_time):
        Router.__init__(self, addr)
        self.heartbeat_time = heartbeat_time
        self.last_time = 0
        self.neighbors = {}       # port -> (địa chỉ láng giềng, chi phí đi ra)
        self.received = {}        # port -> vector gần nhất nhận trên cổng đó
        self.routes = {}          # đích -> (tổng chi phí, cổng ra)

    def _rebuild_routes(self):
        """Tính lại từ các cổng còn hoạt động, kể cả khi chi phí tăng."""
        routes = {}
        for port, (neighbor, link_cost) in self.neighbors.items():
            # Láng giềng có khoảng cách 0 đến chính nó, kể cả khi là client.
            distances = self.received.get(port, {}).copy()
            distances[neighbor] = 0
            for dest, remaining_cost in distances.items():
                cost = link_cost + remaining_cost
                if dest == self.addr or cost >= self.INFINITY:
                    continue
                # Khi hai đường bằng giá, chọn cổng có số nhỏ hơn.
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
                # Poison reverse: không mời láng giềng quay lại qua chính cổng đó.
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
            # Thay cả vector để xóa những đích láng giềng không còn quảng bá.
            self.received[port] = vector
            if self._rebuild_routes():
                self._advertise()

    def handle_time(self, time_ms):
        if time_ms - self.last_time >= self.heartbeat_time:
            self.last_time = time_ms
            self._advertise()

    def __repr__(self):
        return f"DVrouter({self.addr}, routes={self.routes})"
