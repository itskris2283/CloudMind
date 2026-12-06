from typing import Any, Dict, List, Tuple
from app.impact.models import (
    AttributeChange,
    InfrastructureSnapshot,
    RelationshipChange,
    ResourceChange,
)
from app.impact.redaction import redact_value

_UNORDERED_SET_PATHS = {"depends_on"}


def _canonicalize_for_compare(value: Any, path: str = "") -> Any:
    if isinstance(value, dict):
        return {k: _canonicalize_for_compare(value[k], f"{path}.{k}" if path else k) for k in sorted(value.keys())}
    if isinstance(value, list):
        items = [_canonicalize_for_compare(v, f"{path}[]") for v in value]
        if path in _UNORDERED_SET_PATHS and all(isinstance(i, (str, int, float, bool)) for i in items):
            return sorted(items, key=str)
        return items
    return value


def _diff_values(path: str, prev: Any, curr: Any, changes: List[AttributeChange]) -> None:
    c_prev = _canonicalize_for_compare(prev, path)
    c_curr = _canonicalize_for_compare(curr, path)
    if c_prev == c_curr and type(c_prev) is type(c_curr):
        return

    if isinstance(prev, dict) and isinstance(curr, dict):
        all_keys = sorted(set(prev.keys()) | set(curr.keys()))
        for key in all_keys:
            child_path = f"{path}.{key}" if path else str(key)
            if key not in prev:
                val, redacted = redact_value(child_path, curr[key])
                changes.append(
                    AttributeChange(
                        path=child_path,
                        change_type="added",
                        previous=None,
                        current=val,
                        redacted=redacted,
                    )
                )
            elif key not in curr:
                val, redacted = redact_value(child_path, prev[key])
                changes.append(
                    AttributeChange(
                        path=child_path,
                        change_type="removed",
                        previous=val,
                        current=None,
                        redacted=redacted,
                    )
                )
            else:
                _diff_values(child_path, prev[key], curr[key], changes)
        return

    if isinstance(prev, list) and isinstance(curr, list):
        min_len = min(len(prev), len(curr))
        for idx in range(min_len):
            _diff_values(f"{path}[{idx}]", prev[idx], curr[idx], changes)
        for idx in range(min_len, len(curr)):
            elem_path = f"{path}[{idx}]"
            val, redacted = redact_value(elem_path, curr[idx])
            changes.append(
                AttributeChange(
                    path=elem_path,
                    change_type="added",
                    previous=None,
                    current=val,
                    redacted=redacted,
                )
            )
        for idx in range(min_len, len(prev)):
            elem_path = f"{path}[{idx}]"
            val, redacted = redact_value(elem_path, prev[idx])
            changes.append(
                AttributeChange(
                    path=elem_path,
                    change_type="removed",
                    previous=val,
                    current=None,
                    redacted=redacted,
                )
            )
        return

    san_prev, red_prev = redact_value(path, prev)
    san_curr, red_curr = redact_value(path, curr)
    changes.append(
        AttributeChange(
            path=path,
            change_type="modified",
            previous=san_prev,
            current=san_curr,
            redacted=red_prev or red_curr,
        )
    )


class SemanticDiffEngine:
    """Deterministic semantic comparison between two InfrastructureSnapshot objects."""

    def diff(
        self, base: InfrastructureSnapshot, head: InfrastructureSnapshot
    ) -> Tuple[List[ResourceChange], List[RelationshipChange]]:
        resource_changes: List[ResourceChange] = []

        all_ids = sorted(set(base.resources.keys()) | set(head.resources.keys()))
        for rid in all_ids:
            in_base = rid in base.resources
            in_head = rid in head.resources

            if not in_base and in_head:
                r = head.resources[rid]
                resource_changes.append(
                    ResourceChange(
                        identity=rid,
                        type=r.type,
                        name=r.name,
                        change_type="added",
                        current_file=r.file,
                        current_line=r.line,
                    )
                )
            elif in_base and not in_head:
                r = base.resources[rid]
                resource_changes.append(
                    ResourceChange(
                        identity=rid,
                        type=r.type,
                        name=r.name,
                        change_type="removed",
                        previous_file=r.file,
                        previous_line=r.line,
                    )
                )
            else:
                rb = base.resources[rid]
                rh = head.resources[rid]
                attr_changes: List[AttributeChange] = []
                _diff_values("", rb.properties, rh.properties, attr_changes)

                if attr_changes:
                    resource_changes.append(
                        ResourceChange(
                            identity=rid,
                            type=rh.type,
                            name=rh.name,
                            change_type="modified",
                            previous_file=rb.file,
                            current_file=rh.file,
                            previous_line=rb.line,
                            current_line=rh.line,
                            attribute_changes=attr_changes,
                        )
                    )
                elif rb.file != rh.file:
                    resource_changes.append(
                        ResourceChange(
                            identity=rid,
                            type=rh.type,
                            name=rh.name,
                            change_type="relocated",
                            previous_file=rb.file,
                            current_file=rh.file,
                            previous_line=rb.line,
                            current_line=rh.line,
                        )
                    )

        base_edges = {(r.source, r.target, r.relationship) for r in base.relationships}
        head_edges = {(r.source, r.target, r.relationship) for r in head.relationships}

        rel_changes: List[RelationshipChange] = []
        for src, tgt, rel in sorted(head_edges - base_edges):
            rel_changes.append(
                RelationshipChange(source=src, target=tgt, relationship=rel, change_type="added")
            )
        for src, tgt, rel in sorted(base_edges - head_edges):
            rel_changes.append(
                RelationshipChange(source=src, target=tgt, relationship=rel, change_type="removed")
            )

        return resource_changes, rel_changes
