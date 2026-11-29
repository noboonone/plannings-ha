"""Compilation d'un schéma (JSON) vers une automatisation Home Assistant."""
from __future__ import annotations

import re
from collections import defaultdict

import yaml

UI_KEYS = {"kind", "label", "extra", "branches", "count", "note",
           "collapsed", "position", "x", "y"}

DURATION_KEYS = {"for", "timeout", "delay", "offset",
                 "after_offset", "before_offset"}

LIST_KEYS = {"entity_id", "to", "from", "at", "state", "zone",
             "weekday", "id", "device_id", "area_id", "for_each",
             "event_type", "hours", "minutes", "seconds"}

NUM_KEYS = {"above", "below"}


class FlowError(Exception):
    """Erreur de compilation lisible par l'utilisateur."""


# --------------------------------------------------------------------------
# YAML helpers
# --------------------------------------------------------------------------
class _Dumper(yaml.SafeDumper):
    def ignore_aliases(self, data):          # pas d'ancres/alias
        return True


def _repr_str(dumper, data):
    style = "|" if "\n" in data else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", data, style=style)


_Dumper.add_representer(str, _repr_str)


def dump_yaml(obj) -> str:
    return yaml.dump(obj, Dumper=_Dumper, allow_unicode=True, sort_keys=False,
                     default_flow_style=False, indent=2, width=1000).strip()


def load_yaml(text):
    if text is None:
        return None
    if isinstance(text, (dict, list)):
        return text
    raw = str(text).strip()
    if not raw:
        return None
    try:
        return yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        raise FlowError(f"YAML invalide : {exc}")


# --------------------------------------------------------------------------
# Normalisations
# --------------------------------------------------------------------------
def clean(value):
    """Supprime récursivement les valeurs vides."""
    if isinstance(value, dict):
        out = {}
        for key, val in value.items():
            cval = clean(val)
            if cval is None or cval == "" or cval == [] or cval == {}:
                continue
            out[key] = cval
        return out
    if isinstance(value, list):
        out = []
        for item in value:
            citem = clean(item)
            if citem is None or citem == "":
                continue
            out.append(citem)
        return out
    return value


def as_list(value):
    if value is None or value == "":
        return None
    if isinstance(value, list):
        return value
    text = str(value)
    if "," in text and "{{" not in text:
        parts = [p.strip() for p in text.split(",") if p.strip()]
        return parts if len(parts) > 1 else (parts[0] if parts else None)
    return text


def num(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value
    text = str(value).strip()
    try:
        fval = float(text)
    except ValueError:
        return text
    return int(fval) if fval.is_integer() else fval


def duration(value):
    if value is None or value == "":
        return None
    if isinstance(value, dict):
        return value
    text = str(value).strip()
    if re.fullmatch(r"\d+", text):
        return {"seconds": int(text)}
    return text


def fmt_duration(value):
    if isinstance(value, dict):
        parts = []
        for unit in ("days", "hours", "minutes", "seconds"):
            if unit in value:
                parts.append(f"{value[unit]} {unit}")
        return " ".join(parts) if parts else dump_yaml(value)
    return str(value)


def to_field(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return ", ".join(to_field(v) for v in value)
    return dump_yaml(value)


# --------------------------------------------------------------------------
# Construction des briques HA
# --------------------------------------------------------------------------
def build_trigger(data, syntax="modern"):
    kind = data.get("kind") or "state"
    body = {}
    for key, val in data.items():
        if key in UI_KEYS or val is None or val == "":
            continue
        if key in DURATION_KEYS:
            val = duration(val)
        elif key in LIST_KEYS:
            val = as_list(val)
        elif key in NUM_KEYS:
            val = num(val)
        body[key] = val

    extra = load_yaml(data.get("extra")) or {}
    if isinstance(extra, dict):
        body.update(extra)

    body = clean(body)
    key = "trigger" if syntax == "modern" else "platform"
    return {key: kind, **body}


SIMPLE_CONDITIONS = ("state", "numeric_state", "template", "time",
                     "sun", "zone", "trigger", "not")


def build_condition(data, syntax="modern"):
    kind = data.get("kind") or "state"

    if kind == "raw":
        return load_yaml(data.get("raw"))

    cond = {"condition": kind}

    if kind in ("and", "or", "not"):
        cond["conditions"] = load_yaml(data.get("raw")) or []
        return cond

    for key, val in data.items():
        if key in UI_KEYS or val is None or val == "":
            continue
        if key in DURATION_KEYS:
            val = duration(val)
        elif key in LIST_KEYS:
            val = as_list(val)
        elif key in NUM_KEYS:
            val = num(val)
        cond[key] = val

    extra = load_yaml(data.get("extra")) or {}
    if isinstance(extra, dict):
        cond.update(extra)

    return clean(cond)


def build_action(data, syntax="modern"):
    kind = data.get("kind") or "service"
    svc_key = "action" if syntax == "modern" else "service"

    if kind == "service":
        action = {}
        services = data.get("action") or data.get("service")
        if isinstance(services, str) and "," in services:
            services = [s.strip() for s in services.split(",") if s.strip()]
        action[svc_key] = services

        target = clean({
            "entity_id": as_list(data.get("entity_id")),
            "device_id": as_list(data.get("device_id")),
            "area_id": as_list(data.get("area_id")),
        })
        if target:
            action["target"] = target
        if data.get("data"):
            action["data"] = load_yaml(data["data"])
        extra = load_yaml(data.get("extra")) or {}
        if isinstance(extra, dict):
            action.update(extra)
        return clean(action)

    if kind == "delay":
        return {"delay": duration(data.get("delay"))}

    if kind == "wait_template":
        item = {"wait_template": data.get("wait_template")}
        if data.get("timeout"):
            item["timeout"] = duration(data["timeout"])
        if data.get("continue_on_timeout") is not None:
            item["continue_on_timeout"] = bool(data["continue_on_timeout"])
        return clean(item)

    if kind == "wait_for_trigger":
        item = {"wait_for_trigger": load_yaml(data.get("wait_for_trigger")) or []}
        if data.get("timeout"):
            item["timeout"] = duration(data["timeout"])
        if data.get("continue_on_timeout") is not None:
            item["continue_on_timeout"] = bool(data["continue_on_timeout"])
        return clean(item)

    if kind == "variables":
        return {"variables": load_yaml(data.get("variables")) or {}}

    if kind == "stop":
        item = {"stop": data.get("message") or ""}
        if data.get("error"):
            item["error"] = True
        return item

    raise FlowError(f"Type d'action non supporté : {kind}")


# --------------------------------------------------------------------------
# Compilateur de graphe
# --------------------------------------------------------------------------
class Compiler:
    def __init__(self, flow, options=None):
        self.flow = flow or {}
        self.nodes = {n["id"]: n for n in self.flow.get("nodes") or []}
        self.edges = self.flow.get("edges") or []

        self.out = defaultdict(list)
        for edge in self.edges:
            self.out[(edge["from"], edge.get("from_port") or "out")].append(edge["to"])

        self.opt = {"syntax": "modern", "head_conditions": False}
        self.opt.update(self.flow.get("options") or {})
        if options:
            self.opt.update(options)
        self.syntax = self.opt.get("syntax", "modern")
        self.warnings = []

    # ------------------------------------------------------------------
    def label(self, node):
        if not node:
            return "?"
        data = node.get("data") or {}
        return data.get("label") or data.get("kind") or node.get("type") or "?"

    def next_of(self, node_id, port="out"):
        targets = self.out.get((node_id, port), [])
        if not targets:
            return None
        if len(targets) > 1:
            raise FlowError(
                f"Le nœud « {self.label(self.nodes.get(node_id))} » possède "
                f"plusieurs flèches sur la sortie « {port} ». "
                "Une seule connexion par port est autorisée."
            )
        return targets[0]

    # ------------------------------------------------------------------
    def _main_out(self, node_id):
        """Sortie de la chaîne principale : une condition sort par « true »."""
        node = self.nodes.get(node_id)
        if node and node.get("type") == "condition":
            return self.next_of(node_id, "true")
        return self.next_of(node_id)

    def _common_head(self, triggers):
        """Chaîne de conditions partagée par TOUS les déclencheurs (hissable)."""
        chains = []
        for trig in triggers:
            chain, cur = [], trig["id"]
            while True:
                nxt = self._main_out(cur)
                if nxt is None:
                    break
                node = self.nodes.get(nxt)
                if not node or node.get("type") != "condition":
                    break
                if self.next_of(nxt, "false") is not None:
                    break                      # branche sinon -> non hissable
                chain.append(nxt)
                cur = nxt
                if len(chain) > 25:
                    break
            chains.append(chain)

        if not chains or not chains[0]:
            return []

        common = chains[0]
        for chain in chains[1:]:
            size = 0
            while size < len(common) and size < len(chain) and common[size] == chain[size]:
                size += 1
            common = common[:size]

        if not common:
            return []
        for chain in chains:
            if chain[:len(common)] != common:
                return []
        return common

    def _after_head(self, trigger_id, head_ids):
        cur = trigger_id
        for head in head_ids:
            if self._main_out(cur) != head:
                return self._main_out(trigger_id)
            cur = head
        return self._main_out(cur)

    def _top_ids(self, start):
        """Identifiants des nœuds de la chaîne de premier niveau.

        Sert à dédupliquer : deux déclencheurs qui convergent vers la même
        chaîne produisent la même séquence d'identifiants, donc la même
        séquence d'actions (la génération est déterministe par nœud)."""
        ids, cur = [], start
        while cur and cur not in ids:
            ids.append(cur)
            node = self.nodes.get(cur)
            if node is None:
                break
            ntype = node.get("type")
            if ntype in ("note", "action"):
                cur = self.next_of(cur)
            elif ntype == "repeat":
                cur = self.next_of(cur, "out")
            else:                       # condition / choose / parallel : fin de chaîne
                break
        return tuple(ids)

    # ------------------------------------------------------------------
    def build_sequence(self, start, stack=()):
        items = []
        cur = start

        while cur:
            if cur in stack:
                raise FlowError(
                    f"Boucle détectée autour de « {self.label(self.nodes.get(cur))} ». "
                    "Utilisez un nœud « Répéter » pour les itérations."
                )
            node = self.nodes.get(cur)
            if node is None:
                raise FlowError(f"Référence de nœud invalide : {cur}")

            ntype = node.get("type")
            data = node.get("data") or {}
            sub = stack + (cur,)

            # ----------------------------------------------------------
            if ntype == "note":
                cur = self.next_of(cur)
                continue

            if ntype == "condition":
                cond = build_condition(data, self.syntax)
                then_id = self.next_of(cur, "true")
                else_id = self.next_of(cur, "false")
                item = {"if": cond if isinstance(cond, list) else [cond]}
                item["then"] = self.build_sequence(then_id, sub) if then_id else []
                if else_id:
                    item["else"] = self.build_sequence(else_id, sub)
                items.append(item)
                cur = None

            elif ntype == "choose":
                branches = []
                for index, branch in enumerate(data.get("branches") or []):
                    child = self.next_of(cur, f"b{index}")
                    cond = build_condition(branch, self.syntax)
                    branches.append({
                        "conditions": cond if isinstance(cond, list) else [cond],
                        "sequence": self.build_sequence(child, sub) if child else [],
                    })
                item = {"choose": branches}
                default_id = self.next_of(cur, "default")
                if default_id:
                    item["default"] = self.build_sequence(default_id, sub)
                items.append(item)
                cur = None

            elif ntype == "parallel":
                count = max(2, int(data.get("count") or 2))
                branches = []
                for index in range(count):
                    child = self.next_of(cur, f"p{index}")
                    branches.append(self.build_sequence(child, sub) if child else [])
                items.append({"parallel": branches})
                cur = None

            elif ntype == "repeat":
                body_id = self.next_of(cur, "body")
                body = self.build_sequence(body_id, sub) if body_id else []
                repeat = {"sequence": body}
                mode = data.get("mode") or "count"
                if mode == "count":
                    repeat["count"] = num(data.get("count") or 1)
                elif mode == "for_each":
                    repeat["for_each"] = as_list(data.get("for_each"))
                elif mode == "while":
                    repeat["while"] = build_condition(
                        {"kind": "raw", "raw": data.get("while")}, self.syntax)
                elif mode == "until":
                    repeat["until"] = build_condition(
                        {"kind": "raw", "raw": data.get("until")}, self.syntax)
                items.append({"repeat": clean(repeat)})
                cur = self.next_of(cur, "out")

            elif ntype == "action":
                items.append(build_action(data, self.syntax))
                cur = self.next_of(cur)

            else:
                raise FlowError(f"Type de nœud non supporté : {ntype}")

        return items

    # ------------------------------------------------------------------
    def compile(self):
        triggers = [n for n in self.flow.get("nodes") or []
                    if n.get("type") == "trigger"]
        if not triggers:
            raise FlowError("Aucun déclencheur dans le schéma : ajoutez au moins "
                            "un nœud « Déclencheur ».")

        triggers.sort(key=lambda n: (n["position"]["y"], n["position"]["x"]))

        head_ids = []
        if self.opt.get("head_conditions"):
            head_ids = self._common_head(triggers)
            if not head_ids:
                self.warnings.append(
                    "Conditions en tête demandées, mais aucune condition commune "
                    "à tous les déclencheurs : elles restent dans les actions."
                )

        trigger_defs = [build_trigger(t.get("data") or {}, self.syntax)
                        for t in triggers]
        conditions = [build_condition(self.nodes[i]["data"], self.syntax)
                      for i in head_ids]

        actions = []
        seen_chains = set()
        for trig in triggers:
            start = self._after_head(trig["id"], head_ids)
            if not start:
                continue
            chain = self._top_ids(start)
            if chain in seen_chains:
                # Plusieurs déclencheurs convergent sur la même chaîne :
                # on ne l'émet qu'une fois (sinon les actions sont rejouées
                # à l'identique pour chaque déclencheur).
                continue
            seen_chains.add(chain)
            actions.extend(self.build_sequence(start))

        if not actions:
            self.warnings.append(
                "Aucune action : l'automatisation ne fera rien. "
                "Connectez une action à la sortie de votre déclencheur."
            )

        modern = self.syntax == "modern"
        auto = {}
        flow_id = self.flow.get("id")
        if flow_id and re.fullmatch(r"[A-Za-z0-9_\-]+", str(flow_id)):
            auto["id"] = str(flow_id)
        auto["alias"] = self.flow.get("name") or "Nouvelle automatisation"
        if self.flow.get("description"):
            auto["description"] = self.flow["description"]

        auto["triggers" if modern else "trigger"] = trigger_defs
        if conditions:
            auto["conditions" if modern else "condition"] = conditions
        auto["actions" if modern else "action"] = actions

        mode = self.flow.get("mode") or "single"
        auto["mode"] = mode
        if mode in ("queued", "parallel"):
            auto["max"] = int(self.flow.get("max") or 10)
        max_exceeded = self.flow.get("max_exceeded")
        if max_exceeded:
            auto["max_exceeded"] = max_exceeded

        return auto

    def compile_yaml(self):
        return dump_yaml(self.compile())


def compile_flow(flow, options=None):
    compiler = Compiler(flow, options)
    return compiler.compile(), compiler.compile_yaml(), compiler.warnings
