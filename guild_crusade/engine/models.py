"""Data models and configuration validation for Guild Crusade."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Optional

VALID_CORNERS = ("bottom_right", "bottom_left", "top_right", "top_left")
VALID_EDGES = ("top", "bottom")
RATING_NAMES = ("again", "hard", "good", "easy")

DEFAULT_CONFIG: dict[str, Any] = {
    "enabled": True,
    "debug_mode": False,
    "cards_per_turn": 50,
    "dynamic_stride": False,
    "use_subdeck_region_names": False,
    "show_flow_bar": True,
    "flow_bar_edge": "top",
    "hud_corner": "bottom_right",
    "margin_x": 24,
    "margin_y": 72,
    "turn_box_rel_x": None,
    "turn_box_rel_y": None,
    "hotkey": "Ctrl+Shift+G",
    "comet_enabled": True,
    "comet_min_cooldown": 90,
    "comet_max_rate_pct": 1.0,
    "comet_duration_ms": 1600,
    "battle_speed": 1.0,
}


@dataclass(frozen=True)
class AddonConfig:
    enabled: bool = True
    debug_mode: bool = False
    cards_per_turn: int = 50
    dynamic_stride: bool = False
    use_subdeck_region_names: bool = False
    show_flow_bar: bool = True
    flow_bar_edge: str = "top"
    hud_corner: str = "bottom_right"
    margin_x: int = 24
    margin_y: int = 72
    turn_box_rel_x: Optional[float] = None
    turn_box_rel_y: Optional[float] = None
    hotkey: str = "Ctrl+Shift+G"
    comet_enabled: bool = True
    comet_min_cooldown: int = 90
    comet_max_rate_pct: float = 1.0
    comet_duration_ms: int = 1600
    battle_speed: float = 1.0


def _clamp_int(value: Any, default: int, minimum: int, maximum: int) -> int:
    try:
        if isinstance(value, bool):
            return default
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, parsed))


def _clamp_float(value: Any, default: float, minimum: float, maximum: float) -> float:
    try:
        if isinstance(value, bool):
            return default
        parsed = float(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, parsed))


def _optional_unit_float(value: Any) -> Optional[float]:
    if value is None or isinstance(value, bool):
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return max(0.0, min(1.0, parsed))


def normalize_config(raw: Optional[Mapping[str, Any]]) -> AddonConfig:
    data = raw if isinstance(raw, Mapping) else {}

    def _bool(key: str) -> bool:
        val = data.get(key, DEFAULT_CONFIG[key])
        return val if isinstance(val, bool) else bool(DEFAULT_CONFIG[key])

    edge_raw = data.get("flow_bar_edge", DEFAULT_CONFIG["flow_bar_edge"])
    flow_bar_edge = edge_raw if isinstance(edge_raw, str) and edge_raw in VALID_EDGES else "top"

    corner_raw = data.get("hud_corner", DEFAULT_CONFIG["hud_corner"])
    hud_corner = (
        corner_raw if isinstance(corner_raw, str) and corner_raw in VALID_CORNERS else "bottom_right"
    )

    hotkey_raw = data.get("hotkey", DEFAULT_CONFIG["hotkey"])
    hotkey = hotkey_raw.strip() if isinstance(hotkey_raw, str) and hotkey_raw.strip() else "Ctrl+Shift+G"

    raw_speed = _clamp_float(data.get("battle_speed"), 1.0, 1.0, 4.0)
    battle_speed = 4.0 if raw_speed >= 3.0 else (2.0 if raw_speed >= 1.5 else 1.0)

    return AddonConfig(
        enabled=_bool("enabled"),
        debug_mode=_bool("debug_mode"),
        cards_per_turn=_clamp_int(data.get("cards_per_turn"), 50, 10, 300),
        dynamic_stride=_bool("dynamic_stride"),
        use_subdeck_region_names=_bool("use_subdeck_region_names"),
        show_flow_bar=_bool("show_flow_bar"),
        flow_bar_edge=flow_bar_edge,
        hud_corner=hud_corner,
        margin_x=_clamp_int(data.get("margin_x"), 24, 0, 400),
        margin_y=_clamp_int(data.get("margin_y"), 72, 0, 400),
        turn_box_rel_x=_optional_unit_float(data.get("turn_box_rel_x")),
        turn_box_rel_y=_optional_unit_float(data.get("turn_box_rel_y")),
        hotkey=hotkey,
        comet_enabled=_bool("comet_enabled"),
        comet_min_cooldown=_clamp_int(data.get("comet_min_cooldown"), 90, 30, 300),
        comet_max_rate_pct=_clamp_float(data.get("comet_max_rate_pct"), 1.0, 0.1, 1.0),
        comet_duration_ms=_clamp_int(data.get("comet_duration_ms"), 1600, 600, 4000),
        battle_speed=battle_speed,
    )


@dataclass(frozen=True)
class DeckSummary:
    deck_id: int
    name: str
    card_count: int = 0
    overdue_count: int = 0
    review_count: int = 0


@dataclass
class DeckProfile:
    selected_deck_ids: list[int] = field(default_factory=list)
    selected_deck_names: list[str] = field(default_factory=list)
    restrict_live_tracking: bool = False
    total_historical_reviews: int = 0
    overdue_backlog_count: int = 0
    mean_fsrs_difficulty: float = 5.0
    p90_fsrs_difficulty: float = 7.8
    p99_fsrs_difficulty: float = 8.8
    median_stability_days: float = 30.0
    has_history: bool = False
    has_fsrs_data: bool = False
    auto_recalibrated_at_200: bool = False
    world_archetype: str = "uncharted_frontier"
    world_archetype_title: str = "Uncharted Frontier"
    world_archetype_summary: str = (
        "Neutral frontier baseline — automatically calibrates to your deck's FSRS profile after 200 reviews."
    )
    boss_intensity_mult: float = 1.0
    difficulty_yield_mult: float = 1.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "selected_deck_ids": list(self.selected_deck_ids),
            "selected_deck_names": list(self.selected_deck_names),
            "restrict_live_tracking": self.restrict_live_tracking,
            "total_historical_reviews": self.total_historical_reviews,
            "overdue_backlog_count": self.overdue_backlog_count,
            "mean_fsrs_difficulty": round(self.mean_fsrs_difficulty, 3),
            "p90_fsrs_difficulty": round(self.p90_fsrs_difficulty, 3),
            "p99_fsrs_difficulty": round(self.p99_fsrs_difficulty, 3),
            "median_stability_days": round(self.median_stability_days, 2),
            "has_history": self.has_history,
            "has_fsrs_data": self.has_fsrs_data,
            "auto_recalibrated_at_200": self.auto_recalibrated_at_200,
            "world_archetype": self.world_archetype,
            "world_archetype_title": self.world_archetype_title,
            "world_archetype_summary": self.world_archetype_summary,
            "boss_intensity_mult": round(self.boss_intensity_mult, 3),
            "difficulty_yield_mult": round(self.difficulty_yield_mult, 3),
        }

    @classmethod
    def from_dict(cls, data: Optional[Mapping[str, Any]]) -> "DeckProfile":
        if not isinstance(data, Mapping):
            return cls()
        return cls(
            selected_deck_ids=[int(x) for x in data.get("selected_deck_ids", [])],
            selected_deck_names=[str(x) for x in data.get("selected_deck_names", [])],
            restrict_live_tracking=bool(data.get("restrict_live_tracking", False)),
            total_historical_reviews=int(data.get("total_historical_reviews", 0)),
            overdue_backlog_count=int(data.get("overdue_backlog_count", 0)),
            mean_fsrs_difficulty=float(data.get("mean_fsrs_difficulty", 5.0)),
            p90_fsrs_difficulty=float(data.get("p90_fsrs_difficulty", 7.8)),
            p99_fsrs_difficulty=float(data.get("p99_fsrs_difficulty", 8.8)),
            median_stability_days=float(data.get("median_stability_days", 30.0)),
            has_history=bool(data.get("has_history", False)),
            has_fsrs_data=bool(data.get("has_fsrs_data", False)),
            auto_recalibrated_at_200=bool(data.get("auto_recalibrated_at_200", False)),
            world_archetype=str(data.get("world_archetype", "uncharted_frontier")),
            world_archetype_title=str(data.get("world_archetype_title", "Uncharted Frontier")),
            world_archetype_summary=str(data.get("world_archetype_summary", "")),
            boss_intensity_mult=float(data.get("boss_intensity_mult", 1.0)),
            difficulty_yield_mult=float(data.get("difficulty_yield_mult", 1.0)),
        )


@dataclass(frozen=True)
class PreAnswerSnapshot:
    card_id: int
    note_id: int = 0
    deck_id: int = 0
    home_deck_id: int = 0
    deck_name: str = ""
    queue: int = 2
    due: int = 0
    ivl: int = 0
    lapses: int = 0
    reps: int = 0
    factor: int = 2500
    fsrs_difficulty: Optional[float] = None
    fsrs_stability: Optional[float] = None
    overdue_days: int = 0
    shown_at_monotonic: float = 0.0


@dataclass(frozen=True)
class CollectionCalibration:
    nemesis_min_difficulty: float = 8.7
    nemesis_min_lapses: int = 5
    titan_min_overdue_days: int = 90
    relic_min_ivl_days: int = 730
    top_due_subdecks: tuple[str, ...] = ()


@dataclass(frozen=True)
class LegacyStats:
    total_reviews: int = 0
    first_review_ms: int = 0
    total_time_ms: int = 0


@dataclass
class ResourceBundle:
    gold: float = 0.0
    grit: float = 0.0
    insight: float = 0.0
    salvage: float = 0.0

    def add(self, other: "ResourceBundle") -> None:
        self.gold += other.gold
        self.grit += other.grit
        self.insight += other.insight
        self.salvage += other.salvage

    def can_afford(self, cost: "ResourceBundle") -> bool:
        return (
            self.gold + 1e-6 >= cost.gold
            and self.grit + 1e-6 >= cost.grit
            and self.insight + 1e-6 >= cost.insight
            and self.salvage + 1e-6 >= cost.salvage
        )

    def spend(self, cost: "ResourceBundle") -> bool:
        if not self.can_afford(cost):
            return False
        self.gold = max(0.0, self.gold - cost.gold)
        self.grit = max(0.0, self.grit - cost.grit)
        self.insight = max(0.0, self.insight - cost.insight)
        self.salvage = max(0.0, self.salvage - cost.salvage)
        return True

    def to_dict(self) -> dict[str, float]:
        return {
            "gold": round(self.gold, 2),
            "grit": round(self.grit, 2),
            "insight": round(self.insight, 2),
            "salvage": round(self.salvage, 2),
        }

    @classmethod
    def from_dict(cls, data: Optional[Mapping[str, Any]]) -> "ResourceBundle":
        if not isinstance(data, Mapping):
            return cls()
        return cls(
            gold=float(data.get("gold", 0.0)),
            grit=float(data.get("grit", 0.0)),
            insight=float(data.get("insight", 0.0)),
            salvage=float(data.get("salvage", 0.0)),
        )


@dataclass
class FlowState:
    value: float = 0.0
    last_answer_ts: float = 0.0
    peak_session_flow: float = 0.0

    def to_dict(self) -> dict[str, float]:
        return {
            "value": round(self.value, 3),
            "last_answer_ts": self.last_answer_ts,
            "peak_session_flow": round(self.peak_session_flow, 3),
        }

    @classmethod
    def from_dict(cls, data: Optional[Mapping[str, Any]]) -> "FlowState":
        if not isinstance(data, Mapping):
            return cls()
        return cls(
            value=max(0.0, min(100.0, float(data.get("value", 0.0)))),
            last_answer_ts=float(data.get("last_answer_ts", 0.0)),
            peak_session_flow=max(0.0, min(100.0, float(data.get("peak_session_flow", 0.0)))),
        )


@dataclass(frozen=True)
class CometEncounter:
    archetype: str
    card_id: int
    title: str
    subtitle: str
    encounter_count: int
    days_since_last: Optional[int]
    bonus_salvage: float
    bonus_insight: float
    accent_hex: str


@dataclass
class TurnLedger:
    cards_reviewed: int = 0
    again_count: int = 0
    hard_count: int = 0
    good_count: int = 0
    easy_count: int = 0
    overdue_cards: int = 0
    total_overdue_days: int = 0
    difficulty_sum: float = 0.0
    flow_sum: float = 0.0
    resources: ResourceBundle = field(default_factory=ResourceBundle)
    comet_titles: list[str] = field(default_factory=list)

    @property
    def avg_difficulty(self) -> float:
        return self.difficulty_sum / self.cards_reviewed if self.cards_reviewed > 0 else 5.0

    @property
    def avg_flow(self) -> float:
        return self.flow_sum / self.cards_reviewed if self.cards_reviewed > 0 else 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "cards_reviewed": self.cards_reviewed,
            "again_count": self.again_count,
            "hard_count": self.hard_count,
            "good_count": self.good_count,
            "easy_count": self.easy_count,
            "overdue_cards": self.overdue_cards,
            "total_overdue_days": self.total_overdue_days,
            "difficulty_sum": round(self.difficulty_sum, 3),
            "flow_sum": round(self.flow_sum, 3),
            "resources": self.resources.to_dict(),
            "comet_titles": list(self.comet_titles),
        }

    @classmethod
    def from_dict(cls, data: Optional[Mapping[str, Any]]) -> "TurnLedger":
        if not isinstance(data, Mapping):
            return cls()
        return cls(
            cards_reviewed=int(data.get("cards_reviewed", 0)),
            again_count=int(data.get("again_count", 0)),
            hard_count=int(data.get("hard_count", 0)),
            good_count=int(data.get("good_count", 0)),
            easy_count=int(data.get("easy_count", 0)),
            overdue_cards=int(data.get("overdue_cards", 0)),
            total_overdue_days=int(data.get("total_overdue_days", 0)),
            difficulty_sum=float(data.get("difficulty_sum", 0.0)),
            flow_sum=float(data.get("flow_sum", 0.0)),
            resources=ResourceBundle.from_dict(data.get("resources")),
            comet_titles=list(data.get("comet_titles", [])),
        )


@dataclass
class MapNode:
    node_id: str
    col: int  # 0 (Start/bottom) .. 9 (Boss/top)
    row: int  # 0..2 lane across width
    kind: str  # "start" | "outpost" | "skirmish" | "shrine" | "convoy" | "boss"
    title: str
    next_ids: list[str] = field(default_factory=list)
    cleared: bool = False
    boss_hp: int = 0
    boss_max_hp: int = 0
    boss_attack: int = 0
    encounter_style: str = ""  # "pack" | "swarm" | "duo" for skirmishes
    enemy_count: int = 0
    shrine_event_id: str = ""  # Pre-assigned SHRINE_EVENTS event_id for shrine nodes

    def to_dict(self) -> dict[str, Any]:
        return {
            "node_id": self.node_id,
            "col": self.col,
            "row": self.row,
            "kind": self.kind,
            "title": self.title,
            "next_ids": list(self.next_ids),
            "cleared": self.cleared,
            "boss_hp": self.boss_hp,
            "boss_max_hp": self.boss_max_hp,
            "boss_attack": self.boss_attack,
            "encounter_style": self.encounter_style,
            "enemy_count": self.enemy_count,
            "shrine_event_id": self.shrine_event_id,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "MapNode":
        return cls(
            node_id=str(data["node_id"]),
            col=int(data["col"]),
            row=int(data["row"]),
            kind=str(data["kind"]),
            title=str(data["title"]),
            next_ids=list(data.get("next_ids", [])),
            cleared=bool(data.get("cleared", False)),
            boss_hp=int(data.get("boss_hp", 0)),
            boss_max_hp=int(data.get("boss_max_hp", 0)),
            boss_attack=int(data.get("boss_attack", 0)),
            encounter_style=str(data.get("encounter_style", "")),
            enemy_count=int(data.get("enemy_count", 0)),
            shrine_event_id=str(data.get("shrine_event_id", "")),
        )


@dataclass
class RegionMap:
    region_index: int
    name: str
    biome_id: str
    boss_name: str
    nodes: dict[str, MapNode] = field(default_factory=dict)
    current_node_id: str = "n_0_1"
    completed: bool = False
    turns_spent: int = 0
    reset_count: int = 0
    boss_encounter_type: str = "solo"  # "solo" | "escorts" | "twins"

    def to_dict(self) -> dict[str, Any]:
        return {
            "region_index": self.region_index,
            "name": self.name,
            "biome_id": self.biome_id,
            "boss_name": self.boss_name,
            "nodes": {nid: node.to_dict() for nid, node in self.nodes.items()},
            "current_node_id": self.current_node_id,
            "completed": self.completed,
            "turns_spent": self.turns_spent,
            "reset_count": self.reset_count,
            "boss_encounter_type": self.boss_encounter_type,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "RegionMap":
        raw_nodes = data.get("nodes", {})
        nodes = {nid: MapNode.from_dict(nd) for nid, nd in raw_nodes.items()}
        return cls(
            region_index=int(data.get("region_index", 0)),
            name=str(data.get("name", "Frontier")),
            biome_id=str(data.get("biome_id", "ashen_steppe")),
            boss_name=str(data.get("boss_name", "Warden")),
            nodes=nodes,
            current_node_id=str(data.get("current_node_id", "n_0_1")),
            completed=bool(data.get("completed", False)),
            turns_spent=int(data.get("turns_spent", 0)),
            reset_count=int(data.get("reset_count", 0)),
            boss_encounter_type=str(data.get("boss_encounter_type", "solo")),
        )


@dataclass
class ContinentMonument:
    continent_number: int
    continent_name: str
    monument_name: str
    passive_summary: str
    completed_ts: float
    cards_reviewed: int
    overdue_cleared: int
    turns_taken: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "continent_number": self.continent_number,
            "continent_name": self.continent_name,
            "monument_name": self.monument_name,
            "passive_summary": self.passive_summary,
            "completed_ts": self.completed_ts,
            "cards_reviewed": self.cards_reviewed,
            "overdue_cleared": self.overdue_cleared,
            "turns_taken": self.turns_taken,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ContinentMonument":
        return cls(
            continent_number=int(data["continent_number"]),
            continent_name=str(data["continent_name"]),
            monument_name=str(data["monument_name"]),
            passive_summary=str(data["passive_summary"]),
            completed_ts=float(data.get("completed_ts", 0.0)),
            cards_reviewed=int(data.get("cards_reviewed", 0)),
            overdue_cleared=int(data.get("overdue_cleared", 0)),
            turns_taken=int(data.get("turns_taken", 0)),
        )


@dataclass
class ContinentState:
    number: int
    name: str
    seed: int
    ascension: int
    region_index: int
    total_regions: int
    region: RegionMap
    hero_hp: dict[str, int] = field(default_factory=dict)
    party_hp: int = 100
    party_max_hp: int = 100
    difficulty_scale: float = 1.0
    difficulty_eval_note: str = ""
    resets_in_continent: int = 0
    expedition_relics: list[str] = field(default_factory=list)
    active_boons: dict[str, int] = field(default_factory=dict)
    active_tonics: list[str] = field(default_factory=list)
    active_region_blessings: list[str] = field(default_factory=list)
    temp_relic_polish: dict[str, int] = field(default_factory=dict)
    wheel_banishes: int = 0
    cards_in_continent: int = 0
    overdue_in_continent: int = 0
    turns_in_continent: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "number": self.number,
            "name": self.name,
            "seed": self.seed,
            "ascension": self.ascension,
            "region_index": self.region_index,
            "total_regions": self.total_regions,
            "region": self.region.to_dict(),
            "hero_hp": {str(k): int(v) for k, v in self.hero_hp.items()},
            "party_hp": self.party_hp,
            "party_max_hp": self.party_max_hp,
            "difficulty_scale": round(self.difficulty_scale, 3),
            "difficulty_eval_note": self.difficulty_eval_note,
            "resets_in_continent": self.resets_in_continent,
            "expedition_relics": list(self.expedition_relics),
            "active_boons": dict(self.active_boons),
            "active_tonics": list(self.active_tonics),
            "active_region_blessings": list(self.active_region_blessings),
            "temp_relic_polish": {str(k): int(v) for k, v in self.temp_relic_polish.items() if int(v) > 0},
            "wheel_banishes": max(0, int(self.wheel_banishes)),
            "cards_in_continent": self.cards_in_continent,
            "overdue_in_continent": self.overdue_in_continent,
            "turns_in_continent": self.turns_in_continent,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ContinentState":
        return cls(
            number=int(data.get("number", 1)),
            name=str(data.get("name", "The Shattered Frontier")),
            seed=int(data.get("seed", 101)),
            ascension=int(data.get("ascension", 0)),
            region_index=int(data.get("region_index", 0)),
            total_regions=int(data.get("total_regions", 5)),
            region=RegionMap.from_dict(data["region"]),
            hero_hp={str(k): max(0, int(v)) for k, v in data.get("hero_hp", {}).items()},
            party_hp=max(0, int(data.get("party_hp", 100))),
            party_max_hp=max(50, int(data.get("party_max_hp", 100))),
            difficulty_scale=max(0.6, float(data.get("difficulty_scale", 1.0))),
            difficulty_eval_note=str(data.get("difficulty_eval_note", "")),
            resets_in_continent=int(data.get("resets_in_continent", 0)),
            expedition_relics=list(data.get("expedition_relics", [])),
            active_boons={str(k): int(v) for k, v in data.get("active_boons", {}).items()},
            active_tonics=[str(x) for x in data.get("active_tonics", [])],
            active_region_blessings=[str(x) for x in data.get("active_region_blessings", [])],
            temp_relic_polish={
                str(k): max(0, int(v)) for k, v in data.get("temp_relic_polish", {}).items() if int(v) > 0
            },
            wheel_banishes=max(0, int(data.get("wheel_banishes", 0))),
            cards_in_continent=int(data.get("cards_in_continent", 0)),
            overdue_in_continent=int(data.get("overdue_in_continent", 0)),
            turns_in_continent=int(data.get("turns_in_continent", 0)),
        )


@dataclass
class CitadelState:
    guild_name: str = "The Wayfarer's Guild"
    setup_completed: bool = False
    deck_profile: DeckProfile = field(default_factory=DeckProfile)
    districts: dict[str, int] = field(
        default_factory=lambda: {
            "hall_of_heroes": 1,
            "observatory": 1,
            "relic_forge": 1,
            "guildhall": 1,
            "wayfarer_market": 1,
            "chronicle_vault": 1,
        }
    )
    unlocked_classes: list[str] = field(
        default_factory=lambda: ["vanguard", "archivist", "cartographer"]
    )
    active_party: list[str] = field(
        default_factory=lambda: ["vanguard", "archivist", "cartographer"]
    )
    class_ranks: dict[str, int] = field(
        default_factory=lambda: {
            "vanguard": 1,
            "archivist": 1,
            "cartographer": 1,
        }
    )
    # Ultra-rare permanent world finds (~1 every ~2-3 Continents): 1 Mythic Weapon + 1 Skill Awakening per Hero
    unlocked_weapons: list[str] = field(default_factory=list)  # class_ids whose Mythic Weapon was found
    awakened_skills: list[str] = field(default_factory=list)   # class_ids whose Evolved Skill was unlocked
    heirloom_pity: int = 0  # Legacy counter mirrored from pity_tracks["ultra_mythic"] for save compatibility
    pity_tracks: dict[str, float] = field(default_factory=dict)  # Modular background pity counters across loot tables
    discovered_relics: list[str] = field(default_factory=list)
    forged_relic_levels: dict[str, int] = field(default_factory=dict)
    wonders_progress: dict[str, int] = field(default_factory=dict)
    completed_wonders: list[str] = field(default_factory=list)
    eternal_spire_tier: int = 0
    legacy_imported: bool = False
    legacy_reviews: int = 0
    legacy_foundation_tier: int = 0
    legacy_foundation_title: str = "Fresh Expeditionary"

    def to_dict(self) -> dict[str, Any]:
        return {
            "guild_name": self.guild_name,
            "setup_completed": self.setup_completed,
            "deck_profile": self.deck_profile.to_dict(),
            "districts": dict(self.districts),
            "unlocked_classes": list(self.unlocked_classes),
            "active_party": list(self.active_party),
            "class_ranks": dict(self.class_ranks),
            "unlocked_weapons": list(self.unlocked_weapons),
            "awakened_skills": list(self.awakened_skills),
            "heirloom_pity": self.heirloom_pity,
            "pity_tracks": {str(k): round(float(v), 3) for k, v in self.pity_tracks.items()},
            "discovered_relics": list(self.discovered_relics),
            "forged_relic_levels": dict(self.forged_relic_levels),
            "wonders_progress": dict(self.wonders_progress),
            "completed_wonders": list(self.completed_wonders),
            "eternal_spire_tier": self.eternal_spire_tier,
            "legacy_imported": self.legacy_imported,
            "legacy_reviews": self.legacy_reviews,
            "legacy_foundation_tier": self.legacy_foundation_tier,
            "legacy_foundation_title": self.legacy_foundation_title,
        }

    @classmethod
    def from_dict(cls, data: Optional[Mapping[str, Any]]) -> "CitadelState":
        if not isinstance(data, Mapping):
            return cls()
        base = cls()
        districts = dict(base.districts)
        for k, v in data.get("districts", {}).items():
            districts[str(k)] = max(1, int(v))
        raw_pity_tracks = data.get("pity_tracks")
        pity_tracks: dict[str, float] = {}
        if isinstance(raw_pity_tracks, Mapping):
            for k, v in raw_pity_tracks.items():
                try:
                    pity_tracks[str(k)] = max(0.0, float(v))
                except (TypeError, ValueError):
                    continue
        legacy_hp = max(0, int(data.get("heirloom_pity", 0)))
        if "ultra_mythic" not in pity_tracks and legacy_hp > 0:
            # Seamless migration from legacy 0..18 scale to unified 0..100 ultra_mythic pity scale
            pity_tracks["ultra_mythic"] = round(min(100.0, legacy_hp * (100.0 / 18.0)), 2)
        return cls(
            guild_name=str(data.get("guild_name", base.guild_name)),
            setup_completed=bool(data.get("setup_completed", False)),
            deck_profile=DeckProfile.from_dict(data.get("deck_profile")),
            districts=districts,
            unlocked_classes=list(data.get("unlocked_classes", base.unlocked_classes)),
            active_party=list(data.get("active_party", base.active_party)),
            class_ranks={
                str(k): max(1, int(v)) for k, v in data.get("class_ranks", base.class_ranks).items()
            },
            unlocked_weapons=list(data.get("unlocked_weapons", [])),
            awakened_skills=list(data.get("awakened_skills", [])),
            heirloom_pity=legacy_hp,
            pity_tracks=pity_tracks,
            discovered_relics=list(data.get("discovered_relics", [])),
            forged_relic_levels={
                str(k): int(v) for k, v in data.get("forged_relic_levels", {}).items()
            },
            wonders_progress={str(k): int(v) for k, v in data.get("wonders_progress", {}).items()},
            completed_wonders=list(data.get("completed_wonders", [])),
            eternal_spire_tier=max(0, int(data.get("eternal_spire_tier", 0))),
            legacy_imported=bool(data.get("legacy_imported", False)),
            legacy_reviews=int(data.get("legacy_reviews", 0)),
            legacy_foundation_tier=int(data.get("legacy_foundation_tier", 0)),
            legacy_foundation_title=str(data.get("legacy_foundation_title", "Fresh Expeditionary")),
        )


def default_combat_records() -> dict[str, Any]:
    return {
        "highest_crit": 0,
        "highest_crit_hero": "",
        "swarms_cleared": 0,
        "packs_cleared": 0,
        "duos_cleared": 0,
        "boss_wins_solo": 0,
        "boss_wins_escorts": 0,
        "boss_wins_twins": 0,
        "boss_losses": 0,
        "hero_battles": {},
    }


@dataclass
class CampaignState:
    schema_version: int = 3
    resources: ResourceBundle = field(default_factory=ResourceBundle)
    flow: FlowState = field(default_factory=FlowState)
    cards_toward_next_turn: int = 0
    current_turn_target: int = 50
    banked_turns: int = 0
    pending_ledgers: list[TurnLedger] = field(default_factory=list)
    active_ledger: TurnLedger = field(default_factory=TurnLedger)
    total_cards_reviewed: int = 0
    total_overdue_cleared: int = 0
    total_turns_resolved: int = 0
    total_bosses_slain: int = 0
    total_region_resets: int = 0
    cards_since_last_comet: int = 999
    total_comets_triggered: int = 0
    free_shop_rerolls: int = 0
    active_node_offer: Optional[dict[str, Any]] = None
    continent: Optional[ContinentState] = None
    citadel: CitadelState = field(default_factory=CitadelState)
    monuments: list[ContinentMonument] = field(default_factory=list)
    combat_records: dict[str, Any] = field(default_factory=default_combat_records)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "resources": self.resources.to_dict(),
            "flow": self.flow.to_dict(),
            "cards_toward_next_turn": self.cards_toward_next_turn,
            "current_turn_target": self.current_turn_target,
            "banked_turns": self.banked_turns,
            "pending_ledgers": [l.to_dict() for l in self.pending_ledgers],
            "active_ledger": self.active_ledger.to_dict(),
            "total_cards_reviewed": self.total_cards_reviewed,
            "total_overdue_cleared": self.total_overdue_cleared,
            "total_turns_resolved": self.total_turns_resolved,
            "total_bosses_slain": self.total_bosses_slain,
            "total_region_resets": self.total_region_resets,
            "cards_since_last_comet": self.cards_since_last_comet,
            "total_comets_triggered": self.total_comets_triggered,
            "free_shop_rerolls": self.free_shop_rerolls,
            "active_node_offer": self.active_node_offer,
            "continent": self.continent.to_dict() if self.continent is not None else None,
            "citadel": self.citadel.to_dict(),
            "monuments": [m.to_dict() for m in self.monuments],
            "combat_records": dict(self.combat_records),
        }

    @classmethod
    def from_dict(cls, data: Optional[Mapping[str, Any]]) -> "CampaignState":
        if not isinstance(data, Mapping):
            return cls()
        raw_cont = data.get("continent")
        rec = default_combat_records()
        raw_rec = data.get("combat_records")
        if isinstance(raw_rec, Mapping):
            for k in rec:
                if k in raw_rec:
                    rec[k] = dict(raw_rec[k]) if isinstance(raw_rec[k], Mapping) else raw_rec[k]
        return cls(
            schema_version=int(data.get("schema_version", 3)),
            resources=ResourceBundle.from_dict(data.get("resources")),
            flow=FlowState.from_dict(data.get("flow")),
            cards_toward_next_turn=int(data.get("cards_toward_next_turn", 0)),
            current_turn_target=max(10, int(data.get("current_turn_target", 50))),
            banked_turns=max(0, int(data.get("banked_turns", 0))),
            pending_ledgers=[TurnLedger.from_dict(x) for x in data.get("pending_ledgers", [])],
            active_ledger=TurnLedger.from_dict(data.get("active_ledger")),
            total_cards_reviewed=int(data.get("total_cards_reviewed", 0)),
            total_overdue_cleared=int(data.get("total_overdue_cleared", 0)),
            total_turns_resolved=int(data.get("total_turns_resolved", 0)),
            total_bosses_slain=int(data.get("total_bosses_slain", 0)),
            total_region_resets=int(data.get("total_region_resets", 0)),
            cards_since_last_comet=int(data.get("cards_since_last_comet", 999)),
            total_comets_triggered=int(data.get("total_comets_triggered", 0)),
            free_shop_rerolls=int(data.get("free_shop_rerolls", 0)),
            active_node_offer=data.get("active_node_offer"),
            continent=ContinentState.from_dict(raw_cont) if isinstance(raw_cont, Mapping) else None,
            citadel=CitadelState.from_dict(data.get("citadel")),
            monuments=[ContinentMonument.from_dict(m) for m in data.get("monuments", [])],
            combat_records=rec,
        )
