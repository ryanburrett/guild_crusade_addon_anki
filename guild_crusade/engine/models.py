"""Data models and configuration validation for Guild Crusade."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Optional

VALID_CORNERS = ("bottom_right", "bottom_left", "top_right", "top_left")
VALID_EDGES = ("top", "bottom")
RATING_NAMES = ("again", "hard", "good", "easy")

DEFAULT_CONFIG: dict[str, Any] = {
    "enabled": True,
    "cards_per_turn": 50,
    "dynamic_stride": False,
    "use_subdeck_region_names": False,
    "show_flow_bar": True,
    "flow_bar_edge": "top",
    "hud_corner": "bottom_right",
    "margin_x": 24,
    "margin_y": 72,
    "hotkey": "Ctrl+Shift+G",
    "comet_enabled": True,
    "comet_min_cooldown": 90,
    "comet_max_rate_pct": 1.0,
    "comet_duration_ms": 1600,
}


@dataclass(frozen=True)
class AddonConfig:
    enabled: bool = True
    cards_per_turn: int = 50
    dynamic_stride: bool = False
    use_subdeck_region_names: bool = False
    show_flow_bar: bool = True
    flow_bar_edge: str = "top"
    hud_corner: str = "bottom_right"
    margin_x: int = 24
    margin_y: int = 72
    hotkey: str = "Ctrl+Shift+G"
    comet_enabled: bool = True
    comet_min_cooldown: int = 90
    comet_max_rate_pct: float = 1.0
    comet_duration_ms: int = 1600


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

    return AddonConfig(
        enabled=_bool("enabled"),
        cards_per_turn=_clamp_int(data.get("cards_per_turn"), 50, 10, 300),
        dynamic_stride=_bool("dynamic_stride"),
        use_subdeck_region_names=_bool("use_subdeck_region_names"),
        show_flow_bar=_bool("show_flow_bar"),
        flow_bar_edge=flow_bar_edge,
        hud_corner=hud_corner,
        margin_x=_clamp_int(data.get("margin_x"), 24, 0, 400),
        margin_y=_clamp_int(data.get("margin_y"), 72, 0, 400),
        hotkey=hotkey,
        comet_enabled=_bool("comet_enabled"),
        comet_min_cooldown=_clamp_int(data.get("comet_min_cooldown"), 90, 30, 300),
        comet_max_rate_pct=_clamp_float(data.get("comet_max_rate_pct"), 1.0, 0.1, 1.0),
        comet_duration_ms=_clamp_int(data.get("comet_duration_ms"), 1600, 600, 4000),
    )


@dataclass(frozen=True)
class PreAnswerSnapshot:
    """Immutable read-only snapshot captured when a card's question is shown."""

    card_id: int
    note_id: int = 0
    deck_id: int = 0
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
    """Deck-calibrated statistical thresholds for <= 1% Comet Encounters."""

    nemesis_min_difficulty: float = 8.7
    nemesis_min_lapses: int = 5
    titan_min_overdue_days: int = 90
    relic_min_ivl_days: int = 730
    top_due_subdecks: tuple[str, ...] = ()


@dataclass(frozen=True)
class LegacyStats:
    """Read-only summary of historical revlog activity for Ancient Foundation."""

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
    archetype: str  # "dread_nemesis" | "timeworn_titan" | "ancient_relic"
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
    col: int
    row: int
    kind: str  # "start" | "outpost" | "skirmish" | "shrine" | "convoy" | "boss"
    title: str
    next_ids: list[str] = field(default_factory=list)
    cleared: bool = False
    boss_hp: int = 0
    boss_max_hp: int = 0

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
        )


@dataclass
class RegionMap:
    region_index: int  # 0..4 within a Continent
    name: str
    biome_id: str
    boss_name: str
    nodes: dict[str, MapNode] = field(default_factory=dict)
    current_node_id: str = "n_0_0"
    completed: bool = False
    turns_spent: int = 0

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
            current_node_id=str(data.get("current_node_id", "n_0_0")),
            completed=bool(data.get("completed", False)),
            turns_spent=int(data.get("turns_spent", 0)),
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
    expedition_relics: list[str] = field(default_factory=list)
    active_boons: dict[str, int] = field(default_factory=dict)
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
            "expedition_relics": list(self.expedition_relics),
            "active_boons": dict(self.active_boons),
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
            expedition_relics=list(data.get("expedition_relics", [])),
            active_boons={str(k): int(v) for k, v in data.get("active_boons", {}).items()},
            cards_in_continent=int(data.get("cards_in_continent", 0)),
            overdue_in_continent=int(data.get("overdue_in_continent", 0)),
            turns_in_continent=int(data.get("turns_in_continent", 0)),
        )


@dataclass
class CitadelState:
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
    discovered_relics: list[str] = field(default_factory=list)
    forged_relic_levels: dict[str, int] = field(default_factory=dict)
    wonders_progress: dict[str, int] = field(default_factory=dict)
    completed_wonders: list[str] = field(default_factory=list)
    legacy_imported: bool = False
    legacy_reviews: int = 0
    legacy_foundation_tier: int = 0
    legacy_foundation_title: str = "Initiate"

    def to_dict(self) -> dict[str, Any]:
        return {
            "districts": dict(self.districts),
            "unlocked_classes": list(self.unlocked_classes),
            "active_party": list(self.active_party),
            "class_ranks": dict(self.class_ranks),
            "discovered_relics": list(self.discovered_relics),
            "forged_relic_levels": dict(self.forged_relic_levels),
            "wonders_progress": dict(self.wonders_progress),
            "completed_wonders": list(self.completed_wonders),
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
        return cls(
            districts=districts,
            unlocked_classes=list(data.get("unlocked_classes", base.unlocked_classes)),
            active_party=list(data.get("active_party", base.active_party)),
            class_ranks={str(k): max(1, int(v)) for k, v in data.get("class_ranks", base.class_ranks).items()},
            discovered_relics=list(data.get("discovered_relics", [])),
            forged_relic_levels={
                str(k): int(v) for k, v in data.get("forged_relic_levels", {}).items()
            },
            wonders_progress={str(k): int(v) for k, v in data.get("wonders_progress", {}).items()},
            completed_wonders=list(data.get("completed_wonders", [])),
            legacy_imported=bool(data.get("legacy_imported", False)),
            legacy_reviews=int(data.get("legacy_reviews", 0)),
            legacy_foundation_tier=int(data.get("legacy_foundation_tier", 0)),
            legacy_foundation_title=str(data.get("legacy_foundation_title", "Initiate")),
        )


@dataclass
class CampaignState:
    schema_version: int = 1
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
    cards_since_last_comet: int = 999
    total_comets_triggered: int = 0
    free_shop_rerolls: int = 0
    active_node_offer: Optional[dict[str, Any]] = None
    continent: Optional[ContinentState] = None
    citadel: CitadelState = field(default_factory=CitadelState)
    monuments: list[ContinentMonument] = field(default_factory=list)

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
            "cards_since_last_comet": self.cards_since_last_comet,
            "total_comets_triggered": self.total_comets_triggered,
            "free_shop_rerolls": self.free_shop_rerolls,
            "active_node_offer": self.active_node_offer,
            "continent": self.continent.to_dict() if self.continent is not None else None,
            "citadel": self.citadel.to_dict(),
            "monuments": [m.to_dict() for m in self.monuments],
        }

    @classmethod
    def from_dict(cls, data: Optional[Mapping[str, Any]]) -> "CampaignState":
        if not isinstance(data, Mapping):
            return cls()
        raw_cont = data.get("continent")
        return cls(
            schema_version=int(data.get("schema_version", 1)),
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
            cards_since_last_comet=int(data.get("cards_since_last_comet", 999)),
            total_comets_triggered=int(data.get("total_comets_triggered", 0)),
            free_shop_rerolls=int(data.get("free_shop_rerolls", 0)),
            active_node_offer=data.get("active_node_offer"),
            continent=ContinentState.from_dict(raw_cont) if isinstance(raw_cont, Mapping) else None,
            citadel=CitadelState.from_dict(data.get("citadel")),
            monuments=[ContinentMonument.from_dict(m) for m in data.get("monuments", [])],
        )
