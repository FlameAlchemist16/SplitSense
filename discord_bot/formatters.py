import discord
from sqlalchemy.orm import Session

from db.models import People


def embed_roster_confirmation(db: Session, member_ids: list[int], paid_by_id: int) -> discord.Embed:
    people = db.query(People).filter(People.id.in_(member_ids)).order_by(People.name).all()
    paid = db.query(People).filter(People.id == paid_by_id).first()
    table = (
        f"{'Member':<18} {'Diet':<10} {'Alcohol':<8}\n"
        f"{'-' * 38}\n"
        + "\n".join(
            f"{p.name:<18} {p.diet_pref:<10} {'yes' if p.drinks_alcohol else 'no':<8}"
            for p in people
        )
    )
    embed = discord.Embed(
        title="Bill registered for split",
        description=(
            f"Payer: **{paid.name if paid else '?'}**\n"
            "Review participant preferences before parsing.\n"
            f"```\n{table}\n```"
        ),
        color=discord.Color.blurple(),
    )
    embed.set_footer(text="Update my preferences → Refresh roster. Any participant can confirm.")
    return embed


def embed_parsed(bill_data: dict) -> discord.Embed:
    embed = discord.Embed(title="Parsed bill", color=discord.Color.blurple())
    lines = []
    for item in (bill_data.get("item_details") or [])[:20]:
        lines.append(
            f"**{item.get('item')}** — {item.get('price')} ({item.get('category')})"
        )
    embed.description = "\n".join(lines) or "No items"
    val = bill_data.get("total_validation") or {}
    embed.add_field(name="Calculated total", value=str(val.get("calculated_total")), inline=True)
    embed.add_field(name="Mismatch", value=str(val.get("mismatch")), inline=True)
    return embed


def embed_split(result: dict, paid_by: str) -> discord.Embed:
    embed = discord.Embed(title=f"Split (paid by {paid_by})", color=discord.Color.green())
    for row in result.get("splits") or []:
        embed.add_field(
            name=row.get("name", "?"),
            value=f"Owes **{row.get('amount_owed', 0):.2f}**",
            inline=True,
        )
    warnings = result.get("warnings") or []
    if warnings:
        embed.add_field(name="Warnings", value="\n".join(warnings[:5])[:1024], inline=False)
    return embed


def embed_debt(nets: list[dict], payments: list[dict]) -> discord.Embed:
    embed = discord.Embed(title="Debts (preview)", color=discord.Color.gold())
    net_lines = [f"{r['name']}: {r['net']:.2f}" for r in nets[:15]]
    embed.add_field(name="Net balances", value="\n".join(net_lines) or "—", inline=False)
    pay_lines = [f"{p['from_name']} → {p['to_name']}: {p['amount']:.2f}" for p in payments[:10]]
    embed.add_field(name="Simplified payments", value="\n".join(pay_lines) or "Settled", inline=False)
    return embed