import numpy as np
import pygame

from rtdms_sim.app import draw_camera, rear_guides
from rtdms_sim.drive import ground_px

SIZE = (1280, 720)


def test_ground_behind_the_car_projects_like_a_parking_camera() -> None:
    near, far = ground_px(1.0, 0.0, SIZE), ground_px(4.0, 0.0, SIZE)
    assert near is not None and far is not None
    assert near[0] == far[0] == 640  # straight behind = middle of the picture
    assert near[1] > far[1]  # closer ground is lower
    right = ground_px(1.0, 1.0, SIZE)
    assert right is not None and right[0] > 640  # mirrored: the car's right stays on the right


def test_guides_go_from_far_green_to_near_red_and_get_wider() -> None:
    guides = rear_guides(SIZE)
    assert len(guides) == 3
    widths = [max(x for x, _ in pts) - min(x for x, _ in pts) for pts, _ in guides]
    assert widths == sorted(widths)


def test_camera_picture_keeps_its_colours_and_only_the_rear_one_is_mirrored() -> None:
    bgra = np.zeros((2, 3, 4), np.uint8)  # alpha 0: must be ignored
    bgra[0, 0] = (10, 20, 200, 0)  # reddish, top left
    screen = pygame.Surface((3, 2))
    draw_camera(screen, bgra, mirror=False)
    assert screen.get_at((0, 0))[:3] == (200, 20, 10) and screen.get_at((2, 0))[:3] == (0, 0, 0)
    draw_camera(screen, bgra, mirror=True)
    assert screen.get_at((2, 0))[:3] == (200, 20, 10) and screen.get_at((0, 0))[:3] == (0, 0, 0)
