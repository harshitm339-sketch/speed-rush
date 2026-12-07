SPEED RUSH
A feature-rich lane-switching car dodging game built with Pygame.

Controls:
    LEFT / RIGHT ARROW      -> switch lanes (in-game) / change car (in menu)
    LEFT SHIFT / UP ARROW   -> hold to activate Nitro Boost
    P                       -> pause / resume
    ENTER / SPACE           -> start game / restart after game over
    ESC                     -> quit

Author: Built as a BCA mini project


import pygame
import random
import json
import os
import sys
import math
from array import array

# ---------------------------------------------------------------------------
# CONFIG / CONSTANTS
# ---------------------------------------------------------------------------
WIDTH, HEIGHT = 480, 700
FPS = 60

ROAD_LEFT = 90
ROAD_RIGHT = WIDTH - 90
LANE_COUNT = 3
LANE_WIDTH = (ROAD_RIGHT - ROAD_LEFT) // LANE_COUNT

PLAYER_W, PLAYER_H = 46, 86

SAVE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "speed_rush_save.json")

# Colors
WHITE = (245, 245, 245)
BLACK = (15, 15, 15)
GRAY = (60, 60, 65)
LIGHT_GRAY = (110, 110, 115)
YELLOW = (250, 210, 40)
RED = (220, 60, 60)
GREEN = (60, 200, 100)
BLUE = (70, 140, 240)
PURPLE = (170, 90, 220)
ORANGE = (240, 150, 50)
CYAN = (80, 220, 230)
GRASS = (35, 90, 45)

# Unlockable car skins (unlocked once the player's saved high score reaches the threshold)
CAR_SKINS = [
    {"name": "Rookie Blue",    "color": BLUE,          "unlock_score": 0},
    {"name": "Crimson Racer",  "color": RED,           "unlock_score": 1000},
    {"name": "Golden Bolt",    "color": YELLOW,        "unlock_score": 3000},
    {"name": "Shadow Phantom", "color": (55, 55, 65),  "unlock_score": 6000},
]

# Background stage themes, unlocked purely by score (visual progression, no save needed)
STAGES = [
    {"name": "Highway",       "bg": GRASS,           "threshold": 0},
    {"name": "City Outskirts","bg": (34, 48, 58),    "threshold": 1500},
    {"name": "night Drive",   "bg": (12, 12, 32),    "threshold": 3500},
    {"name": "Desert Run",    "bg": (110, 84, 42),   "threshold": 6500},
]

# Regular (single-lane) obstacle kinds and their relative stats
OBSTACLE_KINDS = {
    "car":   {"w": 46, "h": 86,  "speed_mult": 1.00, "points": 10, "weight": 55, "color": None},
    "truck": {"w": 56, "h": 112, "speed_mult": 0.75, "points": 20, "weight": 20, "color": (90, 90, 95)},
    "cone":  {"w": 26, "h": 32,  "speed_mult": 1.15, "points": 5,  "weight": 25, "color": ORANGE},
}


# ---------------------------------------------------------------------------
# SOUND GENERATION (pure standard library -- no numpy needed)
# ---------------------------------------------------------------------------
def make_tone(freq=440, duration=0.12, volume=0.4, wave="square", sample_rate=44100, channels=2):
    try:
        n_samples = int(sample_rate * duration)
        samples = array("h")
        for i in range(n_samples):
            value = math.sin(2 * math.pi * freq * i / sample_rate)
            if wave == "square":
                value = 1.0 if value >= 0 else -1.0
            value *= (1 - i / n_samples) * volume * 32767
            frame = int(value)
            for _ in range(channels):
                samples.append(frame)
        return pygame.mixer.Sound(buffer=samples.tobytes())
    except Exception:
        return None


def make_sweep(f_start, f_end, duration=0.3, volume=0.4, sample_rate=44100, channels=2):
    try:
        n_samples = int(sample_rate * duration)
        samples = array("h")
        phase = 0.0
        for i in range(n_samples):
            progress = i / n_samples
            freq = f_start + (f_end - f_start) * progress
            phase += 2 * math.pi * freq / sample_rate
            value = 1.0 if math.sin(phase) >= 0 else -1.0
            value *= (1 - progress) * volume * 32767
            frame = int(value)
            for _ in range(channels):
                samples.append(frame)
        return pygame.mixer.Sound(buffer=samples.tobytes())
    except Exception:
        return None


class Sounds:
    """Best-effort sound generation. If the mixer isn't available, every
    sound silently becomes a no-op instead of crashing the game."""

    def __init__(self, audio_ready):
        self.enabled = False
        if not audio_ready:
            return
        init_info = pygame.mixer.get_init()
        if not init_info:
            return
        sample_rate, _fmt, channels = init_info
        channels = max(1, channels)

        self.crash = make_sweep(500, 80, 0.35, 0.5, sample_rate, channels)
        self.powerup = make_tone(880, 0.10, 0.35, "square", sample_rate, channels)
        self.coin = make_sweep(600, 1200, 0.10, 0.3, sample_rate, channels)
        self.lane_switch = make_tone(300, 0.05, 0.15, "square", sample_rate, channels)
        self.gameover = make_sweep(400, 60, 0.6, 0.5, sample_rate, channels)
        self.milestone = make_sweep(700, 1000, 0.2, 0.3, sample_rate, channels)
        self.nitro = make_sweep(200, 900, 0.25, 0.3, sample_rate, channels)
        self.combo = make_tone(1000, 0.07, 0.3, "square", sample_rate, channels)
        self.unlock = make_sweep(500, 1400, 0.4, 0.35, sample_rate, channels)

        self.enabled = any([
            self.crash, self.powerup, self.coin, self.lane_switch,
            self.gameover, self.milestone, self.nitro, self.combo, self.unlock
        ])

    def play(self, name):
        if not self.enabled:
            return
        sound = getattr(self, name, None)
        if sound:
            sound.play()


# ---------------------------------------------------------------------------
# SAVE DATA (high score + selected skin)
# ---------------------------------------------------------------------------
def load_save_data():
    try:
        with open(SAVE_FILE, "r") as f:
            data = json.load(f)
            return {
                "high_score": data.get("high_score", 0),
                "selected_skin": data.get("selected_skin", CAR_SKINS[0]["name"]),
            }
    except (FileNotFoundError, json.JSONDecodeError):
        return {"high_score": 0, "selected_skin": CAR_SKINS[0]["name"]}


def save_save_data(data):
    try:
        with open(SAVE_FILE, "w") as f:
            json.dump(data, f)
    except OSError:
        pass


# ---------------------------------------------------------------------------
# GAME OBJECTS
# ---------------------------------------------------------------------------
def lane_center_x(lane_index):
    return ROAD_LEFT + LANE_WIDTH * lane_index + LANE_WIDTH // 2


def current_stage_index(score):
    idx = 0
    for i, s in enumerate(STAGES):
        if score >= s["threshold"]:
            idx = i
    return idx


class Car:
    """Realistic top-down sedan drawn with shaded body panels, tinted
    glass, lights, mirrors and detailed wheels."""

    def __init__(self, x, y, w, h, color, accent=None):
        self.x = x
        self.y = y
        self.w = w
        self.h = h
        self.color = color
        self.accent = accent or WHITE

    @property
    def rect(self):
        return pygame.Rect(self.x - self.w // 2, self.y - self.h // 2, self.w, self.h)

    @staticmethod
    def _shade(color, factor):
        """Lighten (factor > 1) or darken (factor < 1) an RGB color."""
        return tuple(max(0, min(255, int(c * factor))) for c in color)

    def draw(self, surf, flipped=False):
        """Draws a realistic top-down sedan: shaded rounded body, tinted
        windshield/rear-window with a glass highlight streak, a darker
        roof panel with side windows, mirrors, headlights/taillights,
        a soft drop shadow, and wheels tucked mostly under the body with
        visible rims. `flipped` puts the nose at the bottom (oncoming
        traffic)."""
        r = self.rect
        w, h = r.w, r.h
        cx = r.centerx

        def y_at(frac):
            # frac=0 -> front of the car, frac=1 -> rear
            return r.top + frac * h if not flipped else r.bottom - frac * h

        body = self.color
        dark = self._shade(body, 0.62)
        darker = self._shade(body, 0.45)
        light = self._shade(body, 1.35)
        glass = (42, 56, 68)
        glass_hi = (175, 205, 220)

        # --- Drop shadow ---
        shadow = pygame.Surface((w + 12, h + 12), pygame.SRCALPHA)
        pygame.draw.ellipse(shadow, (0, 0, 0, 65), (6, 8, w, h - 4))
        surf.blit(shadow, (r.x - 6, r.y - 2))

        # --- Wheels (drawn first so the body overlaps most of each tire,
        #     leaving just the outer edge peeking out like a wheel arch) ---
        wheel_w = max(6, int(w * 0.16))
        wheel_h = max(14, int(h * 0.20))
        wheel_inset = w * 0.5 - wheel_w * 0.35
        for ax_y in (y_at(0.24), y_at(0.80)):
            for side in (-1, 1):
                wr = pygame.Rect(0, 0, wheel_w, wheel_h)
                wr.center = (cx + side * wheel_inset, ax_y)
                pygame.draw.rect(surf, (18, 18, 18), wr, border_radius=4)
                rim = wr.inflate(-wheel_w * 0.45, -wheel_h * 0.45)
                pygame.draw.ellipse(surf, (155, 155, 160), rim)
                pygame.draw.line(surf, (95, 95, 100), rim.midtop, rim.midbottom, 1)
                pygame.draw.line(surf, (95, 95, 100), rim.midleft, rim.midright, 1)

        # --- Main body ---
        body_rect = pygame.Rect(r.x + 3, r.y + 2, w - 6, h - 4)
        pygame.draw.rect(surf, dark, body_rect, border_radius=16)
        inner = body_rect.inflate(-4, -4)
        pygame.draw.rect(surf, body, inner, border_radius=14)

        # sunlight sheen down the centerline
        sheen_w = max(3, int(w * 0.10))
        pygame.draw.rect(surf, light, (cx - sheen_w // 2, inner.top + 4, sheen_w, inner.h - 8), border_radius=8)

        # front & rear bumper shading
        pygame.draw.rect(surf, darker, (r.x + 6, y_at(0.02) - 4, w - 12, 8), border_radius=4)
        pygame.draw.rect(surf, darker, (r.x + 6, y_at(0.98) - 4, w - 12, 8), border_radius=4)

        # --- Headlights / taillights ---
        hl_w, hl_h = max(4, int(w * 0.14)), max(4, int(h * 0.05))
        for side in (-1, 1):
            hl = pygame.Rect(0, 0, hl_w, hl_h)
            hl.center = (cx + side * (w * 0.28), y_at(0.06))
            pygame.draw.ellipse(surf, (255, 248, 200), hl)
            tl = pygame.Rect(0, 0, hl_w, hl_h)
            tl.center = (cx + side * (w * 0.28), y_at(0.94))
            pygame.draw.rect(surf, (205, 30, 30), tl, border_radius=2)

        # --- Windshield ---
        wtop, wbot = y_at(0.22), y_at(0.36)
        wind = pygame.Rect(0, 0, w * 0.62, abs(wbot - wtop))
        wind.center = (cx, (wtop + wbot) / 2)
        pygame.draw.rect(surf, glass, wind, border_radius=6)
        pygame.draw.line(surf, glass_hi, (wind.left + 4, wind.top + 3), (wind.right - 10, wind.bottom - 4), 2)

        # --- Roof / cabin with side windows ---
        rtop, rbot = y_at(0.38), y_at(0.66)
        roof = pygame.Rect(0, 0, w * 0.66, abs(rbot - rtop))
        roof.center = (cx, (rtop + rbot) / 2)
        pygame.draw.rect(surf, dark, roof, border_radius=8)
        pygame.draw.rect(surf, glass, (roof.left + 2, roof.top + 2, roof.w - 4, 5), border_radius=3)
        pygame.draw.rect(surf, glass, (roof.left + 2, roof.bottom - 7, roof.w - 4, 5), border_radius=3)

        # side mirrors
        mirror_y = y_at(0.34)
        for side in (-1, 1):
            pygame.draw.rect(surf, dark, (cx + side * (w * 0.52) - 2, mirror_y - 3, 5, 7), border_radius=2)

        # --- Rear windshield ---
        rwtop, rwbot = y_at(0.70), y_at(0.82)
        rwind = pygame.Rect(0, 0, w * 0.58, abs(rwbot - rwtop))
        rwind.center = (cx, (rwtop + rwbot) / 2)
        pygame.draw.rect(surf, glass, rwind, border_radius=6)

        # --- Accent racing stripe down the hood/trunk (uses the car's accent color) ---
        stripe_w = max(2, int(w * 0.06))
        pygame.draw.rect(surf, self.accent, (cx - stripe_w // 2, y_at(0.03), stripe_w, abs(y_at(0.20) - y_at(0.03))))
        pygame.draw.rect(surf, self.accent, (cx - stripe_w // 2, y_at(0.84), stripe_w, abs(y_at(0.97) - y_at(0.84))))


class Player:
    def __init__(self, skin_color):
        self.lane = 1
        self.x = lane_center_x(self.lane)
        self.y = HEIGHT - 120
        self.target_x = self.x
        self.car = Car(self.x, self.y, PLAYER_W, PLAYER_H, skin_color, WHITE)
        self.lives = 3
        self.invincible_timer = 0
        self.shield_timer = 0
        self.blink = False
        self.nitro = 100.0
        self.nitro_max = 100.0
        self.boosting = False

    def move_lane(self, direction):
        new_lane = self.lane + direction
        if 0 <= new_lane < LANE_COUNT:
            self.lane = new_lane
            self.target_x = lane_center_x(self.lane)
            return True
        return False

    def update(self, dt, boost_held):
        self.x += (self.target_x - self.x) * min(1, dt * 12)
        self.car.x = self.x
        self.car.y = self.y

        if self.invincible_timer > 0:
            self.invincible_timer -= dt
        if self.shield_timer > 0:
            self.shield_timer -= dt

        if boost_held and self.nitro > 0:
            self.boosting = True
            self.nitro = max(0.0, self.nitro - 42 * dt)
        else:
            self.boosting = False
            self.nitro = min(self.nitro_max, self.nitro + 16 * dt)

        self.blink = (self.invincible_timer > 0 or self.shield_timer > 0) and int(pygame.time.get_ticks() / 100) % 2 == 0

    @property
    def is_protected(self):
        return self.invincible_timer > 0 or self.shield_timer > 0

    @property
    def rect(self):
        return self.car.rect

    def draw(self, surf):
        if self.blink:
            return
        self.car.draw(surf)
        if self.shield_timer > 0:
            s = pygame.Surface((120, 120), pygame.SRCALPHA)
            pygame.draw.circle(s, (90, 170, 255, 120), (60, 60), 55, 4)
            surf.blit(s, (self.x - 60, self.y - 60))


class Obstacle:
    def __init__(self, lane, y, base_speed, kind="car"):
        self.lane = lane
        self.x = lane_center_x(lane)
        self.y = y
        self.kind = kind
        stats = OBSTACLE_KINDS[kind]
        self.w, self.h = stats["w"], stats["h"]
        self.speed = base_speed * stats["speed_mult"]
        self.points = stats["points"]
        color = stats["color"] or random.choice([RED, PURPLE, (200, 90, 60)])
        self.car = Car(self.x, self.y, self.w, self.h, color, WHITE)
        self.near_counted = False

    def update(self, dt, speed_multiplier, slow_mo):
        mult = 0.4 if slow_mo else 1.0
        self.y += self.speed * speed_multiplier * mult * dt
        self.car.y = self.y

    @property
    def rect(self):
        return self.car.rect

    def draw(self, surf):
        if self.kind == "cone":
            r = self.rect
            pygame.draw.polygon(surf, ORANGE, [(r.centerx, r.top), (r.left, r.bottom), (r.right, r.bottom)])
            pygame.draw.rect(surf, WHITE, (r.left + 4, r.bottom - 12, r.width - 8, 5))
        elif self.kind == "truck":
            r = self.rect
            pygame.draw.rect(surf, self.car.color, r, border_radius=6)
            pygame.draw.rect(surf, WHITE, (r.x + 6, r.y + r.h - 34, r.w - 12, 22), border_radius=4)
            pygame.draw.rect(surf, BLACK, (r.x - 3, r.y + 14, 8, 18), border_radius=3)
            pygame.draw.rect(surf, BLACK, (r.x + r.w - 5, r.y + 14, 8, 18), border_radius=3)
            pygame.draw.rect(surf, BLACK, (r.x - 3, r.y + r.h - 32, 8, 18), border_radius=3)
            pygame.draw.rect(surf, BLACK, (r.x + r.w - 5, r.y + r.h - 32, 8, 18), border_radius=3)
        else:
            self.car.draw(surf, flipped=True)


class PowerUp:
    KINDS = ["shield", "slowmo", "coin"]
    COLORS = {"shield": BLUE, "slowmo": PURPLE, "coin": YELLOW}

    def __init__(self, lane, y, kind=None):
        self.lane = lane
        self.x = lane_center_x(lane)
        self.y = y
        self.kind = kind or random.choice(self.KINDS)
        self.radius = 16

    def update(self, dt, speed_multiplier, slow_mo):
        mult = 0.4 if slow_mo else 1.0
        self.y += 220 * speed_multiplier * mult * dt

    @property
    def rect(self):
        return pygame.Rect(self.x - self.radius, self.y - self.radius, self.radius * 2, self.radius * 2)

    def draw(self, surf, font):
        color = self.COLORS[self.kind]
        pulse = 2 * math.sin(pygame.time.get_ticks() / 150)
        pygame.draw.circle(surf, color, (int(self.x), int(self.y)), int(self.radius + pulse))
        pygame.draw.circle(surf, WHITE, (int(self.x), int(self.y)), int(self.radius + pulse), 2)
        letter = {"shield": "S", "slowmo": "Z", "coin": "$"}[self.kind]
        label = font.render(letter, True, WHITE)
        surf.blit(label, label.get_rect(center=(self.x, self.y)))


# ---------------------------------------------------------------------------
# ROAD / BACKGROUND (theme changes with score, plus scrolling scenery)
# ---------------------------------------------------------------------------
class Road:
    def __init__(self):
        self.dash_offset = 0
        self.decor_offset = 0
        self.star_positions = [(random.randint(0, WIDTH), random.randint(0, HEIGHT // 2)) for _ in range(40)]

    def update(self, dt, speed_multiplier):
        self.dash_offset = (self.dash_offset + 260 * speed_multiplier * dt) % 40
        self.decor_offset = (self.decor_offset + 160 * speed_multiplier * dt) % 160

    def draw(self, surf, stage_idx):
        bg = STAGES[stage_idx]["bg"]
        surf.fill(bg)

        if stage_idx == 2:  # Night Drive -- stars + moon
            for sx, sy in self.star_positions:
                pygame.draw.circle(surf, WHITE, (sx, sy), 1)
            pygame.draw.circle(surf, (230, 230, 210), (WIDTH - 60, 60), 26)

        self._draw_side_decor(surf, stage_idx, ROAD_LEFT - 45)
        self._draw_side_decor(surf, stage_idx, ROAD_RIGHT + 45)

        pygame.draw.rect(surf, GRAY, (ROAD_LEFT, 0, ROAD_RIGHT - ROAD_LEFT, HEIGHT))
        pygame.draw.rect(surf, WHITE, (ROAD_LEFT - 4, 0, 4, HEIGHT))
        pygame.draw.rect(surf, WHITE, (ROAD_RIGHT, 0, 4, HEIGHT))
        for lane_i in range(1, LANE_COUNT):
            x = ROAD_LEFT + LANE_WIDTH * lane_i
            y = -40 + self.dash_offset
            while y < HEIGHT:
                pygame.draw.rect(surf, YELLOW, (x - 3, y, 6, 24))
                y += 40

    def _draw_side_decor(self, surf, stage_idx, x):
        y = -160 + self.decor_offset
        while y < HEIGHT:
            if stage_idx == 0:
                self._tree(surf, x, y)
            elif stage_idx == 1:
                self._building(surf, x, y)
            elif stage_idx == 2:
                self._building(surf, x, y, night=True)
            else:
                self._cactus(surf, x, y)
            y += 160

    def _tree(self, surf, x, y):
        pygame.draw.rect(surf, (90, 60, 30), (x - 4, y + 30, 8, 24))
        pygame.draw.circle(surf, (30, 110, 50), (x, y + 20), 22)

    def _building(self, surf, x, y, night=False):
        color = (50, 55, 65) if not night else (20, 20, 35)
        pygame.draw.rect(surf, color, (x - 20, y - 20, 40, 90))
        window_color = YELLOW if night else (180, 200, 220)
        for wy in range(y - 12, y + 60, 18):
            for wx in range(x - 14, x + 14, 14):
                pygame.draw.rect(surf, window_color, (wx, wy, 6, 8))

    def _cactus(self, surf, x, y):
        green = (60, 120, 60)
        pygame.draw.rect(surf, green, (x - 5, y, 10, 40))
        pygame.draw.rect(surf, green, (x - 16, y + 10, 10, 20))
        pygame.draw.rect(surf, green, (x + 6, y + 5, 10, 22))


# ---------------------------------------------------------------------------
# GAME CLASS
# ---------------------------------------------------------------------------
class Game:
    STATE_MENU = "menu"
    STATE_PLAYING = "playing"
    STATE_PAUSED = "paused"
    STATE_GAMEOVER = "gameover"

    def __init__(self):
        pygame.init()

        audio_ready = False
        try:
            pygame.mixer.init()
            audio_ready = True
        except pygame.error as e:
            print(f"[Speed Rush] Audio device unavailable, running without sound: {e}")

        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        pygame.display.set_caption("Speed Rush")
        self.clock = pygame.time.Clock()

        self.font_big = pygame.font.SysFont("arial", 54, bold=True)
        self.font_med = pygame.font.SysFont("arial", 28, bold=True)
        self.font_small = pygame.font.SysFont("arial", 20)
        self.font_tiny = pygame.font.SysFont("arial", 16)

        self.sounds = Sounds(audio_ready)
        self.save_data = load_save_data()
        self.high_score = self.save_data["high_score"]

        self.menu_skin_index = 0
        self._sync_menu_skin_to_save()

        self.state = self.STATE_MENU
        self.reset()

    # -------------------------------------------------------------
    def unlocked_skins(self):
        return [s for s in CAR_SKINS if self.high_score >= s["unlock_score"]]

    def _sync_menu_skin_to_save(self):
        unlocked = self.unlocked_skins()
        for i, s in enumerate(unlocked):
            if s["name"] == self.save_data.get("selected_skin"):
                self.menu_skin_index = i
                return
        self.menu_skin_index = 0

    def selected_skin_color(self):
        unlocked = self.unlocked_skins()
        if not unlocked:
            return CAR_SKINS[0]["color"]
        idx = self.menu_skin_index % len(unlocked)
        return unlocked[idx]["color"]

    def reset(self):
        self.player = Player(self.selected_skin_color())
        self.road = Road()
        self.obstacles = []
        self.powerups = []
        self.particles = []
        self.floating_texts = []
        self.score = 0
        self.speed_multiplier = 1.0
        self.obstacle_timer = 0
        self.powerup_timer = random.uniform(4, 7)
        self.barrier_timer = 14.0
        self.slow_mo_timer = 0
        self.next_milestone = 500
        self.combo_count = 0
        self.combo_timer = 0
        self.stage_idx = 0
        self.stage_banner_timer = 0
        self.stage_banner_text = ""
        self.game_time = 0

    # -------------------------------------------------------------
    def weighted_obstacle_kind(self):
        kinds = list(OBSTACLE_KINDS.keys())
        weights = [OBSTACLE_KINDS[k]["weight"] for k in kinds]
        return random.choices(kinds, weights=weights, k=1)[0]

    def spawn_obstacle(self):
        lane = random.randint(0, LANE_COUNT - 1)
        recent_same_lane = [o for o in self.obstacles if o.lane == lane and o.y < 150]
        if recent_same_lane:
            lane = random.choice([l for l in range(LANE_COUNT) if l != lane])
        base_speed = random.uniform(220, 300)
        kind = self.weighted_obstacle_kind()
        self.obstacles.append(Obstacle(lane, -OBSTACLE_KINDS[kind]["h"], base_speed, kind))

    def spawn_barrier_wave(self):
        """A synchronized wall of obstacles blocking every lane except one."""
        open_lane = random.randint(0, LANE_COUNT - 1)
        base_speed = random.uniform(180, 230)
        for lane in range(LANE_COUNT):
            if lane == open_lane:
                continue
            self.obstacles.append(Obstacle(lane, -120, base_speed, "truck"))

    def spawn_powerup(self):
        lane = random.randint(0, LANE_COUNT - 1)
        self.powerups.append(PowerUp(lane, -30))

    def spawn_crash_particles(self, x, y):
        for _ in range(18):
            angle = random.uniform(0, math.pi * 2)
            speed = random.uniform(60, 220)
            self.particles.append({
                "x": x, "y": y,
                "vx": math.cos(angle) * speed, "vy": math.sin(angle) * speed,
                "life": random.uniform(0.3, 0.6), "color": random.choice([RED, ORANGE, YELLOW])
            })

    def spawn_nitro_particles(self, x, y):
        for _ in range(2):
            self.particles.append({
                "x": x + random.uniform(-10, 10), "y": y + PLAYER_H / 2,
                "vx": random.uniform(-20, 20), "vy": random.uniform(160, 260),
                "life": random.uniform(0.2, 0.35), "color": random.choice([ORANGE, YELLOW, CYAN])
            })

    def add_floating_text(self, text, x, y, color=WHITE):
        self.floating_texts.append({"text": text, "x": x, "y": y, "life": 1.0, "max_life": 1.0, "color": color})

    def update_particles(self, dt):
        for p in self.particles[:]:
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
            p["life"] -= dt
            if p["life"] <= 0:
                self.particles.remove(p)

    def update_floating_texts(self, dt):
        for t in self.floating_texts[:]:
            t["y"] -= 40 * dt
            t["life"] -= dt
            if t["life"] <= 0:
                self.floating_texts.remove(t)

    def draw_particles(self, surf):
        for p in self.particles:
            size = max(1, int(p["life"] * 10))
            pygame.draw.circle(surf, p["color"], (int(p["x"]), int(p["y"])), size)

    def draw_floating_texts(self, surf):
        for t in self.floating_texts:
            alpha = max(0, min(255, int(255 * (t["life"] / t["max_life"]))))
            label = self.font_small.render(t["text"], True, t["color"])
            label.set_alpha(alpha)
            surf.blit(label, label.get_rect(center=(t["x"], t["y"])))

    # -------------------------------------------------------------
    def handle_input_menu(self, event):
        if event.type != pygame.KEYDOWN:
            return
        unlocked = self.unlocked_skins()
        if event.key == pygame.K_LEFT:
            self.menu_skin_index = (self.menu_skin_index - 1) % max(1, len(unlocked))
            self.sounds.play("lane_switch")
        elif event.key == pygame.K_RIGHT:
            self.menu_skin_index = (self.menu_skin_index + 1) % max(1, len(unlocked))
            self.sounds.play("lane_switch")
        elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
            if unlocked:
                self.save_data["selected_skin"] = unlocked[self.menu_skin_index % len(unlocked)]["name"]
                save_save_data(self.save_data)
            self.reset()
            self.state = self.STATE_PLAYING

    def handle_input_playing(self, event):
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_LEFT:
                if self.player.move_lane(-1):
                    self.sounds.play("lane_switch")
            elif event.key == pygame.K_RIGHT:
                if self.player.move_lane(1):
                    self.sounds.play("lane_switch")
            elif event.key == pygame.K_p:
                self.state = self.STATE_PAUSED

    def update_playing(self, dt, boost_held):
        self.game_time += dt

        was_boosting = self.player.boosting
        self.player.update(dt, boost_held)
        if self.player.boosting:
            self.spawn_nitro_particles(self.player.x, self.player.y)
            if not was_boosting:
                self.sounds.play("nitro")

        boost_bonus = 1.5 if self.player.boosting else 1.0
        self.speed_multiplier = (1.0 + min(1.2, self.score / 4000)) * boost_bonus

        slow_mo = self.slow_mo_timer > 0
        if slow_mo:
            self.slow_mo_timer -= dt

        self.road.update(dt, self.speed_multiplier * (0.4 if slow_mo else 1.0))

        # stage progression
        new_stage = current_stage_index(self.score)
        if new_stage != self.stage_idx:
            self.stage_idx = new_stage
            self.stage_banner_text = f"Stage {new_stage + 1}: {STAGES[new_stage]['name']}"
            self.stage_banner_timer = 3.0
        if self.stage_banner_timer > 0:
            self.stage_banner_timer -= dt

        # combo window countdown
        if self.combo_timer > 0:
            self.combo_timer -= dt
            if self.combo_timer <= 0:
                self.combo_count = 0

        # spawn regular obstacles
        self.obstacle_timer -= dt
        spawn_interval = max(0.45, 1.3 - self.score / 6000)
        if self.obstacle_timer <= 0:
            self.spawn_obstacle()
            self.obstacle_timer = spawn_interval

        # spawn occasional multi-lane barrier waves (only once player has some experience)
        self.barrier_timer -= dt
        if self.barrier_timer <= 0 and self.score > 400:
            self.spawn_barrier_wave()
            self.barrier_timer = random.uniform(12, 18)

        # spawn powerups
        self.powerup_timer -= dt
        if self.powerup_timer <= 0:
            self.spawn_powerup()
            self.powerup_timer = random.uniform(5, 9)

        # update obstacles
        for o in self.obstacles[:]:
            o.update(dt, self.speed_multiplier, slow_mo)

            if not o.near_counted and abs(o.lane - self.player.lane) == 1:
                vertical_gap = abs(o.y - self.player.y)
                if vertical_gap < (o.h / 2 + PLAYER_H / 2 + 6):
                    o.near_counted = True
                    self.register_near_miss(o)

            if o.y > HEIGHT + o.h:
                self.obstacles.remove(o)
                self.score += o.points

            elif o.rect.colliderect(self.player.rect) and not self.player.is_protected:
                self.obstacles.remove(o)
                self.spawn_crash_particles(self.player.x, self.player.y)
                self.sounds.play("crash")
                self.player.lives -= 1
                self.player.invincible_timer = 1.5
                self.combo_count = 0
                self.combo_timer = 0
                if self.player.lives <= 0:
                    self.end_game()

        # update powerups
        for p in self.powerups[:]:
            p.update(dt, self.speed_multiplier, slow_mo)
            if p.y > HEIGHT + 30:
                self.powerups.remove(p)
            elif p.rect.colliderect(self.player.rect):
                self.apply_powerup(p.kind)
                self.powerups.remove(p)

        self.update_particles(dt)
        self.update_floating_texts(dt)

        self.score += dt * 20 * self.speed_multiplier
        if self.score >= self.next_milestone:
            self.sounds.play("milestone")
            self.next_milestone += 500

        # newly unlocked skin check (fires once, mid-run, based on live score)
        for s in CAR_SKINS:
            if abs(self.score - s["unlock_score"]) < 5 and self.score >= s["unlock_score"] and self.high_score < s["unlock_score"]:
                self.sounds.play("unlock")
                self.add_floating_text(f"Unlocked: {s['name']}!", self.player.x, self.player.y - 60, YELLOW)

    def register_near_miss(self, obstacle):
        self.combo_timer = 3.0
        self.combo_count += 1
        bonus = 15 * self.combo_count
        self.score += bonus
        self.sounds.play("combo")
        color = YELLOW if self.combo_count > 1 else WHITE
        text = f"+{bonus} Combo x{self.combo_count}!" if self.combo_count > 1 else f"+{bonus} Close Call!"
        self.add_floating_text(text, obstacle.x, obstacle.y, color)

    def apply_powerup(self, kind):
        if kind == "shield":
            self.player.shield_timer = 5.0
            self.sounds.play("powerup")
        elif kind == "slowmo":
            self.slow_mo_timer = 4.0
            self.sounds.play("powerup")
        elif kind == "coin":
            self.score += 150
            self.sounds.play("coin")

    def end_game(self):
        self.state = self.STATE_GAMEOVER
        self.sounds.play("gameover")
        final_score = int(self.score)
        if final_score > self.high_score:
            self.high_score = final_score
            self.save_data["high_score"] = final_score
            save_save_data(self.save_data)

    # -------------------------------------------------------------
    def draw_hud(self, surf):
        score_label = self.font_small.render(f"Score: {int(self.score)}", True, WHITE)
        surf.blit(score_label, (10, 10))
        hs_label = self.font_tiny.render(f"Best: {self.high_score}", True, LIGHT_GRAY)
        surf.blit(hs_label, (10, 36))
        stage_label = self.font_tiny.render(STAGES[self.stage_idx]["name"], True, LIGHT_GRAY)
        surf.blit(stage_label, stage_label.get_rect(topright=(WIDTH - 10, 36)))

        for i in range(self.player.lives):
            cx = WIDTH - 30 - i * 26
            pygame.draw.circle(surf, RED, (cx - 5, 18), 7)
            pygame.draw.circle(surf, RED, (cx + 5, 18), 7)
            pygame.draw.polygon(surf, RED, [(cx - 12, 20), (cx + 12, 20), (cx, 34)])

        # nitro bar
        bar_x, bar_y, bar_w, bar_h = 10, HEIGHT - 34, 140, 16
        pygame.draw.rect(surf, GRAY, (bar_x, bar_y, bar_w, bar_h), border_radius=6)
        fill_w = int(bar_w * (self.player.nitro / self.player.nitro_max))
        bar_color = CYAN if not self.player.boosting else ORANGE
        pygame.draw.rect(surf, bar_color, (bar_x, bar_y, fill_w, bar_h), border_radius=6)
        pygame.draw.rect(surf, WHITE, (bar_x, bar_y, bar_w, bar_h), 2, border_radius=6)
        label = self.font_tiny.render("NITRO", True, WHITE)
        surf.blit(label, (bar_x + bar_w + 8, bar_y - 1))

        if self.combo_count > 1:
            combo_label = self.font_med.render(f"COMBO x{self.combo_count}", True, YELLOW)
            surf.blit(combo_label, combo_label.get_rect(center=(WIDTH // 2, 70)))

        y_off = 60
        if self.player.shield_timer > 0:
            t = self.font_tiny.render(f"Shield {self.player.shield_timer:.1f}s", True, BLUE)
            surf.blit(t, (10, y_off))
            y_off += 18
        if self.slow_mo_timer > 0:
            t = self.font_tiny.render(f"Slow-Mo {self.slow_mo_timer:.1f}s", True, PURPLE)
            surf.blit(t, (10, y_off))

        if self.stage_banner_timer > 0:
            overlay_alpha = min(200, int(255 * min(1, self.stage_banner_timer)))
            banner = self.font_med.render(self.stage_banner_text, True, WHITE)
            banner.set_alpha(overlay_alpha)
            surf.blit(banner, banner.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 200)))

    def draw_menu(self, surf):
        surf.fill(BLACK)
        title = self.font_big.render("SPEED RUSH", True, YELLOW)
        surf.blit(title, title.get_rect(center=(WIDTH // 2, 130)))

        subtitle = self.font_small.render("Dodge traffic. Grab power-ups. Survive.", True, WHITE)
        surf.blit(subtitle, subtitle.get_rect(center=(WIDTH // 2, 178)))

        unlocked = self.unlocked_skins()
        skin = unlocked[self.menu_skin_index % len(unlocked)] if unlocked else CAR_SKINS[0]
        demo_car = Car(WIDTH // 2, 300, PLAYER_W + 10, PLAYER_H + 10, skin["color"], WHITE)
        demo_car.draw(surf)

        if len(unlocked) > 1:
            arrow_l = self.font_med.render("<", True, WHITE)
            arrow_r = self.font_med.render(">", True, WHITE)
            surf.blit(arrow_l, (WIDTH // 2 - 90, 290))
            surf.blit(arrow_r, (WIDTH // 2 + 80, 290))

        name_label = self.font_small.render(skin["name"], True, WHITE)
        surf.blit(name_label, name_label.get_rect(center=(WIDTH // 2, 400)))

        next_locked = next((s for s in CAR_SKINS if self.high_score < s["unlock_score"]), None)
        if next_locked:
            hint = self.font_tiny.render(
                f"Next car '{next_locked['name']}' unlocks at {next_locked['unlock_score']} pts",
                True, LIGHT_GRAY)
            surf.blit(hint, hint.get_rect(center=(WIDTH // 2, 425)))

        prompt = self.font_med.render("Press ENTER to Start", True, GREEN)
        surf.blit(prompt, prompt.get_rect(center=(WIDTH // 2, 475)))

        hs = self.font_small.render(f"High Score: {self.high_score}", True, YELLOW)
        surf.blit(hs, hs.get_rect(center=(WIDTH // 2, 510)))

        lines = [
            "LEFT / RIGHT : Change Car   |   In-game: Change Lane",
            "HOLD SHIFT or UP : Nitro Boost      P : Pause",
            "Blue = Shield   Purple = Slow-Mo   Gold = Coins",
        ]
        for i, line in enumerate(lines):
            t = self.font_tiny.render(line, True, LIGHT_GRAY)
            surf.blit(t, t.get_rect(center=(WIDTH // 2, 570 + i * 22)))

    def draw_pause(self, surf):
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 180))
        surf.blit(overlay, (0, 0))
        t = self.font_big.render("PAUSED", True, WHITE)
        surf.blit(t, t.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 30)))
        t2 = self.font_small.render("Press P to Resume", True, GREEN)
        surf.blit(t2, t2.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 30)))

    def draw_gameover(self, surf):
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 190))
        surf.blit(overlay, (0, 0))
        t = self.font_big.render("GAME OVER", True, RED)
        surf.blit(t, t.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 80)))

        score_t = self.font_med.render(f"Score: {int(self.score)}", True, WHITE)
        surf.blit(score_t, score_t.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 20)))

        hs_t = self.font_small.render(f"High Score: {self.high_score}", True, YELLOW)
        surf.blit(hs_t, hs_t.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 20)))

        prompt = self.font_small.render("Press ENTER to Restart", True, GREEN)
        surf.blit(prompt, prompt.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 70)))

    # -------------------------------------------------------------
    def run(self):
        running = True
        while running:
            dt = self.clock.tick(FPS) / 1000.0
            dt = min(dt, 0.05)

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        running = False
                    elif self.state == self.STATE_PAUSED and event.key == pygame.K_p:
                        self.state = self.STATE_PLAYING
                    elif self.state == self.STATE_GAMEOVER and event.key in (pygame.K_RETURN, pygame.K_SPACE):
                        self.reset()
                        self.state = self.STATE_PLAYING

                if self.state == self.STATE_MENU:
                    self.handle_input_menu(event)
                elif self.state == self.STATE_PLAYING:
                    self.handle_input_playing(event)

            if self.state == self.STATE_PLAYING:
                keys = pygame.key.get_pressed()
                boost_held = keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT] or keys[pygame.K_UP]
                self.update_playing(dt, boost_held)

            # ---------------- DRAW ----------------
            if self.state == self.STATE_MENU:
                self.draw_menu(self.screen)
            else:
                self.road.draw(self.screen, self.stage_idx)
                for p in self.powerups:
                    p.draw(self.screen, self.font_tiny)
                for o in self.obstacles:
                    o.draw(self.screen)
                self.player.draw(self.screen)
                self.draw_particles(self.screen)
                self.draw_floating_texts(self.screen)
                self.draw_hud(self.screen)

                if self.state == self.STATE_PAUSED:
                    self.draw_pause(self.screen)
                elif self.state == self.STATE_GAMEOVER:
                    self.draw_gameover(self.screen)

            pygame.display.flip()

        pygame.quit()
        sys.exit()


if __name__ == "__main__":
    Game().run()