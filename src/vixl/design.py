"""Editable design operations. References are immutable IDs; groups use local coordinates."""

from copy import deepcopy
import math
import re

from .errors import require
from .model import new_layer, finite, uid
from .design_schema import SHAPES, STYLES


def named(value):
    require(
        isinstance(value, str) and re.fullmatch(r"[\w-]{1,100}", value),
        "Resource names must use 1–100 letters, numbers, underscores or hyphens",
    )
    return value


def selected(project, targets):
    layers = [project.layer(t) for t in targets]
    require(len({item["id"] for item in layers}) == len(layers), "Duplicate layer references")
    require(len({item.get("parent") for item in layers}) == 1, "Layers must share a parent")
    return layers


def descendants(project, ident):
    result = set()
    pending = [ident]
    while pending:
        parent = pending.pop()
        for layer in project.state["layers"]:
            if layer.get("parent") == parent:
                require(layer["id"] not in result, "Group cycle")
                result.add(layer["id"])
                pending.append(layer["id"])
    return result


def union_bounds(bounds):
    x, y = min(b[0] for b in bounds), min(b[1] for b in bounds)
    return x, y, max(b[0] + b[2] for b in bounds) - x, max(b[1] + b[3] for b in bounds) - y


def execute_design(project, op):
    from .operations import append_layer, default_name, execute
    from .scatter import bake_repeat, stepped
    from .render import resolve_layout, color, stored_origin

    kind = op["type"]
    state = project.state
    if kind == "shape":
        if op.get("shape") == "line" and ("from" in op or "to" in op):
            require("from" in op and "to" in op, "A line needs both from and to endpoints")
            start, end = op["from"], op["to"]
            left, top = min(start[0], end[0]), min(start[1], end[1])
            width, height = max(1, abs(end[0] - start[0])), max(1, abs(end[1] - start[1]))
            fields = {key: value for key, value in op.items() if key not in ("from", "to", "width", "height")}
            op = {**fields, "shape": "path", "x": op.get("x", 0) + left, "y": op.get("y", 0) + top,
                  "width": width, "height": height,
                  "path": f"M{start[0]-left:g} {start[1]-top:g} L{end[0]-left:g} {end[1]-top:g}"}
        c = state["canvas"]
        fields = {
            k: deepcopy(v) for k, v in op.items() if k not in ("type", "target", "name", "width", "height")
        }
        width, height = op.get("width", c["width"]), op.get("height", c["height"])
        require("path_view" not in op or op["shape"] == "path",
                "path_view is a source size for path shapes only", field="path_view")
        if op["shape"] == "path":
            require(isinstance(op.get("path"), str), "A path shape needs a path", field="path")
            from .geometry import path_box

            # A missing size reaches the path's farthest point (see path_box), never the whole canvas.
            reach = path_box(op["path"])
            width, height = op.get("width", reach[0]), op.get("height", reach[1])
            fields["path_view"] = list(op.get("path_view", [width, height]))
        fields.pop("fill_gradient", None)
        set_fill_gradient(fields, op, state)
        if "fill" in fields and "fill" not in op:
            op = {**op, "fill": fields["fill"]}  # the gradient's colour is an explicit fill (craft.shape_defaults)
        from .craft import shape_defaults

        name = op["name"] if "name" in op else default_name(project, "shape")
        shape_defaults(project, {**op, "name": name}, fields, width, height)
        append_layer(project, new_layer(name, "shape", width, height, **fields))
    elif kind == "group":
        children = selected(project, op["targets"])
        # Refuse an over-deep nest here, before the layout work, so a runaway chain fails at its first bad step.
        below = max(nest_depth(state, child["id"]) for child in children)
        above = 0
        cursor = children[0].get("parent")
        while cursor:
            above += 1
            cursor = project.layer(cursor).get("parent")
        require(above + below + 1 <= 16, f"Grouping here would nest {above + below} groups inside each other; the "
                "limit is 15 nested groups", "resource_limit", field="targets")
        bounds = resolve_layout(project)
        x, y, w, h = union_bounds([bounds[item["id"]] for item in children])
        parent = children[0].get("parent")
        group = new_layer(op["name"], "group", w, h, x=x, y=y, parent=parent)
        # Insert at the highest selected slot; child order remains the document order.
        position = max(state["layers"].index(item) for item in children) + 1
        append_layer(project, group)
        state["layers"].remove(group)
        state["layers"].insert(position, group)
        for child in children:
            b = bounds[child["id"]]
            child.update(parent=group["id"], constraints={})
            child["x"], child["y"] = stored_origin(child, (b[0] - x, b[1] - y))
        group["content_width"], group["content_height"] = w, h
        if "above" in op or "below" in op:
            require(not ("above" in op and "below" in op), "group takes above or below, not both", field="above")
            where = "above" if "above" in op else "below"
            require(project.layer(op[where])["id"] not in {item["id"] for item in children},
                    f"group {where} must name a layer outside the group", field=where)
            execute(project, {"type": "reorder", "target": group["id"], where: op[where]})
        from .selectors import record

        record(project, "groups", {"id": group["id"], "name": group["name"], "bounds": [x, y, w, h],
                                   "members": {child["name"]: [bounds[child["id"]][0] - x, bounds[child["id"]][1] - y]
                                               for child in children}})
    elif kind == "reparent":
        from .reparent import execute as reparent

        reparent(project, op)
    elif kind == "ungroup":
        group = project.layer(op.get("target"))
        require(group["type"] == "group", "Target must be a group")
        if group.get("object") and not op.get("force"):
            from .errors import VixlError as Refusal

            raise Refusal("invalid_operation", f"{group['name']!r} is a declared {group['object']['kind']} object; "
                            "ungrouping would lose it. Run {type: object, action: unset} first, or pass force: true",
                            field="target")
        keep = op.get("keep", "strict")
        require(keep in ("strict", "appearance"), "keep is strict or appearance", field="keep")
        if keep == "strict":
            require(
            not group["rotation"]
            and not group.get("skew_x")
            and not group.get("skew_y")
            and not group.get("affine")
            and group["opacity"] == 1
            and not group["mask"]
            and not group["effects"]
            and not group.get("styles")
            and not group.get("clip")
            and not group.get("repeat")
            and not group["flip_x"]
            and not group["flip_y"]
            and group["blend"] == "normal"
            and group["visible"]
            and (group["width"], group["height"]) == (group["content_width"], group["content_height"]),
            "Reset group transforms, masks and effects before ungrouping",
            )
        all_bounds = resolve_layout(project)
        b = all_bounds[group["id"]]
        children = [item for item in state["layers"] if item.get("parent") == group["id"]]
        from .group_bake import children_overlap, ungroup_tracks

        require(not any(item.get("clip") == group["id"] for item in state["layers"]),
                "Cannot ungroup referenced clipping base")
        plans = None
        if keep == "appearance":
            from .reparent import apply_moves, plan_moves

            for field in ("mask", "effects", "styles", "clip", "repeat", "distort"):
                require(not group.get(field), f"Cannot ungroup {group['name']!r} keeping appearance: "
                        f"remove its {field} first", field="keep")
            require(group["blend"] == "normal", f"Cannot ungroup {group['name']!r} keeping appearance: "
                    "reset its blend mode first", field="keep")
            require(not any(child["type"] == "adjustment" or child["blend"] != "normal" for child in children),
                    "Cannot ungroup keeping appearance: child adjustments or blend modes need the group's "
                    "isolated backdrop", field="keep")
            require(group["opacity"] == 1 or not children_overlap(project, children),
                    "Cannot ungroup keeping appearance: fading overlapping children separately would change "
                    "the picture", field="keep")
            plans = plan_moves(project, children, group.get("parent"))

        # Sample the group's own animation before it is dissolved; refuses what cannot move.
        offset = plans[0][2] if plans else b[:2]
        finish = ungroup_tracks(project, group, children, offset, appearance=keep == "appearance")
        constrained = [child["name"] for child in children if child.get("constraints")]
        if plans is not None:
            apply_moves(project, plans, shift_tracks=False)
        for child in children:
            if plans is None:
                local = all_bounds[child["id"]]
                child.update(parent=group.get("parent"), constraints={})
                child["x"], child["y"] = stored_origin(child, (local[0] + b[0], local[1] + b[1]))
            else:
                child["opacity"] *= group["opacity"]
                child["visible"] = child["visible"] and group["visible"]
            state["layers"].remove(child)
        index = state["layers"].index(group)
        state["layers"][index : index + 1] = children
        state["active_layer"] = children[-1]["id"] if children else None
        finish()
        if constrained:
            from .notices import warn

            warn(project, "ungroup cleared parent-relative constraints on " + ", ".join(constrained))
    elif kind == "clip":
        layer = project.layer(op.get("target"))
        if op.get("release"):
            layer.pop("clip", None)
        else:
            require(op.get("base"), "Clipping requires a base layer")
            base = project.layer(op["base"])
            require(
                base["id"] != layer["id"] and base.get("parent") == layer.get("parent"),
                "Clipping base must be another layer in the same group",
            )
            layer["clip"] = base["id"]
    elif kind == "layer-style":
        styles = project.layer(op.get("target")).setdefault("styles", {})
        if op.get("remove"):
            styles.pop(op["name"], None)
        else:
            settings = deepcopy(op.get("settings", {}))
            validate_style(op["name"], settings, state)
            styles[op["name"]] = settings
    elif kind == "distribute":
        layers = selected(project, op["targets"])
        require(len(layers) >= 3, "Distribute requires at least three layers")
        bounds = resolve_layout(project)
        axis = 0 if op["axis"] == "horizontal" else 1
        layers.sort(key=lambda item: bounds[item["id"]][axis])
        first, last = bounds[layers[0]["id"]], bounds[layers[-1]["id"]]
        gap = op.get(
            "gap",
            (last[axis] + last[axis + 2] - first[axis] - sum(bounds[item["id"]][axis + 2] for item in layers))
            / (len(layers) - 1),
        )
        pos = first[axis]
        for layer in layers:
            b = bounds[layer["id"]]
            origin = [b[0], b[1]]
            origin[axis] = pos
            layer["x"], layer["y"] = stored_origin(layer, origin)
            layer["constraints"] = {}
            pos += b[axis + 2] + gap
    elif kind == "style-define":
        category = op.get("kind", "character")
        settings = deepcopy(op["settings"])
        validate_text_style(category, settings, state)
        state.setdefault(category + "_styles", {})[named(op["name"])] = settings
    elif kind == "style-apply":
        category = op.get("kind", "character")
        require(op["name"] in state.get(category + "_styles", {}), "Unknown named style")
        layer = project.layer(op.get("target"))
        require(layer["type"] == "text", "Styles require a text layer")
        layer[category + "_style"] = op["name"]
    elif kind == "swatch":
        if op.get("delete"):
            delete_swatch(state, op["name"], op.get("detach", False))
        else:
            require("color" in op, "A swatch needs a color (or delete: true to remove it)", field="color")
            # Swatches may build on other swatches (lighten(@brand, 10%)); cycles fail the depth limit.
            color(resolve_color(op["color"], state))
            state.setdefault("swatches", {})[named(op["name"])] = op["color"]
    elif kind == "artboard":
        name = named(op["name"])
        boards = state.setdefault("artboards", {})
        if op.get("delete"):
            require(name in boards, "Unknown artboard")
            del boards[name]
        else:
            board = deepcopy(boards.get(name, state["canvas"]))
            if "preset" in op:
                from .sizes import resolve as resolve_size

                info = resolve_size(op["preset"])
                board["width"], board["height"] = info["width"], info["height"]
            board.update(
                {k: deepcopy(op[k]) for k in ("width", "height", "background", "variables") if k in op}
            )
            for key in ("x", "y"):
                if key in op:
                    # x/y make the board a viewport onto that region of the document canvas.
                    board[key] = finite(op[key], key, -1e6, 1e6)
                    board.setdefault("y" if key == "x" else "x", 0)
            if "targets" in op:
                board["targets"] = [project.layer(t)["id"] for t in op["targets"]]
            project.limits.size(board["width"], board["height"])
            boards[name] = board
    elif kind in ("frame", "replace-contents"):
        if kind == "frame":
            execute(
                project,
                {
                    k: v
                    for k, v in {**op, "type": "add"}.items()
                    if k in ("type", "name", "path", "asset", "x", "y", "width", "height", "fit", "max_pixels", "downsample")
                },
            )
            layer = project.layer()
            layer.update(
                type="frame",
                width=op.get("width", layer["width"]),
                height=op.get("height", layer["height"]),
                fit=op.get("fit", "fill"),
            )
            if op.get("outline") or op.get("frame_shape", "rectangle") != "rectangle":
                from .project import Project
                from .assets import add_image
                import math
                mask = Project(math.ceil(layer["width"]), math.ceil(layer["height"]), limits=project.limits)
                shape = {"type": "shape", "shape": op.get("frame_shape", "rectangle"),
                         "width": layer["width"], "height": layer["height"], "fill": "white", "stroke_width": 0}
                if op.get("outline"):
                    from .geometry import path_polygons
                    polygons = path_polygons(op["outline"])
                    require(polygons and all(len(points) >= 3 for points in polygons), "Frame outline needs a closed area")
                    shape.update(shape="path", path=op["outline"])
                mask.apply(shape)
                layer["mask"] = {"asset": add_image(project, mask.render().getchannel("A"), "masks"), "enabled": True}
        else:
            layer = project.layer(op.get("target"))
            require(layer["type"] in ("raster", "frame"), "Replace Contents requires an image layer")
            if "path" in op:
                from .assets import add_encoded, read_bounded

                layer["asset"], _ = add_encoded(project, read_bounded(op["path"], project.limits.max_asset_bytes))
            elif "asset" in op:
                project.image(op["asset"])
                layer["asset"] = op["asset"]
            if "variable" in op:
                layer["asset_variable"] = named(op["variable"])
                # An image slot keeps showing its picture until a row or --set supplies another one.
                project.state["variables"].setdefault(op["variable"], layer["asset"])
            elif "asset" in op or "path" in op:
                layer.pop("asset_variable", None)
            if "fit" in op:
                layer["fit"] = op["fit"]
                layer["type"] = "frame"
            layer.pop("linked", None)
            layer.pop("crop", None)
    elif kind == "repeat" and stepped(op):
        bake_repeat(project, op)
    elif kind in ("repeat", "repeat-blend"):
        require("name" not in op, "name names the copies made with per-step fields or merge; a live repeat keeps the "
                "layer's name", field="name")
        layer = project.layer(op.get("target"))
        layer["repeat"] = {k: deepcopy(v) for k, v in op.items() if k not in ("type", "target")}
        validate_design(project, state)
    elif kind == "adjustment":
        c = state["canvas"]
        append_layer(
            project,
            new_layer(
                op["name"] if "name" in op else default_name(project, "adjustment"),
                "adjustment",
                c["width"],
                c["height"],
                # Stack entries like any layer's, so effect-set, effect-move and the rest can address them.
                effects=[{"id": uid("fx"), "enabled": True, **deepcopy(effect)} for effect in op["effects"]],
            ),
        )
    elif kind == "lut":
        size = op["size"]
        require(
            2 <= size <= 33 and len(op["values"]) == size**3, "LUT requires size³ RGB entries (size 2–33)"
        )
        for triplet in op["values"]:
            for value in triplet:
                finite(value, "LUT channel", 0, 1)
        state.setdefault("luts", {})[named(op["name"])] = {"size": size, "values": deepcopy(op["values"])}
    elif kind == "lookup":
        # A LUT is an ordinary entry in the layer's effect stack (toggle, reorder, select).
        layer = project.layer(op.get("target"))
        require(op["name"] in state.get("luts", {}), "Unknown LUT", field="name")
        require(len(layer["effects"]) < 256, "Effect limit reached", "resource_limit")
        layer["effects"].append({
            "id": uid("fx"),
            "name": "lookup",
            "lut": op["name"],
            "amount": finite(op.get("amount", 1), "amount", 0, 1),
            "enabled": True,
            "selection": state["selection"],
        })
    elif kind == "comp-save":
        fields = ("visible", "x", "y", "rotation", "opacity", "blend", "constraints", "styles")
        state.setdefault("comps", {})[named(op["name"])] = {
            item["id"]: {k: deepcopy(item.get(k, {})) for k in fields} for item in state["layers"]
        }
    elif kind == "comp-apply":
        require(op["name"] in state.get("comps", {}), "Unknown layer comp")
        for layer in state["layers"]:
            layer.update(deepcopy(state["comps"][op["name"]].get(layer["id"], {})))
    elif kind == "text-layout":
        layer = project.layer(op.get("target"))
        require(layer["type"] == "text", "Text layout requires a text layer")
        previous = layer.get("text_layout")
        grown = layer.get("auto_size", True) or (bool(previous) and "height" not in previous)
        layer["text_layout"] = {k: deepcopy(v) for k, v in op.items() if k not in ("type", "target")}
        from .richtext import active, refuse_bent

        if active(layer):
            refuse_bent(layer, "text-layout")
        if "wrap" not in op and "width" in op:
            # A wrap is kept when the box changes; a new box takes the document's default for its text.
            from .text import document_wrap, is_heading

            wrap = (previous or {}).get("wrap") or document_wrap(project, is_heading(project, layer))
            if wrap != "greedy":
                layer["text_layout"]["wrap"] = wrap
        if "width" in op or "height" in op:
            layer.update(
                width=op.get("width", layer["width"]),
                height=op.get("height", layer["height"]),
                auto_size=False,
            )
        if "width" in op and "height" not in op:
            from .checks import boxed_text_need

            # With only a width, the box is as tall as the wrapped lines, so nothing is cut off.
            # A box whose height was set explicitly before only grows.
            need = boxed_text_need(project, layer)
            if need:
                layer["height"] = max(1, need[1]) if grown else max(layer["height"], need[1])
    elif kind == "guide":
        from .guides import make_guide

        guides = state.setdefault("guides", {})
        if op.get("delete"):
            require(op["name"] in guides, f"Unknown guide {op['name']!r}", field="name")
            del guides[op["name"]]
        else:
            guides[named(op["name"])] = make_guide(op)
        require(len(guides) <= 1024, "A document holds at most 1024 guides", "resource_limit")
    elif kind == "grid":
        from .guides import generate

        name = named(op["name"])
        guides = state.setdefault("guides", {})
        # Replace a grid's generated guides when it is redefined (or deleted).
        for key in list(guides):
            if guides[key].get("grid") == name:
                del guides[key]
        if op.get("delete"):
            require(name in state.get("grids", {}), f"Unknown grid {name!r}", field="name")
            del state["grids"][name]
            if state.get("active_grid") == name:
                state.pop("active_grid", None)
        else:
            guides.update(generate(op, state["canvas"]))
            require(len(guides) <= 1024, "A document holds at most 1024 guides; remove a grid or raise spacing",
                    "resource_limit")
            state.setdefault("grids", {})[name] = {k: v for k, v in op.items() if k != "type"}
            state["active_grid"] = name
    elif kind == "pathfinder":
        children = selected(project, op["targets"])
        require(
            all(item["type"] in ("shape", "pathfinder") for item in children),
            "Pathfinder requires shape layers",
        )
        require(
            all(not item.get("repeat") and not item.get("clip") for item in children),
            "Expand repeats/clipping first",
        )
        bounds = resolve_layout(project)
        if op["mode"] in ("divide", "trim", "merge"):
            from .vector_paths import pathfinder_parts
            from .booleans import Unsupported
            from .errors import VixlError
            try:
                pathfinder_parts(project, op, children, bounds)
            except Unsupported as exc:
                raise VixlError("unsupported_geometry", f"Pathfinder {op['mode']}: {exc}") from exc
            return
        x, y, w, h = union_bounds([bounds[item["id"]] for item in children])
        operands = deepcopy(children)
        for layer in operands:
            b = bounds[layer["id"]]
            layer.pop("pivot", None)
            layer.update(x=b[0] - x, y=b[1] - y, constraints={})
        append_layer(
            project,
            new_layer(
                op["name"],
                "pathfinder",
                w,
                h,
                x=x,
                y=y,
                parent=children[0].get("parent"),
                operands=operands,
                mode=op["mode"],
                content_width=w,
                content_height=h,
                fill=children[0].get("fill", "white"),
            ),
        )
        for layer in children:
            layer["visible"] = False
    elif kind == "symbol":
        layer = project.layer(op.get("target"))
        require(
            layer["type"] not in ("group", "adjustment", "symbol"), "Symbol masters must be drawable layers"
        )
        state.setdefault("symbols", {})[named(op["name"])] = layer["id"]
    elif kind == "symbol-instance":
        require(op["symbol"] in state.get("symbols", {}), "Unknown symbol")
        master = project.layer(state["symbols"][op["symbol"]])
        append_layer(
            project,
            new_layer(
                op.get("name", op["symbol"] + "-instance"),
                "symbol",
                op.get("width", master["width"]),
                op.get("height", master["height"]),
                symbol=op["symbol"],
                x=op.get("x", 0),
                y=op.get("y", 0),
            ),
        )
    else:
        return False
    return True


# Keys whose strings are words, never colors: text content (and rich-text span text), names and ids.
_NOT_COLORS = frozenset({"text", "name", "id"})


def _reference(name):
    return re.compile("@" + re.escape(name) + r"(?![\w-])")


def swatch_uses(state, name):
    """Every place the document refers to ``@name``: a list of (label, container, key), where the label names the
    layer, swatch, style, variable or other record a reader would edit."""
    pattern = _reference(name)
    uses = []

    def walk(value, label, container, key):
        if isinstance(value, str):
            if pattern.search(value):
                uses.append((label, container, key))
        elif isinstance(value, dict):
            if isinstance(value.get("id"), str) and value["id"].startswith("lyr_"):
                label = f"layer {value.get('name', value['id'])!r}"
            for k, v in value.items():
                if k not in _NOT_COLORS:
                    walk(v, label, value, k)
        elif isinstance(value, list):
            for i, v in enumerate(value):
                walk(v, label, value, i)

    for top, value in state.items():
        if isinstance(value, dict) and top not in ("canvas",):
            for k, v in value.items():
                if not (top == "swatches" and k == name):
                    walk(v, f"{top}.{k}", value, k)
        else:
            walk(value, top, state, top)
    return uses


def delete_swatch(state, name, detach=False):
    """Remove a swatch. While anything still refers to it the deletion is refused, naming each user, unless
    ``detach`` writes the swatch's own definition into every reference, so each color stays as it renders now."""
    swatches = state.get("swatches", {})
    require(name in swatches, f"Unknown swatch: @{name}", field="name", suggestions=sorted(swatches)[:20])
    value = swatches[name]
    uses = swatch_uses(state, name)
    users = list(dict.fromkeys(label for label, _, _ in uses))
    require(
        detach or not users,
        f"Swatch @{name} is still used by {', '.join(users[:20])}{' …' if len(users) > 20 else ''}; recolor those "
        f"first, or delete with detach: true to write its color ({value}) into each of them",
        "swatch_in_use",
        field="name",
        used_by=users,
        suggestions=[{"type": "swatch", "name": name, "delete": True, "detach": True}],
    )
    pattern = _reference(name)
    for _, container, key in uses:
        # Substituting the definition as written is how resolve_expression reads a reference, so every color
        # renders as before and keeps any other swatch or variable it builds on.
        container[key] = pattern.sub(lambda _: value, container[key])
    del swatches[name]


def resolve_color(value, state, variables=None):
    from .render import substitute

    from .colors import MAX_DEPTH, resolve_expression

    from .variables import with_maps

    variables = with_maps({**state["variables"], **(variables or {})}, state.get("maps"))
    swatches = state.get("swatches", {})
    # A swatch may be defined from a variable (${brand}) and a variable may name a swatch, so
    # expand both until neither is left.
    for _ in range(MAX_DEPTH):
        value = substitute(value, variables)
        if "@" not in value:
            break
        if value.startswith("@") and "(" not in value:
            require(value[1:] in swatches, f"Unknown swatch: {value}")
            value = swatches[value[1:]]
        else:
            # Swatches can be used inside expressions (mix(@brand, white, 20%)) and can refer
            # to other swatches, so a palette retints from one definition.
            value = resolve_expression(value, swatches)
    else:
        value = substitute(value, variables)
        require("@" not in value, "Swatch references are nested too deeply", "invalid_color")
    return value


def validate_text_style(kind, settings, state):
    from .render import color

    allowed = (
        {"size", "color", "stroke_width", "stroke_color"} if kind == "character" else {"align", "spacing"}
    )
    require(isinstance(settings, dict) and not set(settings) - allowed, "Invalid named text style settings")
    for key in ("color", "stroke_color"):
        if key in settings:
            color(resolve_color(settings[key], state))
    for key, low, high in (("size", 1, 4096), ("stroke_width", 0, 100), ("spacing", -1000, 1000)):
        if key in settings:
            finite(settings[key], key, low, high)
            require(isinstance(settings[key], int), f"{key} must be an integer")
    if "align" in settings:
        require(settings["align"] in ("left", "center", "right"), "Invalid paragraph alignment")


GRADIENT_FALLOFFS = ("linear", "smooth", "ease", "quadratic", "gaussian")
FALLOFF_SAMPLES = 24


def _falloff(name, t):
    """How far along the stops (0–1) a gradient is at position ``t`` (0 at its start, 1 at its end)."""
    if name == "smooth":
        return t * t * (3 - 2 * t)
    if name == "ease":
        return 1 - (1 - t) ** 2
    if name == "quadratic":
        return t * t
    if name == "gaussian":
        return (1 - math.exp(-4.5 * t * t)) / (1 - math.exp(-4.5))
    return t


def gradient_stops(settings, state):
    """The stops every renderer draws. A ``falloff`` other than linear is expanded into extra stops
    (colours mixed with premultiplied alpha), so raster, SVG, PDF and PPTX draw the same curve."""
    stops = settings.get("stops") or [{"offset": 0, "color": settings.get("start", "black")},
                                      {"offset": 1, "color": settings.get("end", "white")}]
    name = settings.get("falloff", "linear")
    if name == "linear":
        return stops
    from .render import color

    offsets = [stop["offset"] for stop in stops]
    rgba = [color(resolve_color(stop["color"], state)) for stop in stops]
    premultiplied = [[c[0] * c[3] / 255, c[1] * c[3] / 255, c[2] * c[3] / 255, c[3]] for c in rgba]

    def inverse(value):
        low, high = 0.0, 1.0
        for _ in range(40):
            middle = (low + high) / 2
            low, high = (middle, high) if _falloff(name, middle) < value else (low, middle)
        return (low + high) / 2

    positions = {i / FALLOFF_SAMPLES for i in range(FALLOFF_SAMPLES + 1)}
    positions |= {inverse(offset) for offset in offsets}
    result = []
    for t in sorted(positions):
        p = min(1.0, max(0.0, _falloff(name, t)))
        if p <= offsets[0]:
            mixed = premultiplied[0]
        elif p >= offsets[-1]:
            mixed = premultiplied[-1]
        else:
            i = next(i for i in range(1, len(offsets)) if p <= offsets[i])
            u = (p - offsets[i - 1]) / (offsets[i] - offsets[i - 1])
            mixed = [a + (b - a) * u for a, b in zip(premultiplied[i - 1], premultiplied[i])]
        alpha = mixed[3]
        rgb = [round(min(255, v * 255 / alpha)) if alpha > 0 else 0 for v in mixed[:3]]
        offset = round(t, 6)
        if result and offset <= result[-1]["offset"]:
            continue
        result.append({"offset": offset, "color": "#{:02x}{:02x}{:02x}{:02x}".format(*rgb, round(alpha))})
    return result


def validate_gradient(data, state):
    from .render import color

    stops = data.get("stops")
    if stops is not None:
        require(isinstance(stops, list) and 2 <= len(stops) <= 64, "Gradients require 2–64 stops")
        last = -1
        for stop in stops:
            require(isinstance(stop, dict) and set(stop) == {"offset", "color"},
                    f"Invalid gradient stop {stop!r}: each stop is exactly {{offset: 0–1, color}}", field="stops")
            finite(stop["offset"], "stop offset", 0, 1)
            require(stop["offset"] > last, "Gradient offsets must strictly increase")
            last = stop["offset"]
            color(resolve_color(stop["color"], state))
    for key in ("start", "end"):
        if key in data:
            color(resolve_color(data[key], state))
    require(
        data.get("direction", "vertical") in ("vertical", "horizontal", "radial", "angled"),
        "Invalid gradient direction",
    )
    if "center" in data:
        require(isinstance(data["center"], (list, tuple)) and len(data["center"]) == 2, "center must be [x,y] fractions")
        for value in data["center"]:
            finite(value, "center", 0, 1)
    finite(data.get("angle", 0), "angle", -36000, 36000)
    require(data.get("falloff", "linear") in GRADIENT_FALLOFFS,
            f"falloff must be one of {', '.join(GRADIENT_FALLOFFS)}", field="falloff", allowed=list(GRADIENT_FALLOFFS))


GRADIENT_FIELDS = ("start", "end", "stops", "direction", "angle", "center", "falloff")


def validate_fill_gradient(data, state):
    """A shape's ``fill_gradient``: the gradient layer's colour fields, checked as a gradient layer's are."""
    require(isinstance(data, dict) and bool({"start", "end", "stops"} & set(data)),
            "fill_gradient is an object with start/end or stops (and optionally direction, angle, center, falloff)",
            field="fill_gradient")
    unknown = sorted(set(data) - set(GRADIENT_FIELDS))
    require(not unknown, f"Invalid fill_gradient field(s) {', '.join(map(repr, unknown))}; allowed: "
            f"{', '.join(GRADIENT_FIELDS)}", field="fill_gradient." + unknown[0] if unknown else None,
            allowed=list(GRADIENT_FIELDS))
    validate_gradient(data, state)


def gradient_color(settings, state, t=0.5, variables=None):
    """The colour a gradient paints ``t`` of the way along its stops (#rrggbb, or #rrggbbaa when translucent),
    mixed with premultiplied alpha as ``design_render.gradient_image`` mixes it. A gradient-filled shape keeps
    this as its flat ``fill``, the colour that checks, palettes and contrast read."""
    from .render import color

    stops = gradient_stops(settings, state)
    rgba = [color(resolve_color(stop["color"], state, variables)) for stop in stops]
    offsets = [stop["offset"] for stop in stops]
    if t <= offsets[0]:
        mixed = rgba[0]
    elif t >= offsets[-1]:
        mixed = rgba[-1]
    else:
        i = next(i for i in range(1, len(offsets)) if t <= offsets[i])
        u = (t - offsets[i - 1]) / (offsets[i] - offsets[i - 1])
        a, b = rgba[i - 1], rgba[i]
        alpha = a[3] + (b[3] - a[3]) * u
        rgb = [(a[k] * a[3] + (b[k] * b[3] - a[k] * a[3]) * u) / alpha if alpha else 0 for k in range(3)]
        mixed = (*rgb, alpha)
    values = [round(min(255, max(0, v))) for v in mixed]
    return "#" + "".join(f"{v:02x}" for v in (values if values[3] < 255 else values[:3]))


def set_fill_gradient(layer, op, state):
    """Apply a shape operation's ``fill`` and ``fill_gradient`` to ``layer``. A gradient also sets ``fill`` to
    its middle colour unless the operation gives a fill string; a fill string alone replaces the gradient;
    ``fill_gradient: null`` removes it (``fill`` keeps the flat colour)."""
    if "fill_gradient" not in op:
        if isinstance(op.get("fill"), str):
            layer.pop("fill_gradient", None)
        return
    gradient = op["fill_gradient"]
    if gradient is None:
        layer.pop("fill_gradient", None)
        return
    validate_fill_gradient(gradient, state)
    layer["fill_gradient"] = deepcopy(gradient)
    if not isinstance(op.get("fill"), str):
        layer["fill"] = gradient_color(gradient, state)


def validate_style(name, settings, state):
    from .render import color

    require(
        name in STYLES and isinstance(settings, dict),
        f"Invalid layer style {name!r}; styles: {', '.join(STYLES)}",
        field="name",
        allowed=list(STYLES),
    )
    common = {"enabled", "opacity"}
    allowed = {
        "drop-shadow": {"color", "dx", "dy", "blur"},
        "outer-glow": {"color", "blur"},
        "stroke": {"color", "width"},
        "color-overlay": {"color"},
        "gradient-overlay": {"start", "end", "stops", "direction", "angle", "falloff", "center"},
        "inner-shadow": {"color", "dx", "dy", "blur"},
        "inner-glow": {"color", "blur"},
        "bevel": {"angle", "size", "highlight", "shadow"},
    }[name] | common
    unknown = sorted(set(settings) - allowed)
    require(
        not unknown,
        f"Invalid {name} settings {', '.join(map(repr, unknown))}; allowed: {', '.join(sorted(allowed))}",
        field="settings." + unknown[0] if unknown else None,
        allowed=sorted(allowed),
    )
    if "enabled" in settings:
        require(isinstance(settings["enabled"], bool), "Style enabled must be boolean")
    for key, low, high in (
        ("opacity", 0, 1),
        ("blur", 0, 100),
        ("width", 0, 100),
        ("dx", -4096, 4096),
        ("dy", -4096, 4096),
        ("size", 0, 100),
        ("angle", -3600, 3600),
    ):
        if key in settings:
            finite(settings[key], key, low, high)
    for key in ("color", "highlight", "shadow"):
        if key in settings:
            color(resolve_color(settings[key], state))
    if name == "gradient-overlay":
        validate_gradient(settings, state)


def validate_design(project, state):
    """Validate both live and historical state without trusting archive payloads."""
    from .render import color
    from .constants import STACK_EFFECTS
    from .operations import effect_valid
    from .design_render import repeat_items, repeat_bounds

    layers = state["layers"]
    index = {item["id"]: item for item in layers}
    for category in (
        "swatches",
        "character_styles",
        "paragraph_styles",
        "artboards",
        "luts",
        "comps",
        "guides",
        "grids",
        "symbols",
    ):
        require(
            isinstance(state.get(category, {}), dict) and len(state.get(category, {})) <= 1024,
            f"Invalid {category} registry",
        )
    for name, value in state.get("swatches", {}).items():
        named(name)
        color(resolve_color(value, state))
    for category in ("character", "paragraph"):
        for name, value in state.get(category + "_styles", {}).items():
            named(name)
            validate_text_style(category, value, state)
    for name, board in state.get("artboards", {}).items():
        named(name)
        project.limits.size(board["width"], board["height"])
        color(resolve_color(board["background"], state, board.get("variables")))
        require(isinstance(board.get("variables", {}), dict), "Invalid artboard variables")
        for key in ("x", "y"):
            if key in board:
                finite(board[key], "artboard " + key, -1e6, 1e6)
        require(all(t in index for t in board.get("targets", [])), "Artboard references missing layers")
    from .guides import validate_guide

    for name, guide in state.get("guides", {}).items():
        validate_guide(name, guide)
    for name, lut in state.get("luts", {}).items():
        named(name)
        n = lut["size"]
        require(isinstance(n, int) and 2 <= n <= 33 and len(lut["values"]) == n**3, "Invalid LUT size")
        for triplet in lut["values"]:
            require(len(triplet) == 3, "Invalid LUT triplet")
            for value in triplet:
                finite(value, "LUT channel", 0, 1)
    for name, comp in state.get("comps", {}).items():
        named(name)
        require(isinstance(comp, dict) and len(comp) <= project.limits.max_layers, "Invalid layer comp")
        for settings in comp.values():
            require(
                isinstance(settings, dict)
                and not set(settings)
                - {"visible", "x", "y", "rotation", "opacity", "blend", "constraints", "styles"},
                "Invalid comp settings",
            )
    for name, ident in state.get("symbols", {}).items():
        named(name)
        require(
            ident in index and index[ident]["type"] not in ("symbol", "group", "adjustment"),
            "Invalid symbol master",
        )

    def check_layer(layer, depth=0):
        require(depth <= 16, "Design nesting exceeds 16 levels", "resource_limit")
        kind = layer["type"]
        from .vector_paths import validate_distort
        validate_distort(layer)
        for record in ("irregular", "tear"):
            if record in layer:
                import json
                require(isinstance(layer[record], dict) and len(json.dumps(layer[record])) <= 1_000_000,
                        f"Invalid {record} record", "invalid_project")
        if kind == "shape":
            require(layer["shape"] in SHAPES, "Invalid shape")
            if layer["shape"] == "path":
                from .geometry import parse_path

                parse_path(layer.get("path"))
                project.limits.size(*layer.get("path_view", [layer["width"], layer["height"]]), vector=True)
            from .shape_catalog import validate as validate_shape
            from .vector_strokes import validate as validate_strokes
            validate_shape(layer)
            validate_strokes(layer)
            for stroke in layer.get("strokes", []):
                color(resolve_color(stroke["color"], state))
            finite(layer.get("stroke_width", 1), "stroke width", 0, 1024)
            require(layer.get("line_cap", "butt") in ("butt", "round", "square"), "line_cap must be butt, round or square")
            from .trim import validate_trim

            validate_trim(layer)
            if "organic" in layer:
                import json
                require(isinstance(layer["organic"], dict) and len(json.dumps(layer["organic"])) <= 131072,
                        "Invalid organic recipe", "invalid_project")
            sides = layer.get("sides", 5)
            require(isinstance(sides, int) and 3 <= sides <= 128, "sides must be 3–128", field="sides")
            if layer["shape"] == "arc":
                from .wedge import check_arc

                check_arc(layer)
            else:
                finite(layer.get("inner_radius", 0.5), "inner radius", 0.01, 1)
        if kind == "gradient":
            validate_gradient(layer, state)
        if "fill_gradient" in layer:
            require(kind == "shape", "fill_gradient belongs to shape layers", field="fill_gradient")
            validate_fill_gradient(layer["fill_gradient"], state)
        if kind == "frame":
            require(layer.get("fit", "fill") in ("fill", "fit"), "Invalid frame fitting")
        if kind == "symbol":
            require(layer["symbol"] in state.get("symbols", {}), "Missing symbol master")
        if kind in ("group", "pathfinder"):
            project.limits.size(layer["content_width"], layer["content_height"], vector=True)
        if kind == "group" and "organic" in layer:
            import json
            require(isinstance(layer["organic"], dict) and len(json.dumps(layer["organic"])) <= 131072,
                    "Invalid organic recipe", "invalid_project")
        if kind == "pathfinder":
            require(layer["mode"] in ("union", "subtract", "intersect", "exclude", "divide", "minus-back", "trim", "merge"), "Invalid pathfinder mode")
            require(1 <= len(layer["operands"]) <= project.limits.max_layers, "Invalid pathfinder operands")
            for item in layer["operands"]:
                require(item["type"] in ("shape", "pathfinder"), "Invalid pathfinder operand")
                project.limits.size(item["width"], item["height"], vector=True)
                check_layer(item, depth + 1)
        for category in ("character", "paragraph"):
            if category + "_style" in layer:
                require(
                    layer[category + "_style"] in state.get(category + "_styles", {}),
                    "Missing named text style",
                )
        if "stack" in layer or "hide_if_empty" in layer or "stack_grow" in layer or "stack_span" in layer:
            from .stacks import validate_layer

            validate_layer(layer)
        if "tabs" in layer:
            from .text import validate_tabs

            require(kind == "text" and not layer.get("rich"), "Tab stops (tabs) belong to plain text layers; rich "
                    "text keeps its tabs as spaces", field="tabs")
            validate_tabs(layer["tabs"])
        for key in ("fill", "color", "stroke", "stroke_color"):
            if key in layer:
                color(resolve_color(layer[key], state))
        styles = layer.get("styles", {})
        require(isinstance(styles, dict) and len(styles) <= len(STYLES), "Invalid styles")
        for name, value in styles.items():
            validate_style(name, value, state)
        for effect in layer.get("effects") or []:
            if effect.get("name") == "lookup":
                require(effect.get("lut") in state.get("luts", {}), "Missing LUT")
            elif effect.get("name") in ("pattern-fill", "drawn-texture"):
                from .textures import texture_stored

                texture_stored(effect, state)
        if layer.get("repeat"):
            r = layer["repeat"]
            require(isinstance(r["count"], int) and 1 <= r["count"] <= 512, "Repeat count must be 1–512")
            for key in ("dx", "dy"):
                finite(r.get(key, 0), key, 0, 16384)
            for key in ("dw", "dh"):
                finite(r.get(key, 0), key, -16384, 16384)
            require(
                not set(r.get("end", {})) - {"width", "height", "fill", "color"}, "Invalid blend endpoint"
            )
            for key, value in r.get("end", {}).items():
                if key in ("fill", "color"):
                    color(resolve_color(value, state))
                else:
                    finite(value, key, 1, 16384)
            for item, _, _ in repeat_items(layer, state):
                project.limits.size(item["width"], item["height"], vector=True)
            project.limits.size(*repeat_bounds(layer), vector=True)
        if kind == "adjustment":
            require(
                not layer.get("clip") and not layer.get("repeat") and not layer.get("styles"),
                "Adjustment layers use effects, masks, blend and opacity",
            )
            for effect in layer["effects"]:
                require(effect.get("name") in STACK_EFFECTS, "Adjustments require built-in effects")
                effect_valid(effect)
        layout = layer.get("text_layout", {})
        if layout:
            require(
                kind == "text" and not set(layout) - {"width", "height", "fit", "warp", "amount", "path", "wrap"},
                "Invalid text layout",
            )
            require(layout.get("wrap", "greedy") in ("greedy", "balance", "pretty"), "wrap must be greedy, balance or pretty",
                    field="wrap")
            require(layout.get("warp", "none") in ("none", "arc", "flag", "bulge"), "Invalid warp")
            finite(layout.get("amount", 0.2), "warp amount", -1, 1)
            if "path" in layout:
                require(2 <= len(layout["path"]) <= 1024, "Invalid text path")
                for point in layout["path"]:
                    require(len(point) == 2, "Invalid path point")
                    for value in point:
                        finite(value, "path coordinate", -16384, 16384)

    for layer in layers:
        check_layer(layer)
        parent = layer.get("parent")
        if parent:
            require(parent in index and index[parent]["type"] == "group", "Missing parent group")
        if layer.get("clip"):
            base = index.get(layer["clip"])
            require(
                base and base.get("parent") == parent and base["type"] != "adjustment",
                "Invalid clipping base",
            )
        for expression in layer["constraints"].values():
            if isinstance(expression, str):
                from .render import parse_constraint

                parsed = parse_constraint(expression)
                if parsed and parsed.ref in index:
                    require(
                        index[parsed.ref].get("parent") == parent,
                        f"Constraints must reference sibling layers: {layer['name']!r} is constrained to "
                        f"{index[parsed.ref]['name']!r}, which is in a different group; unconstrain "
                        f"{layer['name']!r} or keep both layers in the same group",
                    )

    # Validate each dependency once; shared clipping bases must not cause exponential traversal.
    children = {}
    for layer in layers:
        if layer.get("parent"):
            children.setdefault(layer["parent"], []).append(layer["id"])
    depths, visiting = {}, set()

    def visit(ident):
        require(ident not in visiting, "Group/clipping cycle")
        if ident in depths:
            return depths[ident]
        require(len(visiting) < 16, "Group/clipping nesting exceeds 16 levels", "resource_limit")
        visiting.add(ident)
        refs = list(children.get(ident, []))
        if index[ident].get("clip"):
            refs.append(index[ident]["clip"])
        depth = 1
        for ref in refs:
            require(ref in index, "Missing clipping reference")
            depth = max(depth, 1 + visit(ref))
        require(depth <= 16, "Group/clipping nesting exceeds 16 levels", "resource_limit")
        visiting.remove(ident)
        depths[ident] = depth
        return depth

    for ident in index:
        visit(ident)


def nest_depth(state, ident):
    """Levels of groups at and below layer ``ident`` (1 for a layer that is not a group)."""
    children = {}
    for layer in state["layers"]:
        if layer.get("parent"):
            children.setdefault(layer["parent"], []).append(layer["id"])
    depth, level = 1, children.get(ident, [])
    while level:
        depth += 1
        level = [child for item in level for child in children.get(item, [])]
    return depth
