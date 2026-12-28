import discord


class LinkModal(discord.ui.Modal, title="Link your profile"):
    name = discord.ui.TextInput(label="Display name", max_length=64)
    diet = discord.ui.TextInput(label="Diet: veg or non_veg", max_length=10, default="veg")
    drinks = discord.ui.TextInput(label="Drinks alcohol? (yes/no)", max_length=3, default="no", required=False)

    def __init__(self, default_name: str, on_submit_cb):
        super().__init__()
        self.name.default = default_name
        self.on_submit_cb = on_submit_cb

    async def on_submit(self, interaction: discord.Interaction):
        await self.on_submit_cb(interaction, self.name.value, self.diet.value, self.drinks.value)


class ParseHintModal(discord.ui.Modal, title="Re-parse bill"):
    hint = discord.ui.TextInput(label="Hint for OCR/LLM", style=discord.TextStyle.paragraph, required=False)

    def __init__(self, on_submit_cb):
        super().__init__()
        self.on_submit_cb = on_submit_cb

    async def on_submit(self, interaction: discord.Interaction):
        await self.on_submit_cb(interaction, self.hint.value or "")


class SplitNotesModal(discord.ui.Modal, title="Split notes"):
    notes = discord.ui.TextInput(label="Override rules", style=discord.TextStyle.paragraph, required=False)

    def __init__(self, current: str, on_submit_cb):
        super().__init__()
        self.notes.default = current[:400]
        self.on_submit_cb = on_submit_cb

    async def on_submit(self, interaction: discord.Interaction):
        await self.on_submit_cb(interaction, self.notes.value or "")