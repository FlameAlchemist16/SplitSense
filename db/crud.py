import os
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from db.models import (
    Base,
    BillSessions,
    Bills,
    DiscordLinks,
    GroupMembers,
    Groups,
    People,
    Settlements,
    Splits,
)
from db.schema_upgrade import upgrade_schema

load_dotenv()


def init_db(db_url: str | None = None):
    db_url = db_url or os.getenv("DATABASE_URL")

    if not db_url:
        raise ValueError("DATABASE_URL is not set in .env file")

    engine_kwargs = {"echo": False}
    if db_url.startswith("sqlite"):
        engine_kwargs["connect_args"] = {"check_same_thread": False}

    engine = create_engine(db_url, **engine_kwargs)
    upgrade_schema(engine)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)


def insert_people(session: Session, people: People, *, quiet: bool = False) -> bool:
    try:
        session.add(people)
        session.commit()
        if not quiet:
            print(f"Inserted person with ID: {people.id}")
        return True
    except Exception as e:
        session.rollback()
        print(f"Error inserting person: {e}")
        return False


def delete_people(person_id: int, session: Session) -> bool:
    try:
        person = session.query(People).filter(People.id == person_id).first()
        if not person:
            print(f"No person found with ID: {person_id}")
            return False
        session.delete(person)
        session.commit()
        print(f"Deleted person with ID: {person_id}")
        return True
    except Exception as e:
        session.rollback()
        print(f"Error deleting person: {e}")
        return False


def fetch_people_metadata(people_ids: list[int], session: Session) -> list[dict]:
    try:
        if not people_ids:
            return []
        result = session.query(People).filter(People.id.in_(people_ids)).all()
        by_id = {row.id: row for row in result}
        people_data = []
        for pid in people_ids:
            row = by_id.get(pid)
            if not row:
                continue
            people_data.append(
                {
                    "id": row.id,
                    "name": row.name,
                    "diet_pref": row.diet_pref,
                    "drinks_alcohol": bool(row.drinks_alcohol),
                }
            )
        return people_data
    except Exception as e:
        print(f"Error fetching people metadata: {e}")
        return []


def list_people(session: Session) -> list[People]:
    return session.query(People).order_by(People.id).all()


def get_people_by_names(session: Session, names: list[str]) -> list[People]:
    found = []
    missing = []
    for name in names:
        matches = (
            session.query(People)
            .filter(People.name.ilike(name))
            .order_by(People.id)
            .all()
        )
        if not matches:
            missing.append(name)
        else:
            found.append(matches[0])
    if missing:
        raise ValueError(
            "Unknown people: "
            + ", ".join(missing)
            + ". Add them first with: python -m agent.core people add --name NAME --diet veg|non_veg"
        )
    return found


def people_to_split_dicts(people: list[People]) -> list[dict]:
    return [
        {
            "id": person.id,
            "name": person.name,
            "diet_pref": person.diet_pref,
            "drinks_alcohol": bool(person.drinks_alcohol),
        }
        for person in people
    ]


def get_people_id_for_discord(session: Session, discord_user_id: str) -> int | None:
    row = (
        session.query(DiscordLinks)
        .filter(DiscordLinks.discord_user_id == str(discord_user_id))
        .first()
    )
    return row.people_id if row else None


def upsert_discord_link(
    session: Session,
    discord_user_id: str,
    *,
    name: str,
    diet_pref: str,
    drinks_alcohol: bool,
) -> People:
    link = (
        session.query(DiscordLinks)
        .filter(DiscordLinks.discord_user_id == str(discord_user_id))
        .first()
    )
    if link:
        person = session.query(People).filter(People.id == link.people_id).first()
        person.name = name
        person.diet_pref = diet_pref
        person.drinks_alcohol = drinks_alcohol
    else:
        person = People(name=name, diet_pref=diet_pref, drinks_alcohol=drinks_alcohol)
        session.add(person)
        session.flush()
        session.add(
            DiscordLinks(
                discord_user_id=str(discord_user_id),
                people_id=person.id,
                linked_at=datetime.now(timezone.utc),
            )
        )
    session.commit()
    session.refresh(person)
    return person


def list_groups(session: Session, guild_id: str | None = None) -> list[dict]:
    query = session.query(Groups).order_by(Groups.name)
    if guild_id is not None:
        query = query.filter(Groups.guild_id == str(guild_id))
    groups = query.all()
    result = []
    for group in groups:
        members = (
            session.query(People)
            .join(GroupMembers, GroupMembers.person_id == People.id)
            .filter(GroupMembers.group_id == group.id)
            .order_by(People.name)
            .all()
        )
        result.append(
            {
                "id": group.id,
                "name": group.name,
                "guild_id": group.guild_id,
                "member_ids": [m.id for m in members],
                "member_names": [m.name for m in members],
            }
        )
    return result


def get_group_member_ids(
    session: Session, group_name: str, guild_id: str | None = None
) -> list[int]:
    query = session.query(Groups).filter(Groups.name.ilike(group_name))
    if guild_id is not None:
        query = query.filter(Groups.guild_id == str(guild_id))
    group = query.first()
    if not group:
        raise ValueError(f"Group not found: {group_name}")
    rows = session.query(GroupMembers.person_id).filter(GroupMembers.group_id == group.id).all()
    return [row[0] for row in rows]


def _get_group_by_name(session: Session, name: str, guild_id: str | None) -> Groups | None:
    query = session.query(Groups).filter(Groups.name == name.strip())
    if guild_id is not None:
        query = query.filter(Groups.guild_id == str(guild_id))
    else:
        query = query.filter(Groups.guild_id.is_(None))
    return query.first()


def remove_group_member(
    session: Session, group_name: str, person_id: int, *, guild_id: str | None = None
) -> Groups:
    group = _get_group_by_name(session, group_name, guild_id)
    if not group:
        raise ValueError(f"Group not found: {group_name}")
    deleted = (
        session.query(GroupMembers)
        .filter(GroupMembers.group_id == group.id, GroupMembers.person_id == person_id)
        .delete()
    )
    if not deleted:
        raise ValueError("That person is not in this group.")
    session.commit()
    session.refresh(group)
    return group


def delete_group(session: Session, group_name: str, *, guild_id: str | None = None) -> None:
    group = _get_group_by_name(session, group_name, guild_id)
    if not group:
        raise ValueError(f"Group not found: {group_name}")
    session.query(GroupMembers).filter(GroupMembers.group_id == group.id).delete()
    session.execute(
        text("UPDATE bills SET group_id = NULL WHERE group_id = :gid"),
        {"gid": group.id},
    )
    session.delete(group)
    session.commit()


def get_or_create_group(
    session: Session, name: str, member_ids: list[int], guild_id: str | None = None
) -> Groups:
    query = session.query(Groups).filter(Groups.name == name)
    if guild_id is not None:
        query = query.filter(Groups.guild_id == str(guild_id))
    else:
        query = query.filter(Groups.guild_id.is_(None))
    group = query.first()
    if not group:
        group = Groups(
            name=name,
            guild_id=str(guild_id) if guild_id is not None else None,
            created_at=datetime.now(timezone.utc),
        )
        session.add(group)
        session.flush()
    existing = {
        row.person_id
        for row in session.query(GroupMembers).filter(GroupMembers.group_id == group.id)
    }
    for person_id in member_ids:
        if person_id not in existing:
            session.add(GroupMembers(group_id=group.id, person_id=person_id))
    session.commit()
    session.refresh(group)
    return group


def insert_bill(
    session: Session,
    *,
    image_url: str,
    total: float,
    paid_by_id: int,
    raw_json: str,
    currency: str = "INR",
    group_id: int | None = None,
    notes: str | None = None,
    date: datetime | None = None,
    guild_id: str | None = None,
    channel_id: str | None = None,
    discord_message_id: str | None = None,
) -> Bills:
    bill = Bills(
        group_id=group_id,
        guild_id=guild_id,
        channel_id=channel_id,
        discord_message_id=discord_message_id,
        image_url=image_url,
        total=total,
        currency=currency,
        paid_by_id=paid_by_id,
        date=date or datetime.now(timezone.utc),
        raw_json=raw_json,
        notes=notes,
    )
    session.add(bill)
    session.commit()
    session.refresh(bill)
    return bill


def insert_splits(session: Session, bill_id: int, splits: list[dict]) -> list[Splits]:
    rows = []
    for split in splits:
        row = Splits(
            bill_id=bill_id,
            person_id=split["id"],
            amount_owed=split["amount_owed"],
        )
        session.add(row)
        rows.append(row)
    session.commit()
    return rows


def list_bills(session: Session) -> list[Bills]:
    return session.query(Bills).order_by(Bills.date.desc(), Bills.id.desc()).all()


def insert_settlement(
    session: Session,
    from_person_id: int,
    to_person_id: int,
    amount: float,
    note: str | None = None,
    *,
    guild_id: str | None = None,
    channel_id: str | None = None,
) -> Settlements:
    if amount <= 0:
        raise ValueError("Settlement amount must be greater than 0")
    if from_person_id == to_person_id:
        raise ValueError("Cannot settle with the same person")
    row = Settlements(
        from_person_id=from_person_id,
        to_person_id=to_person_id,
        amount=amount,
        created_at=datetime.now(timezone.utc),
        note=note,
        guild_id=str(guild_id) if guild_id is not None else None,
        channel_id=str(channel_id) if channel_id is not None else None,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def _scope_bills_query(session: Session, *, guild_id: str | None, channel_id: str | None):
    query = session.query(Bills)
    if guild_id is not None:
        query = query.filter(Bills.guild_id == str(guild_id))
    if channel_id is not None:
        query = query.filter(Bills.channel_id == str(channel_id))
    return query


def _scope_settlements_query(session: Session, *, guild_id: str | None, channel_id: str | None):
    query = session.query(Settlements)
    if guild_id is not None:
        query = query.filter(Settlements.guild_id == str(guild_id))
    if channel_id is not None:
        query = query.filter(Settlements.channel_id == str(channel_id))
    return query


def _load_people_names(session: Session, person_ids: set[int]) -> dict[int, str]:
    if not person_ids:
        return {}
    rows = session.query(People).filter(People.id.in_(person_ids)).all()
    return {p.id: p.name for p in rows}


def compute_nets(
    session: Session,
    *,
    guild_id: str | None = None,
    channel_id: str | None = None,
) -> list[dict]:
    """Net balances. Omit guild_id/channel_id for global ledger (CLI). Discord uses both."""
    scoped = guild_id is not None or channel_id is not None
    bills = _scope_bills_query(session, guild_id=guild_id, channel_id=channel_id).all()

    nets: dict[int, float] = {}
    person_ids: set[int] = set()

    for bill in bills:
        person_ids.add(bill.paid_by_id)
        nets.setdefault(bill.paid_by_id, 0.0)
        nets[bill.paid_by_id] += bill.total or 0
        for split in session.query(Splits).filter(Splits.bill_id == bill.id):
            person_ids.add(split.person_id)
            nets.setdefault(split.person_id, 0.0)
            nets[split.person_id] -= split.amount_owed or 0

    if scoped:
        settlements = _scope_settlements_query(
            session, guild_id=guild_id, channel_id=channel_id
        ).all()
    else:
        settlements = session.query(Settlements).all()

    for settlement in settlements:
        person_ids.add(settlement.from_person_id)
        person_ids.add(settlement.to_person_id)
        nets.setdefault(settlement.from_person_id, 0.0)
        nets.setdefault(settlement.to_person_id, 0.0)
        nets[settlement.from_person_id] += settlement.amount or 0
        nets[settlement.to_person_id] -= settlement.amount or 0

    if scoped:
        names = _load_people_names(session, person_ids)
        return [
            {"id": pid, "name": names.get(pid, str(pid)), "net": round(nets[pid], 2)}
            for pid in sorted(person_ids)
        ]

    people = list_people(session)
    names = {person.id: person.name for person in people}
    for person in people:
        nets.setdefault(person.id, 0.0)
    return [
        {"id": person_id, "name": names.get(person_id, str(person_id)), "net": round(net, 2)}
        for person_id, net in nets.items()
    ]


def compute_nets_with_pending_bill(
    session: Session,
    *,
    paid_by_id: int,
    total: float,
    splits: list[dict],
    guild_id: str | None = None,
    channel_id: str | None = None,
) -> list[dict]:
    """Preview group nets if this bill were committed (does not write to DB)."""
    nets = {row["id"]: dict(row) for row in compute_nets(session, guild_id=guild_id, channel_id=channel_id)}

    def _ensure(person_id: int):
        if person_id not in nets:
            person = session.query(People).filter(People.id == person_id).first()
            nets[person_id] = {
                "id": person_id,
                "name": person.name if person else str(person_id),
                "net": 0.0,
            }

    _ensure(paid_by_id)
    nets[paid_by_id]["net"] = round(nets[paid_by_id]["net"] + float(total), 2)
    for split in splits:
        person_id = split["id"]
        _ensure(person_id)
        nets[person_id]["net"] = round(
            nets[person_id]["net"] - float(split.get("amount_owed") or 0),
            2,
        )
    return list(nets.values())


def expire_stale_sessions(session: Session, ttl_hours: float) -> int:
    if ttl_hours <= 0:
        return 0
    cutoff = datetime.now(timezone.utc) - timedelta(hours=ttl_hours)
    rows = (
        session.query(BillSessions)
        .filter(BillSessions.status == "active", BillSessions.updated_at < cutoff)
        .all()
    )
    for row in rows:
        row.status = "expired"
    session.commit()
    return len(rows)


def get_active_session(session: Session, guild_id: str, channel_id: str) -> BillSessions | None:
    return (
        session.query(BillSessions)
        .filter(
            BillSessions.guild_id == str(guild_id),
            BillSessions.channel_id == str(channel_id),
            BillSessions.status == "active",
        )
        .first()
    )


def create_bill_session(
    session: Session,
    *,
    guild_id: str,
    channel_id: str,
    initiator_discord_id: str,
    state_json: str,
    stage: str = "parse",
) -> BillSessions:
    existing = get_active_session(session, guild_id, channel_id)
    if existing:
        raise ValueError("active session already exists for this channel")
    row = BillSessions(
        guild_id=str(guild_id),
        channel_id=str(channel_id),
        initiator_discord_id=str(initiator_discord_id),
        status="active",
        stage=stage,
        state_json=state_json,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def update_bill_session(session: Session, row: BillSessions, **kwargs) -> BillSessions:
    for key, value in kwargs.items():
        setattr(row, key, value)
    row.updated_at = datetime.now(timezone.utc)
    session.commit()
    session.refresh(row)
    return row


def cancel_bill_session(session: Session, row: BillSessions) -> None:
    row.status = "cancelled"
    row.updated_at = datetime.now(timezone.utc)
    session.commit()
