# -*- coding: utf-8 -*-
"""Delivery DAG helpers: validation, next edges, upstream/descendants."""


class GraphError(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.message = message


def by_id(nodes):
    return {node.get("id"): node for node in nodes or []}


def validate(nodes):
    if not isinstance(nodes, list) or not nodes:
        raise GraphError("流程为空")
    mapping = by_id(nodes)
    if len(mapping) != len(nodes):
        raise GraphError("节点 id 重复")
    if "start" not in mapping or "end" not in mapping:
        raise GraphError("流程必须包含 start 与 end")
    for node in nodes:
        node_id = node.get("id")
        nxt = node.get("next") or ""
        if node_id == "end":
            continue
        if nxt and nxt not in mapping:
            raise GraphError("节点 %s 的 next 不存在: %s" % (node_id, nxt))
        reject_to = node.get("reject_to") or ""
        if reject_to and reject_to not in mapping:
            raise GraphError("节点 %s 的 reject_to 不存在: %s"
                             % (node_id, reject_to))
        if reject_to and reject_to not in upstream(nodes, node_id):
            raise GraphError("reject_to 必须指向上游节点: " + reject_to)
    # cycle detection along next
    seen, stack = set(), set()

    def walk(node_id):
        if node_id in stack:
            raise GraphError("next 存在环: " + node_id)
        if node_id in seen:
            return
        stack.add(node_id)
        nxt = mapping.get(node_id, {}).get("next") or ""
        if nxt:
            walk(nxt)
        stack.discard(node_id)
        seen.add(node_id)

    walk("start")
    return mapping


def upstream(nodes, node_id):
    mapping = by_id(nodes)
    reverse = {}
    for node in nodes:
        nxt = node.get("next") or ""
        if nxt:
            reverse.setdefault(nxt, []).append(node.get("id"))
    found = set()
    queue = [node_id]
    while queue:
        current = queue.pop()
        for parent in reverse.get(current, []):
            if parent not in found:
                found.add(parent)
                queue.append(parent)
    return found


def descendants(nodes, node_id):
    mapping = by_id(nodes)
    found = set()
    queue = [node_id]
    while queue:
        current = queue.pop()
        nxt = mapping.get(current, {}).get("next") or ""
        if nxt and nxt not in found:
            found.add(nxt)
            queue.append(nxt)
    return found


def next_of(nodes, node_id):
    return by_id(nodes).get(node_id, {}).get("next") or ""