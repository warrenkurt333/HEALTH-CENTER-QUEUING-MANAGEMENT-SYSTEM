from backend.services.queue_structures import (
    PatientBST,
    PriorityQueue,
    UndoStack,
    build_queue_structures,
)


def patient(queue_id, score, status="Waiting"):
    return {
        "id": int(queue_id.split("-")[1]),
        "ticket_number": queue_id,
        "priority_score": score,
        "status": status,
    }


def test_priority_queue_sorts_highest_score_first_and_fifo_for_ties():
    queue = PriorityQueue()
    queue.enqueue(patient("C-001", 2))
    queue.enqueue(patient("C-002", 4))
    queue.enqueue(patient("C-003", 4))
    queue.enqueue(patient("C-004", 1))

    assert [row["ticket_number"] for row in queue.to_list()] == [
        "C-002", "C-003", "C-001", "C-004"
    ]


def test_priority_queue_dequeue_returns_head_and_handles_empty():
    queue = PriorityQueue()
    assert queue.dequeue() is None
    queue.enqueue(patient("C-001", 4))
    assert queue.dequeue()["ticket_number"] == "C-001"
    assert len(queue) == 0


def test_undo_stack_is_last_in_first_out():
    stack = UndoStack()
    stack.push({"ticket_number": "C-001", "old_status": "Waiting"})
    stack.push({"ticket_number": "C-002", "old_status": "Called"})

    assert stack.pop()["ticket_number"] == "C-002"
    assert stack.pop()["ticket_number"] == "C-001"
    assert stack.pop() is None


def test_patient_bst_searches_by_queue_id_and_returns_sorted_records():
    tree = PatientBST()
    tree.insert(patient("C-003", 2))
    tree.insert(patient("C-001", 4))
    tree.insert(patient("C-002", 1))

    assert tree.search("C-001")["priority_score"] == 4
    assert tree.search("C-999") is None
    assert [row["ticket_number"] for row in tree.in_order()] == [
        "C-001", "C-002", "C-003"
    ]


def test_build_structures_excludes_completed_and_missing_from_active_queue():
    rows = [
        patient("C-001", 2),
        patient("C-002", 4, "Complete"),
        patient("C-003", 6, "Missing"),
        patient("C-004", 4),
    ]
    queue, tree = build_queue_structures(rows)

    assert [row["ticket_number"] for row in queue.to_list()] == ["C-004", "C-001"]
    assert tree.search("C-002")["status"] == "Complete"
