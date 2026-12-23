"""CARLA side of the car's own driving: lane geometry, right-lane check, steering and speed."""

from __future__ import annotations

import math
from dataclasses import dataclass

import carla

from .pullover import speed_command, stanley_steer


def same_direction_lanes(wp: carla.Waypoint) -> tuple[int, int]:
    """(driving lanes to the left, to the right) going the same way as wp."""
    counts = []
    for step in ("get_left_lane", "get_right_lane"):
        n, cur = 0, wp
        while (
            (nxt := getattr(cur, step)()) is not None
            and nxt.lane_type == carla.LaneType.Driving
            and (nxt.lane_id > 0) == (wp.lane_id > 0)
        ):
            n, cur = n + 1, nxt
        counts.append(n)
    return counts[0], counts[1]


@dataclass(frozen=True, slots=True)
class LaneInfo:
    wp: carla.Waypoint
    lanes_to_right: int
    lanes_to_left: int
    offset_m: float  # car position from the lane centre, + = right
    heading_err_deg: float  # car yaw minus lane yaw, wrapped to ±180
    lane_width_m: float


def _wrap(deg: float) -> float:
    return (deg + 180.0) % 360.0 - 180.0


class AutoDriver:
    def __init__(self, world: carla.World, car: carla.Vehicle) -> None:
        self.world, self.car, self.map = world, car, world.get_map()
        phys = car.get_physics_control()
        w = phys.wheels
        front = (w[0].position + w[1].position) / 2
        rear = (w[2].position + w[3].position) / 2
        self.wheelbase_m = max(2.0, front.distance(rear) / 100.0)  # wheel positions are in cm
        self.max_steer_rad = math.radians(w[0].max_steer_angle or 70.0)
        # CARLA scales steering down with speed; commands are divided by it to get the intended
        # wheel angle. Points are (km/h, multiplier).
        self.steer_curve = sorted((p.x, p.y) for p in phys.steering_curve) or [(0.0, 1.0)]
        self._last: carla.Waypoint | None = None

    def steer_multiplier(self, speed_mps: float) -> float:
        kmh, pts = speed_mps * 3.6, self.steer_curve
        if kmh <= pts[0][0]:
            return pts[0][1]
        for (x0, y0), (x1, y1) in zip(pts, pts[1:], strict=False):
            if kmh <= x1:
                return y0 + (y1 - y0) * (kmh - x0) / (x1 - x0)
        return pts[-1][1]

    def curve_speed(self, preview_m: float = 120.0, lat_accel: float = 3.0) -> float:
        """Highest speed that keeps sideways acceleration under `lat_accel` on the tightest bend
        in the next `preview_m` of this lane (what a driver slows down for)."""
        wp = self.waypoint()
        best, step = math.inf, 10.0
        for _ in range(int(preview_m / step)):
            nxt = wp.next(step)
            if not nxt:
                break
            kappa = (
                abs(math.radians(_wrap(nxt[0].transform.rotation.yaw - wp.transform.rotation.yaw)))
                / step
            )
            if kappa > 1e-4:
                best = min(best, math.sqrt(lat_accel / kappa))
            wp = nxt[0]
        return best

    def waypoint(self) -> carla.Waypoint:
        """The car's lane, robust to junctions: inside a junction CARLA may snap to an overlapping
        ramp connector, so there we keep following the lane we were already in."""
        loc = self.car.get_location()
        cand = self.map.get_waypoint(loc)
        last = self._last
        if (
            last is not None
            and cand.is_junction
            and (cand.road_id, cand.lane_id) != (last.road_id, last.lane_id)
        ):
            f = last.transform.get_forward_vector()
            d = loc - last.transform.location
            along = d.x * f.x + d.y * f.y
            follow = last
            if along > 0.05:
                options = last.next(along) or [last]
                follow = min(options, key=lambda w: w.transform.location.distance(loc))
            if follow.transform.location.distance(loc) < follow.lane_width:
                cand = follow
        self._last = cand
        return cand

    def lane(self) -> LaneInfo:
        tf = self.car.get_transform()
        wp = self.waypoint()
        left, right = same_direction_lanes(wp)
        d = tf.location - wp.transform.location
        rv = wp.transform.get_right_vector()
        return LaneInfo(
            wp=wp,
            lanes_to_right=right,
            lanes_to_left=left,
            offset_m=d.x * rv.x + d.y * rv.y,
            heading_err_deg=_wrap(tf.rotation.yaw - wp.transform.rotation.yaw),
            lane_width_m=wp.lane_width,
        )

    @staticmethod
    def _in_lane(
        lane_wp: carla.Waypoint, other: carla.Location, along_m: float, half_lane_m: float
    ) -> bool:
        """Is `other` in this lane, `along_m` ahead of (or, negative, behind) lane_wp? Measured
        against the lane itself at that point, so bends do not fool it."""
        refs = (
            lane_wp.next(along_m)
            if along_m > 0.1
            else (lane_wp.previous(-along_m) if along_m < -0.1 else [lane_wp])
        )
        if not refs:
            return False
        ref = min(refs, key=lambda w: w.transform.location.distance(other)).transform
        rv = ref.get_right_vector()
        d = other - ref.location
        return abs(d.x * rv.x + d.y * rv.y) < half_lane_m and abs(d.z) < 3.0

    def lead_vehicle(
        self, ahead_m: float = 70.0, half_lane_m: float = 1.6
    ) -> tuple[float, float] | None:
        """(gap m, speed m/s) of the nearest vehicle ahead in this lane, or None."""
        tf = self.car.get_transform()
        fwd = tf.get_forward_vector()
        wp = self.waypoint()
        best: tuple[float, float] | None = None
        for other in self.world.get_actors().filter("vehicle.*"):
            if other.id == self.car.id:
                continue
            loc = other.get_location()
            d = loc - tf.location
            ahead = d.x * fwd.x + d.y * fwd.y
            if not 0.0 < ahead < ahead_m or (best is not None and ahead >= best[0] + 4.5):
                continue
            if self._in_lane(wp, loc, ahead, half_lane_m):
                v = other.get_velocity()
                best = (ahead - 4.5, math.sqrt(v.x * v.x + v.y * v.y))  # bumper to bumper, roughly
        return best

    def follow_speed(self, target_mps: float, speed_mps: float) -> float:
        """Target speed limited by the car ahead: keep a 2 s gap (+5 m standstill)."""
        lead = self.lead_vehicle()
        if lead is None:
            return target_mps
        gap, lead_v = lead
        wanted = 5.0 + 2.0 * speed_mps
        return max(0.0, min(target_mps, lead_v + 0.5 * (gap - wanted)))

    def right_lane_clear(
        self, lane: LaneInfo, behind_m: float = 20.0, ahead_m: float = 25.0
    ) -> bool:
        right = lane.wp.get_right_lane()
        if right is None or lane.wp.is_junction:  # no lane changes inside a junction
            return False
        tf = self.car.get_transform()
        fwd = tf.get_forward_vector()
        for other in self.world.get_actors().filter("vehicle.*"):
            if other.id == self.car.id:
                continue
            loc = other.get_location()
            if loc.distance(tf.location) > max(behind_m, ahead_m) + 10:
                continue
            d = loc - tf.location
            s = d.x * fwd.x + d.y * fwd.y
            if -behind_m < s < ahead_m and self._in_lane(right, loc, s, 1.9):
                return False
        return True

    def lane_steer(
        self, lane_shift: int = 0, edge_offset_m: float = 0.0, speed_mps: float | None = None
    ) -> float:
        """Steer (-1..1) that tracks this lane (or the right one) at `edge_offset_m` right of
        its centre: Stanley at the car's own position plus a curvature feed-forward."""
        tf = self.car.get_transform()
        v = self.speed() if speed_mps is None else speed_mps
        wp = self.waypoint()
        if lane_shift:
            right = wp.get_right_lane()
            if right is not None and right.lane_type == carla.LaneType.Driving:
                wp = right
        half = self.wheelbase_m / 2  # Stanley measures at the front axle (damping)
        fwd = tf.get_forward_vector()
        front = tf.location + carla.Location(fwd.x * half, fwd.y * half)
        nxt = wp.next(half)
        ref = (nxt[0] if nxt else wp).transform
        rv = ref.get_right_vector()
        d = front - ref.location
        cross = d.x * rv.x + d.y * rv.y - edge_offset_m
        heading = math.radians(_wrap(tf.rotation.yaw - ref.rotation.yaw))
        span = max(4.0, 0.3 * v)  # curvature measured over the next ~0.3 s of road
        ahead = (nxt[0] if nxt else wp).next(span)
        kappa = (
            math.radians(_wrap(ahead[0].transform.rotation.yaw - ref.rotation.yaw)) / span
            if ahead
            else 0.0
        )
        # In a fast bend the nose points into it, which Stanley takes for "turning enough", and the
        # car runs wide. Measured on Town04 with the Model 3; nothing below about 78 km/h.
        slip = kappa * max(0.0, 0.0073 * v * v - 3.45)
        steer = stanley_steer(
            heading,
            cross,
            v,
            self.max_steer_rad,
            feedforward_rad=math.atan(self.wheelbase_m * kappa) + slip,
        )
        return max(-1.0, min(1.0, steer / self.steer_multiplier(v)))

    def speed(self) -> float:
        vel = self.car.get_velocity()
        return math.sqrt(vel.x * vel.x + vel.y * vel.y + vel.z * vel.z)

    def drive(
        self, lane_shift: int, edge_offset_m: float, target_speed_mps: float, speed_mps: float
    ) -> carla.VehicleControl:
        steer = self.lane_steer(lane_shift, edge_offset_m, speed_mps)
        target = self.follow_speed(min(target_speed_mps, self.curve_speed()), speed_mps)
        throttle, brake = speed_command(speed_mps, target)
        return carla.VehicleControl(
            throttle=throttle,
            steer=steer,
            brake=brake,
            hand_brake=target_speed_mps <= 0.05 and speed_mps < 0.3,
        )


class Lights:
    """Sets the car's lamps only when they change."""

    def __init__(self, car: carla.Vehicle) -> None:
        self.car = car
        self._last: int | None = None

    def set(self, hazards: bool, right_blinker: bool, headlights: bool) -> None:
        s = carla.VehicleLightState.NONE
        if hazards:
            s |= carla.VehicleLightState.LeftBlinker | carla.VehicleLightState.RightBlinker
        elif right_blinker:
            s |= carla.VehicleLightState.RightBlinker
        if headlights:
            s |= carla.VehicleLightState.Position | carla.VehicleLightState.LowBeam
        if int(s) != self._last:
            self.car.set_light_state(carla.VehicleLightState(int(s)))
            self._last = int(s)
