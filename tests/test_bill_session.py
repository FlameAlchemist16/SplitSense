from agent.workflow_state import WorkflowState
from db.crud import cancel_bill_session, create_bill_session, get_active_session, init_db


def test_one_active_session_per_channel():
    session = init_db("sqlite:///:memory:")()
    state = WorkflowState(member_ids=[1], paid_by_id=1, image_path="x.jpg")
    row = create_bill_session(
        session,
        guild_id="g1",
        channel_id="c1",
        initiator_discord_id="u1",
        state_json=state.to_json(),
    )
    assert get_active_session(session, "g1", "c1").id == row.id
    cancel_bill_session(session, row)
    assert get_active_session(session, "g1", "c1") is None
    session.close()