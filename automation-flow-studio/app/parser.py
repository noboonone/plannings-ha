"""Import d'une automatisation Home Assistant (YAML) vers un schéma."""
from __future__ import annotations

import re
from collections import defaultdict

import yaml

from .compiler import (FlowError, dump_yaml, fmt_duration, to_field)


class ParseError(Exception):
    pass


SIMPLE_CONDITIONS = ("state", "numeric_state", "template", "time",
                     "sun", "zone", "trigger")

DURATION_KEYS = {"for", "timeout", "delay", "offset",
                 "after_offset", "before_offset"}


def _slugify(text):
    text = re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")
    return text or "automation"


def _flatten(raw, prefix_kind_key):
    """{'condition': 'state', 'entity_id': 'x'} -> {'kind': 'state', 'entity_id': 'x'}"""
    data = {"kind": raw.get(prefix_kind_key)}
    for key, val in raw.items():
        if key == prefix_kind_key:
            continue
        if key in DURATION_KEYS:
            data[key] = fmt_duration(val)
        else:
            data[key] = to_field(val)
    return data


class Parser:
    def __init__(self):
        self.nodes = []
        self.edges = []
        self._counter = 0
        self._cols = defaultdict(int)

    # ------------------------------------------------------------------
    def add(self, ntype, data, depth, label=None):
        self._counter += 1
        node_id = str(self._counter)
        y = self._cols[depth]
        self._cols[depth] = y + 170
        if label:
            data = {"label": label, **data}
        self.nodes.append({
            "id": node_id,
            "type": ntype,
            "data": data,
            "position": {"x": 60 + depth * 320, "y": 60 + y},
        })
        return node_id

    def link(self, source, port, target):
        if source and target:
            self.edges.append({
                "id": f"e{len(self.edges) + 1}",
                "from": source,
                "from_port": port,
                "to": target,
            })

    # ------------------------------------------------------------------
    def cond_data(self, conditions):
        conditions = conditions or []
        if len(conditions) == 1 and isinstance(conditions[0], dict):
            kind = conditions[0].get("condition")
            if kind in SIMPLE_CONDITIONS:
                return _flatten(conditions[0], "condition")
        return {"kind": "raw", "raw": dump_yaml(conditions)}

    def build_triggers(self, triggers):
        ids = []
        for raw in triggers or []:
            raw = dict(raw)
            platform = raw.pop("platform", None) or raw.pop("trigger", None)
            if isinstance(platform, list):
                platform = platform[0] if platform else "state"
            data = {"kind": platform or "state"}
            for key, val in raw.items():
                if key in DURATION_KEYS:
                    data[key] = fmt_duration(val)
                else:
                    data[key] = to_field(val)
            ids.append(self.add("trigger", data, 0))
        return ids

    def build_sequence(self, items, depth):
        entry = None
        exits = []
        for item in items or []:
            node_id, node_exits = self.build_item(item, depth)
            if node_id is None:
                continue
            if entry is None:
                entry = node_id
            for src, port in exits:
                self.link(src, port, node_id)
            exits = node_exits
        return entry, exits

    # ------------------------------------------------------------------
    def build_item(self, item, depth):
        if isinstance(item, str):
            item = {"action": item}
        if not isinstance(item, dict):
            raise ParseError(f"Élément d'action non reconnu : {item!r}")

        # --- service / action -----------------------------------------
        service = item.get("action", item.get("service"))
        if service is not None:
            services = service if isinstance(service, list) else [service]
            if len(services) == 1:
                data = {"kind": "service", "action": services[0]}
                target = item.get("target") or {}
                for key in ("entity_id", "device_id", "area_id"):
                    if key in target:
                        data[key] = to_field(target[key])
                    elif key in item:
                        data[key] = to_field(item[key])
                if item.get("data"):
                    data["data"] = dump_yaml(item["data"])
                node_id = self.add("action", data, depth)
                return node_id, [(node_id, "out")]

            # plusieurs services -> parallel
            count = len(services)
            node_id = self.add("parallel", {"count": count}, depth)
            exits = []
            for index, svc in enumerate(services):
                data = {"kind": "service", "action": svc}
                target = item.get("target") or {}
                for key in ("entity_id", "device_id", "area_id"):
                    if key in target:
                        data[key] = to_field(target[key])
                if item.get("data"):
                    data["data"] = dump_yaml(item["data"])
                child = self.add("action", data, depth + 1)
                self.link(node_id, f"p{index}", child)
                exits.append((child, "out"))
            return node_id, exits

        # --- delay ----------------------------------------------------
        if "delay" in item:
            node_id = self.add("action",
                               {"kind": "delay", "delay": fmt_duration(item["delay"])},
                               depth)
            return node_id, [(node_id, "out")]

        # --- wait_template --------------------------------------------
        if "wait_template" in item:
            data = {"kind": "wait_template",
                    "wait_template": to_field(item["wait_template"])}
            if "timeout" in item:
                data["timeout"] = fmt_duration(item["timeout"])
            if "continue_on_timeout" in item:
                data["continue_on_timeout"] = bool(item["continue_on_timeout"])
            node_id = self.add("action", data, depth)
            return node_id, [(node_id, "out")]

        # --- wait_for_trigger -----------------------------------------
        if "wait_for_trigger" in item:
            data = {"kind": "wait_for_trigger",
                    "wait_for_trigger": dump_yaml(item["wait_for_trigger"])}
            if "timeout" in item:
                data["timeout"] = fmt_duration(item["timeout"])
            if "continue_on_timeout" in item:
                data["continue_on_timeout"] = bool(item["continue_on_timeout"])
            node_id = self.add("action", data, depth)
            return node_id, [(node_id, "out")]

        # --- variables -------------------------------------------------
        if "variables" in item:
            node_id = self.add("action",
                               {"kind": "variables",
                                "variables": dump_yaml(item["variables"])}, depth)
            return node_id, [(node_id, "out")]

        # --- stop ------------------------------------------------------
        if "stop" in item:
            data = {"kind": "stop", "message": to_field(item.get("stop"))}
            if item.get("error"):
                data["error"] = True
            node_id = self.add("action", data, depth)
            return node_id, []

        # --- if / then / else -----------------------------------------
        if "if" in item:
            conditions = item["if"]
            if not isinstance(conditions, list):
                conditions = [conditions]
            node_id = self.add("condition", self.cond_data(conditions), depth)

            then_entry, then_exits = self.build_sequence(item.get("then") or [], depth + 1)
            self.link(node_id, "true", then_entry)

            exits = list(then_exits)
            if then_entry is None:
                exits.append((node_id, "true"))

            if item.get("else"):
                else_entry, else_exits = self.build_sequence(item["else"], depth + 1)
                self.link(node_id, "false", else_entry)
                exits += list(else_exits)
                if else_entry is None:
                    exits.append((node_id, "false"))
            else:
                exits.append((node_id, "false"))
            return node_id, exits

        # --- choose -----------------------------------------------------
        if "choose" in item:
            branches = item["choose"] or []
            data = {
                "kind": "choose",
                "count": len(branches),
                "branches": [],
            }
            node_id = self.add("choose", data, depth)
            exits = []
            for index, branch in enumerate(branches):
                cond = self.cond_data(branch.get("conditions") or [])
                cond["label"] = f"Branche {index + 1}"
                data["branches"].append(cond)
                entry, branch_exits = self.build_sequence(branch.get("sequence") or [],
                                                          depth + 1)
                self.link(node_id, f"b{index}", entry)
                exits += list(branch_exits)
                if entry is None:
                    exits.append((node_id, f"b{index}"))

            if item.get("default"):
                entry, default_exits = self.build_sequence(item["default"], depth + 1)
                self.link(node_id, "default", entry)
                exits += list(default_exits)
                if entry is None:
                    exits.append((node_id, "default"))
            else:
                exits.append((node_id, "default"))
            return node_id, exits

        # --- parallel ----------------------------------------------------
        if "parallel" in item:
            branches = item["parallel"] or []
            node_id = self.add("parallel", {"count": len(branches)}, depth)
            exits = []
            for index, branch in enumerate(branches):
                entry, branch_exits = self.build_sequence(branch, depth + 1)
                self.link(node_id, f"p{index}", entry)
                exits += list(branch_exits)
                if entry is None:
                    exits.append((node_id, f"p{index}"))
            return node_id, exits

        # --- repeat ------------------------------------------------------
        if "repeat" in item:
            repeat = item["repeat"] or {}
            mode, value = "count", repeat.get("count", 1)
            if "while" in repeat:
                mode, value = "while", dump_yaml(repeat["while"])
            elif "until" in repeat:
                mode, value = "until", dump_yaml(repeat["until"])
            elif "for_each" in repeat:
                mode, value = "for_each", to_field(repeat["for_each"])
            data = {"mode": mode}
            data["count" if mode == "count" else mode] = value
            node_id = self.add("repeat", data, depth)
            entry, _ = self.build_sequence(repeat.get("sequence") or [], depth + 1)
            self.link(node_id, "body", entry)
            return node_id, [(node_id, "out")]

        # --- sequence ----------------------------------------------------
        if "sequence" in item:
            return self.build_sequence(item["sequence"] or [], depth)

        raise ParseError(
            "Bloc d'action non reconnu : " + ", ".join(map(str, item.keys()))
        )

    # ------------------------------------------------------------------
    def build(self, automation):
        triggers = automation.get("triggers", automation.get("trigger")) or []
        conditions = automation.get("conditions", automation.get("condition")) or []
        actions = automation.get("actions", automation.get("action")) or []

        if not isinstance(triggers, list):
            triggers = [triggers]
        if not isinstance(conditions, list):
            conditions = [conditions]

        trigger_ids = self.build_triggers(triggers)

        # Les conditions de tête sont chaînées en nœuds "condition"
        cond_entry = None
        cond_exits = []
        if conditions:
            current = None
            for cond in conditions:
                data = self.cond_data([cond])
                node_id = self.add("condition", data, 1)
                if cond_entry is None:
                    cond_entry = node_id
                if current:
                    self.link(current, "true", node_id)
                current = node_id
                cond_exits.append((node_id, "true"))

        action_entry, _ = self.build_sequence(actions, depth=2)

        for trig in trigger_ids:
            self.link(trig, "out", cond_entry or action_entry)
        if cond_entry and action_entry:
            self.link(cond_exits[-1][0], "true", action_entry)

        modern = "triggers" in automation or "actions" in automation
        name = automation.get("alias") or "Automatisation importée"

        return {
            "id": automation.get("id") or _slugify(name),
            "name": name,
            "description": automation.get("description") or "",
            "mode": automation.get("mode") or "single",
            "max": automation.get("max") or 10,
            "max_exceeded": automation.get("max_exceeded") or "",
            "options": {
                "syntax": "modern" if modern else "legacy",
                "head_conditions": bool(conditions),
            },
            "nodes": self.nodes,
            "edges": self.edges,
        }


def yaml_to_flow(text, index=0):
    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ParseError(f"YAML invalide : {exc}")

    if isinstance(raw, dict) and "automation" in raw:
        raw = raw["automation"]

    count = 1
    if isinstance(raw, list):
        if not raw:
            raise ParseError("Le YAML ne contient aucune automatisation.")
        count = len(raw)
        raw = raw[min(index, count - 1)]

    if not isinstance(raw, dict):
        raise ParseError("Format non reconnu : attendu une automatisation "
                         "(alias / triggers / actions).")

    flow = Parser().build(raw)
    return flow, count
