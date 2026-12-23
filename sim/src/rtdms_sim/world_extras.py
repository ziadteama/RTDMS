"""Optional world dressing: traffic, weather / night, GPS position, collisions, recorder."""

from __future__ import annotations

import random
from dataclasses import dataclass, field

import carla


def spawn_traffic(
    client: carla.Client,
    world: carla.World,
    near: carla.Location,
    count: int,
    seed: int = 7,
    radius_m: float = 600.0,
    tm_port: int = 8000,
) -> list[carla.Actor]:
    """`count` autopilot cars on spawn points within `radius_m` of `near` (the hero's start),
    driven by the Traffic Manager in synchronous mode (the sim ticks the world)."""
    tm = client.get_trafficmanager(tm_port)
    tm.set_synchronous_mode(True)
    tm.set_random_device_seed(seed)
    tm.set_global_distance_to_leading_vehicle(2.5)
    rng = random.Random(seed)
    points = [
        p for p in world.get_map().get_spawn_points() if 15.0 < p.location.distance(near) < radius_m
    ]
    rng.shuffle(points)
    bps = [
        b
        for b in world.get_blueprint_library().filter("vehicle.*")
        if b.has_attribute("number_of_wheels") and int(b.get_attribute("number_of_wheels")) == 4
    ]
    batch = []
    for p in points[:count]:
        bp = rng.choice(bps)
        if bp.has_attribute("color"):
            bp.set_attribute("color", rng.choice(bp.get_attribute("color").recommended_values))
        bp.set_attribute("role_name", "traffic")
        batch.append(
            carla.command.SpawnActor(bp, p).then(
                carla.command.SetAutopilot(carla.command.FutureActor, True, tm_port)
            )
        )
    # no tick inside the batch: the caller's loop ticks the (synchronous) world
    ids = [r.actor_id for r in client.apply_batch_sync(batch, False) if not r.error]
    return list(world.get_actors(ids))


def clear_leftovers(client: carla.Client, world: carla.World) -> int:
    """Destroy cars (and their sensors) left by an earlier session that crashed: role "hero"
    (the driven car) or "traffic". Returns how many actors were removed."""
    mine = {
        a.id
        for a in world.get_actors().filter("vehicle.*")
        if a.attributes.get("role_name") in ("hero", "traffic")
    }
    doomed = [
        a
        for a in world.get_actors()
        if a.id in mine or (a.parent is not None and a.parent.id in mine)
    ]
    for a in doomed:
        if isinstance(a, carla.Sensor) and a.is_listening():
            a.stop()
    if doomed:
        client.apply_batch_sync([carla.command.DestroyActor(a) for a in doomed])
    return len(doomed)


def spawn_alongside(
    client: carla.Client,
    world: carla.World,
    hero_wp: carla.Waypoint,
    offsets_m: tuple[float, ...] = (-28.0, 6.0, 40.0),
    speed_kmh: float = 50.0,
    seed: int = 11,
    tm_port: int = 8000,
) -> list[carla.Actor]:
    """Cars in every driving lane to the hero's right, behind / beside / ahead of it, holding
    their lane at about `speed_kmh`: the pull-over must find gaps (right-lane check)."""
    tm = client.get_trafficmanager(tm_port)
    tm.set_synchronous_mode(True)
    rng = random.Random(seed)
    bps = [
        b
        for b in world.get_blueprint_library().filter("vehicle.*")
        if b.has_attribute("number_of_wheels")
        and int(b.get_attribute("number_of_wheels")) == 4
        and b.has_attribute("base_type")
        and b.get_attribute("base_type") == "car"
    ]
    # One by one, not a batch: cars batch-spawned mid-session were not driven by the Traffic
    # Manager in CARLA 0.9.16 (they stopped dead); set_autopilot per car works.
    actors: list[carla.Actor] = []
    lane = hero_wp.get_right_lane()
    while (
        lane is not None
        and lane.lane_type == carla.LaneType.Driving
        and (lane.lane_id > 0) == (hero_wp.lane_id > 0)
    ):
        for s in offsets_m:
            wps = lane.next(s) if s > 0 else lane.previous(-s)
            if not wps:
                continue
            tf = wps[0].transform
            tf.location.z += 0.5
            bp = rng.choice(bps)
            bp.set_attribute("role_name", "traffic")
            a = world.try_spawn_actor(bp, tf)
            if a is not None:
                actors.append(a)
        lane = lane.get_right_lane()
    for a in actors:
        a.set_autopilot(True, tm_port)
        tm.auto_lane_change(a, False)
        # the Traffic Manager drives relative to the road's limit; aim for the hero's speed
        limit = a.get_speed_limit() or 90.0
        tm.vehicle_percentage_speed_difference(a, 100.0 * (1.0 - speed_kmh / limit))
    return actors


def release_traffic(client: carla.Client, tm_port: int = 8000) -> None:
    client.get_trafficmanager(tm_port).set_synchronous_mode(False)


# Our own light, next to CARLA's presets: a lower sun than ClearNoon, so trees, rock and cars have
# shape and shadow, with broken cloud and a little haze for distance.
OUR_WEATHER = {
    "ClearAfternoon": {
        "sun_altitude_angle": 28.0,
        "sun_azimuth_angle": 60.0,
        "cloudiness": 15.0,
        "wind_intensity": 15.0,
        "fog_density": 2.0,
        "fog_distance": 60.0,
        "fog_falloff": 0.6,
        "wetness": 0.0,
        "scattering_intensity": 1.0,
        "mie_scattering_scale": 0.03,
        "rayleigh_scattering_scale": 0.0331,
    },
}


def set_weather(world: carla.World, name: str) -> bool:
    """Apply our light (OUR_WEATHER) or a CARLA weather preset by name (e.g. ClearNoon,
    ClearNight, HardRainNight). Returns True when it is a night preset (headlights on)."""
    if name in OUR_WEATHER:
        world.set_weather(carla.WeatherParameters(**OUR_WEATHER[name]))
        return False
    preset = getattr(carla.WeatherParameters, name, None)
    if not isinstance(preset, carla.WeatherParameters):
        names = sorted(
            n
            for n in dir(carla.WeatherParameters)
            if isinstance(getattr(carla.WeatherParameters, n), carla.WeatherParameters)
        )
        names = [*OUR_WEATHER, *names]
        raise ValueError(f"unknown weather {name!r}; one of: {', '.join(names)}")
    world.set_weather(preset)
    return "Night" in name or "Sunset" in name


def geolocation(world_map: carla.Map, loc: carla.Location) -> tuple[float, float]:
    """(latitude, longitude) of a map position: the 'GPS' the SOS would carry."""
    g = world_map.transform_to_geolocation(loc)
    return round(g.latitude, 6), round(g.longitude, 6)


@dataclass
class Collisions:
    """Collision sensor on the hero car; events are (sim frame, other actor type, impulse)."""

    events: list[tuple[int, str, float]] = field(default_factory=list)
    sensor: carla.Sensor | None = None

    def attach(self, world: carla.World, car: carla.Vehicle) -> carla.Sensor:
        bp = world.get_blueprint_library().find("sensor.other.collision")
        self.sensor = world.spawn_actor(bp, carla.Transform(), attach_to=car)
        self.sensor.listen(
            lambda e: self.events.append(
                (e.frame, e.other_actor.type_id, e.normal_impulse.length())
            )
        )
        return self.sensor
