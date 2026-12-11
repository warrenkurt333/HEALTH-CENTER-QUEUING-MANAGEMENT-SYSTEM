"""Linked-list queue, linked-list undo stack, and Queue ID binary search tree.

The database remains the durable source of truth. These structures are rebuilt
from persisted rows when the staff queue is loaded.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterator


@dataclass
class _QueueNode:
    record: dict[str, Any]
    next: _QueueNode | None = None


class PriorityQueue:
    """Singly linked priority queue; larger scores first, FIFO for equal scores."""

    def __init__(self) -> None:
        self.head: _QueueNode | None = None
        self.size = 0

    def enqueue(self, record: dict[str, Any]) -> None:
        node = _QueueNode(dict(record))
        score = int(node.record.get("priority_score", 1))
        sequence = int(node.record.get("id", 0))

        if self.head is None:
            self.head = node
            self.size = 1
            return

        head_key = (-int(self.head.record.get("priority_score", 1)),
                    int(self.head.record.get("id", 0)))
        node_key = (-score, sequence)
        if node_key < head_key:
            node.next = self.head
            self.head = node
            self.size += 1
            return

        current = self.head
        while current.next is not None:
            next_key = (-int(current.next.record.get("priority_score", 1)),
                        int(current.next.record.get("id", 0)))
            if node_key < next_key:
                break
            current = current.next
        node.next = current.next
        current.next = node
        self.size += 1

    def dequeue(self) -> dict[str, Any] | None:
        if self.head is None:
            return None
        node = self.head
        self.head = node.next
        self.size -= 1
        return node.record

    def to_list(self) -> list[dict[str, Any]]:
        records = []
        current = self.head
        while current is not None:
            records.append(current.record)
            current = current.next
        return records

    def __len__(self) -> int:
        return self.size


@dataclass
class _StackNode:
    action: dict[str, Any]
    next: _StackNode | None = None


class UndoStack:
    """LIFO stack implemented with a singly linked list."""

    def __init__(self) -> None:
        self.top: _StackNode | None = None
        self.size = 0

    def push(self, action: dict[str, Any]) -> None:
        self.top = _StackNode(dict(action), self.top)
        self.size += 1

    def pop(self) -> dict[str, Any] | None:
        if self.top is None:
            return None
        node = self.top
        self.top = node.next
        self.size -= 1
        return node.action

    def peek(self) -> dict[str, Any] | None:
        return None if self.top is None else self.top.action

    def __len__(self) -> int:
        return self.size


@dataclass
class _TreeNode:
    key: str
    record: dict[str, Any]
    left: _TreeNode | None = None
    right: _TreeNode | None = None


class PatientBST:
    """Binary search tree indexed by Queue ID (ticket_number)."""

    def __init__(self) -> None:
        self.root: _TreeNode | None = None

    def insert(self, record: dict[str, Any]) -> None:
        key = str(record["ticket_number"])
        if self.root is None:
            self.root = _TreeNode(key, dict(record))
            return

        current = self.root
        while True:
            if key == current.key:
                current.record = dict(record)
                return
            if key < current.key:
                if current.left is None:
                    current.left = _TreeNode(key, dict(record))
                    return
                current = current.left
            else:
                if current.right is None:
                    current.right = _TreeNode(key, dict(record))
                    return
                current = current.right

    def search(self, queue_id: str) -> dict[str, Any] | None:
        current = self.root
        key = str(queue_id)
        while current is not None:
            if key == current.key:
                return current.record
            current = current.left if key < current.key else current.right
        return None

    def in_order(self) -> Iterator[dict[str, Any]]:
        def walk(node: _TreeNode | None):
            if node is not None:
                yield from walk(node.left)
                yield node.record
                yield from walk(node.right)
        yield from walk(self.root)


def build_queue_structures(records: list[dict[str, Any]]) -> tuple[PriorityQueue, PatientBST]:
    """Build fresh queue and search index from database records."""
    queue = PriorityQueue()
    index = PatientBST()
    for record in records:
        if record.get("status") not in {"Complete", "Completed", "Missing"}:
            queue.enqueue(record)
        index.insert(record)
    return queue, index
