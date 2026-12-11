"""Định tuyến Link State cho bộ mô phỏng Harvard CS145."""

import heapq
import json

from packet import Packet
from router import Router


class LSrouter(Router):
    def __init__(self, addr, heartbeat_time):
        Router.__init__(self, addr)
        self.heartbeat_time = heartbeat_time
        self.last_time = 0
        self.neighbors = {}           # cổng -> (láng giềng, chi phí chiều đi)
        self.graph = {addr: {}}       # router -> các cạnh đi ra được quảng bá
        self.version = {addr: 0}      # số thứ tự mới nhất của từng router
        self.forwarding = {}          # đích -> cổng ra trên đường ngắn nhất

    def _rebuild_forwarding(self):
        # Dijkstra: mỗi trạng thái giữ cổng đầu tiên của toàn bộ đường đi.
        # Nếu có nhiều đường bằng giá, ưu tiên cổng đầu tiên có số nhỏ hơn.
        best = {}
        pending = []

        def relax(dest, cost, first_port):
            if dest == self.addr:
                return
            candidate = (cost, first_port)
            if dest not in best or candidate < best[dest]:
                best[dest] = candidate
                heapq.heappush(pending, (cost, first_port, dest))

        for port, (neighbor, cost) in self.neighbors.items():
            relax(neighbor, cost, port)
        while pending:
            cost, first_port, current = heapq.heappop(pending)
            if best[current] != (cost, first_port):
                continue
            for dest, edge_cost in self.graph.get(current, {}).items():
                relax(dest, cost + edge_cost, first_port)

        self.forwarding = {dest: entry[1] for dest, entry in best.items()}

    def _send_state(self, origin, port):
        # Origin là nơi tạo bản tin, có thể khác với router gửi chặng này.
        state = [origin, self.version[origin], self.graph[origin]]
        neighbor, _ = self.neighbors[port]
        self.send(port, Packet(Packet.ROUTING, self.addr, neighbor, json.dumps(state)))

    def _flood(self, origin, incoming_port=None):
        for port in self.neighbors:
            if port != incoming_port:
                self._send_state(origin, port)

    def _publish_links(self):
        edges = {}
        for neighbor, cost in self.neighbors.values():
            if neighbor not in edges or cost < edges[neighbor]:
                edges[neighbor] = cost
        self.graph[self.addr] = edges
        self.version[self.addr] += 1
        self._rebuild_forwarding()
        self._flood(self.addr)

    def handle_new_link(self, port, endpoint, cost):
        self.neighbors[port] = (endpoint, cost)
        self._publish_links()
        # Đồng bộ cả các bản tin đã biết khi hai phần mạng vừa nối lại.
        for origin in self.graph:
            if origin != self.addr:
                self._send_state(origin, port)

    def handle_remove_link(self, port):
        if port in self.neighbors:
            del self.neighbors[port]
            self._publish_links()

    def handle_packet(self, port, packet):
        if packet.is_traceroute:
            outgoing = self.forwarding.get(packet.dst_addr)
            if outgoing is not None:
                self.send(outgoing, packet)
            return

        if port not in self.neighbors or packet.src_addr != self.neighbors[port][0]:
            return
        origin, version, edges = json.loads(packet.content)
        if origin == self.addr or version <= self.version.get(origin, -1):
            return
        changed = self.graph.get(origin) != edges
        self.version[origin] = version
        self.graph[origin] = edges
        if changed:
            self._rebuild_forwarding()
        self._flood(origin, incoming_port=port)

    def handle_time(self, time_ms):
        if time_ms - self.last_time >= self.heartbeat_time:
            self.last_time = time_ms
            # Gửi lại phiên bản hiện tại; chỉ tăng số thứ tự khi công bố thay đổi.
            self._flood(self.addr)

    def __repr__(self):
        return f"LSrouter({self.addr}, forwarding={self.forwarding})"
